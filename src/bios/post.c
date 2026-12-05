/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * post.c -- the minimal POST (spec/bios/minimal-boot.md
 * section 2) and the BASIC fallback trampoline (section 6).
 *
 * The reset vector of the bank container lands on a far jump
 * to E800:0000 (packaging, pack.py), which is bios_entry
 * below.  The entry stub is inline asm because the machine
 * state at reset fixes its shape: it establishes the stack
 * and segments the C code runs on, then calls post_main.
 *
 * POST order (the minimal subset): clear the IVT and the
 * work area, size conventional memory and publish it,
 * install the vectors the minimal set serves, initialise
 * the two PICs, initialise the display and the keyboard
 * through the same cores the INT 18h handlers use, and
 * hand over to the BASIC bank.  The M0 configuration has
 * no boot device (the FDD-less original model), so the
 * fallback is unconditional there.
 *
 * The FDD generation delta (spec/bios/spec-fd-ipl.md)
 * adds two steps: the FD class is registered in the
 * INT 1Bh class table right after the vectors are
 * installed, and before the BASIC trampoline the FD IPL
 * is attempted -- a readable floppy takes control and
 * POST does not return; any failure falls through to the
 * BASIC fallback, as a no-disk boot does.
 */

#include <stdint.h>
#include "bios.h"

__asm__(
    ".section .text.entry,\"ax\"\n"
    ".globl bios_entry\n"
    "bios_entry:\n"
    "  cli\n"
    "  xor %ax, %ax\n"
    "  mov %ax, %ds\n"
    "  mov %ax, %es\n"
    "  mov $0x0030, %ax\n"     /* POST stack at 0030:FFFE */
    "  mov %ax, %ss\n"
    "  mov $0xFFFE, %sp\n"
    "  push %cs\n"            /* arg: the image segment */
    "  call post_main\n"
    "  hlt\n"                 /* post_main never returns */
    ".previous\n"
);

/* A bare IRET, installed for the vectors the minimal set
 * deliberately does not serve (INT 1Dh/1Fh are outside
 * the minimal set, spec/bios/minimal-boot.md section 9):
 * a caller meets a defined return, not a wild jump. */
__asm__(
    ".text\n"
    ".globl iret_stub\n"
    "iret_stub:\n"
    "  iret\n"
);

static void ivt_set(uint8_t vec, uint16_t seg, uint16_t off)
{
    wa_wr16((uint16_t)(vec * 4), off);
    wa_wr16((uint16_t)(vec * 4 + 2), seg);
}

/* Conventional-memory sizing: probe 16 KiB blocks below
 * A0000h with a two-pattern write/read-back at each block
 * start (the original word is restored).  The size is
 * published as a word at [0401h] in 128 KiB units - the
 * publishing cell the minimal spec adopts without asserting
 * the original generation's own cell (minimal-boot.md
 * section 2). */
static void size_memory(void)
{
    uint16_t seg;
    uint16_t blocks = 0;
    for (seg = 0x1000; seg < 0xA000; seg += 0x0400) {
        volatile uint16_t __far *p =
            (volatile uint16_t __far *)((uint32_t)seg << 16);
        uint16_t save = *p;
        *p = 0x55AA;
        if (*p != 0x55AA) {
            *p = save;
            break;
        }
        *p = 0xAA55;
        if (*p != 0xAA55) {
            *p = save;
            break;
        }
        *p = save;
        blocks++;
    }
    wa_wr16(0x0401, (uint16_t)(blocks / 8));
    /* Publish conventional memory size in BIOS_FLAG1 (0501h
     * bits 2:0 = 128 KiB units minus 1, 4 = 640 KiB) plus
     * bit 5 (5 MHz-series clock) per spec/memory-map.md. */
    {
        uint16_t units = (uint16_t)((blocks + 4u) / 8u);
        uint8_t n = units ? (uint8_t)((units - 1u) & 0x07u) : 0;
        wa_wr8(0x0501, (uint8_t)(0x20u | n));
    }
}


/* The IEEE STD 1284 printer block probe
 * (spec-parallel-1284.md): the mode register's bit 4
 * must follow writes both ways (the published canonical
 * presence test).  A present block publishes [0458h]
 * bit 1 (full Centronics available) and [05B3h] bit 7
 * (1284 equipped) -- the two flags the INT 1Ah banked
 * module's device functions gate on.  The genuine POST's
 * own probe sequence is not observable in the current
 * rig; this is the published test, and the publication
 * itself is the measured flag contract. */
static void pp1284_probe(void)
{
    uint8_t v = inb(0x149);
    uint8_t hi, lo;
    outb(0x149, (uint8_t)(v | 0x10));
    hi = inb(0x149);
    outb(0x149, (uint8_t)(v & ~0x10));
    lo = inb(0x149);
    outb(0x149, v);
    if ((hi & 0x10) && !(lo & 0x10)) {
        wa_wr8(WA_DEV_FLAG1,
               (uint8_t)(wa_rd8(WA_DEV_FLAG1) | 0x02));
        wa_wr8(WA_DEV_FLAG2,
               (uint8_t)(wa_rd8(WA_DEV_FLAG2) | 0x80));
    }
}

/* The two 8259s: master vectors at 08h, IRQ1 (keyboard)
 * unmasked, everything else masked; the slave is initialised
 * and fully masked (no minimal-set device hangs off it). */
static void pic_init(void)
{
    outb(0x00, 0x11);   /* master ICW1: edge, cascade, ICW4 */
    outb(0x02, 0x08);   /* ICW2: vector base 08h */
    outb(0x02, 0x04);   /* ICW3: slave on IRQ2 */
    outb(0x02, 0x01);   /* ICW4: 8086 mode, manual EOI */
    outb(0x02, 0xFD);   /* OCW1: unmask IRQ1 only */
    outb(0x08, 0x11);   /* slave ICW1 */
    outb(0x0A, 0x70);   /* ICW2: vector base 70h (inert: masked) */
    outb(0x0A, 0x02);   /* ICW3: slave id 2 */
    outb(0x0A, 0x01);   /* ICW4 */
    outb(0x0A, 0xFF);   /* OCW1: mask all slave lines */
}

/* The BASIC bank signature the trampoline verifies before
 * entering the bank (the consumer's documented head layout,
 * basic/STATUS.md: "PC98BAS1" at bank offset 40h). */
static const uint8_t bas_sig[8] =
    { 'P', 'C', '9', '8', 'B', 'A', 'S', '1' };

/* Page the BASIC bank into the F8000h window and far-jump to
 * its head.  [0500h] bit 0x40 is in the boot-service state
 * (cleared) - the work-area clear below already left it so.
 * If the bank carries no valid BASIC signature there is
 * nothing to fall back to: halt. */
static void basic_trampoline(uint16_t seg)
{
    const uint8_t __far *want = IMG_PTR(seg, bas_sig, const uint8_t);
    volatile uint8_t __far *bank =
        (volatile uint8_t __far *)0xF8000000UL;
    int i;
    outb(0x43F, 0xE4);  /* (v & F0h) == E0h -> bank (v >> 1) & 7 = 2 */
    for (i = 0; i < 8; i++) {
        if (bank[0x40 + i] != want[i]) {
            for (;;)
                __asm__ volatile ("hlt");
        }
    }
    __asm__ volatile ("ljmp $0xF800, $0x0000");
    for (;;)
        ;
}

void post_main(uint16_t seg)
{
    uint16_t i;

    /* IVT (0000-03FF) and work area (0400-06FF) start at
     * zero: the registration table at 04B0h is empty, [0500h]
     * is in the boot-service state, [0584h] records no boot. */
    for (i = 0; i < 0x0700; i++)
        wa_wr8(i, 0);

    size_memory();

    pp1284_probe();

    /* The vectors the minimal set serves.  The unserved
     * vectors (1Dh/1Fh, outside the minimal set) point at
     * the IRET stub: a defined return, not a wild jump.
     * INT 08h is the interval timer's IRQ0 handler and
     * INT 1Ch its control vector (spec/bios/spec-1c-02.md);
     * IRQ0 stays masked (pic_init) until AH=02h arms it. */
    ivt_set(0x09, 0xE800, (uint16_t)&kbd_isr_entry);
    ivt_set(0x18, 0xE800, (uint16_t)&int18_entry);
    ivt_set(0x1B, 0xE800, (uint16_t)&int1b_entry);
    ivt_set(0x19, 0xE800, (uint16_t)&int19_entry);
    ivt_set(0x1A, 0xE800, (uint16_t)&int1a_entry);
    ivt_set(0xA8, 0xE800, (uint16_t)&lio_circle_entry);
    ivt_set(0x08, 0xE800, (uint16_t)&timer_isr_entry);
    ivt_set(0x1C, 0xE800, (uint16_t)&int1c_entry);
    ivt_set(0x1D, 0xE800, (uint16_t)&iret_stub);
    ivt_set(0x1F, 0xE800, (uint16_t)&iret_stub);
    /* The BASIC handover parameter block lives at E800:000A
     * in the ROM window (the consumer's contract). */
    ivt_set(0x1E, 0xE800, 0x000A);

    /* The FD class registration (FDD generation delta,
     * spec/bios/spec-fd-ipl.md): class 9 in the table at
     * 0000:04B0h, the segment of this image; the INT 1Bh
     * router far-calls it at entry offset 18h. */
    wa_wr16(0x04B0 + 2 * 9, 0xE800);
    wa_wr16(0x04B0 + 2 * 7, 0xE800);
    wa_wr16(0x04B0 + 2 * 3, 0xE800);
    wa_wr16(0x04B0 + 2 * 1, 0xE800);
    fd_probe_units();

    pic_init();

    /* Display initialisation (minimal-boot.md sections
     * 2/4): mode set for the 80x25 text screen, VRAM
     * cleared with the standard fill, display started,
     * cursor shown at the home position. */
    wa_wr16(WA_CRT_AREA, 0);
    wa_wr16(WA_CRT_CURAD, 0);
    wa_wr8(WA_CRT_CURON, 1);
    wa_wr8(WA_CRT_BLINK, 1);
    wa_wr8(WA_CRT_DISPON, 0);
    wa_wr8(WA_CRT_LINES, 8);
    disp_mode_set(0x00, seg);
    disp_vram_clear(0x20, 0xE1);
    disp_start();
    disp_cursor_start();
    disp_cursor_pos(0);

    /* Keyboard initialisation (the AH=03h core). */
    kbd_init();

    /* The FD IPL attempt (spec/bios/spec-fd-ipl.md): on
     * success this does not return; on any failure the
     * BASIC fallback below runs, as after a no-disk boot
     * ([0584h] then stays 00h, as the work-area clear
     * left it). */
    fd_try_ipl();

    basic_trampoline(seg);
}
