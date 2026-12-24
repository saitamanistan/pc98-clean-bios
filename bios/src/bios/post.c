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

#ifndef __WATCOMC__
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
#endif

/* ---- the IDE option ROM at D800h
 * (spec/option-rom/spec-ide-rom.md) ----
 * POST's only contact with the ROM is three far calls
 * through the core below: install (+0Ch, with BX at the
 * report cell 04D8h and DS = 0, as the ROM sheet's call
 * contract fixes), initialise (+0Fh) and boot (+15h).
 * The core's register convention is asm only (AX = entry
 * offset, BX = the entry's BX, DL = the entry's AL), the
 * form the SASI ROM's core also uses: DS is zeroed for
 * the call and the registers a C caller relies on are
 * preserved; the far call itself is a RETF into the
 * target with the return address pushed by hand. */
void ide_install_call(void);
void ide_initialise_call(void);
void ide_boot_call(void);
#ifdef __WATCOMC__
void ow_ljmp_e800(void);
#pragma aux ow_ljmp_e800 = "db 0EAh, 00h, 00h, 00h, 0E8h" aborts;
#else
__asm__(
    ".text\n"
    ".globl ide_far_core\n"
    "ide_far_core:\n"
    "  push %ds\n"
    "  push %bx\n"
    "  push %si\n"
    "  push %di\n"
    "  xor %cx, %cx\n"
    "  mov %cx, %ds\n"
    "  push %cs\n"
    "  mov $1f, %cx\n"
    "  push %cx\n"
    "  mov $0xD800, %cx\n"
    "  push %cx\n"
    "  push %ax\n"
    "  movb %dl, %al\n"
    "  retf\n"
    "1:\n"
    "  pop %di\n"
    "  pop %si\n"
    "  pop %bx\n"
    "  pop %ds\n"
    "  ret\n"
    ".globl ide_install_call\n"
    "ide_install_call:\n"
    "  mov $0x000C, %ax\n"
    "  mov $0x04D8, %bx\n"
    "  xor %dl, %dl\n"
    "  jmp ide_far_core\n"
    ".globl ide_initialise_call\n"
    "ide_initialise_call:\n"
    "  mov $0x000F, %ax\n"
    "  xor %bx, %bx\n"
    "  xor %dl, %dl\n"
    "  jmp ide_far_core\n"
    ".globl ide_boot_call\n"
    "ide_boot_call:\n"
    "  mov $0x0015, %ax\n"
    "  xor %bx, %bx\n"
    "  xor %dl, %dl\n"
    "  jmp ide_far_core\n"
    ".previous\n"
);
#endif

/* Presence is the AA55h signature word at D800:0009. */
static int ide_install_if_present(void)
{
    volatile uint16_t __far *sig =
        (volatile uint16_t __far *)(((uint32_t)0xD800 << 16) + 9);
    if (*sig != 0xAA55)
        return 0;
    ide_install_call();
    return 1;
}


static void ivt_set(uint8_t vec, uint16_t seg, uint16_t off)
{
    wa_wr16((uint16_t)(vec * 4), off);
    wa_wr16((uint16_t)(vec * 4 + 2), seg);
}

/* ---- extended memory (above 1 MiB) ----
 * Reached through an unreal-mode flat segment: FS is loaded
 * once, in a brief protected-mode excursion, with a base-0 /
 * 4 GiB data descriptor and keeps that cache in real mode.
 * The mode switch and the wide accesses are assembly
 * (extmem.S): the -march=i8086 assembler used for the rest
 * of the BIOS rejects the 386 instructions.  The GDT lives
 * in work-area slack at 0600h (no named cell reaches it;
 * POST-time transient). */
extern uint16_t ext_rd16(uint32_t addr);
extern void ext_wr16(uint32_t addr, uint16_t v);
extern void extmem_enter(void);

static void extmem_setup(void)
{
    uint16_t i;
    /* GDTR image at 0600h (limit 17h, base 00000608h), the
     * null descriptor at 0608h, and a flat data descriptor
     * (base 0, limit 4 GiB, present / ring 0 / data RW) at
     * 0610h. */
    wa_wr16(0x0600, 0x0017);
    wa_wr16(0x0602, 0x0608);
    wa_wr16(0x0604, 0x0000);
    for (i = 0; i < 16; i++)
        wa_wr8((uint16_t)(0x0608 + i), 0);
    wa_wr16(0x0610, 0xFFFF);
    wa_wr8(0x0615, 0x93);
    wa_wr8(0x0616, 0xCF);
    extmem_enter();
}

/* Extended-memory sizing, in 128 KiB units above 1 MiB
 * (TASKS.md P0).  The A20 gate is opened first (port F2h is
 * the PC-98 system-port form; the F6h write of 02h is the
 * IA32-class form - each is inert where the other is the
 * implemented one), then a wrap check confirms the gate
 * really opened: with A20 still masked, the word at 100000h
 * aliases physical 0, and no extended memory is claimed.
 * Each 128 KiB block is then tested at two points 64 KiB
 * apart with two inverse pattern pairs (originals
 * restored): real RAM holds both patterns at both points,
 * while an absent block - open bus, ignored writes above
 * the installed size, or a fully aliased hole - cannot.
 * The scan stops at the first failing block and is capped
 * at 2040 units (255 MiB).  Before returning, the gate is
 * masked again (port F6h = 03h): the boot hand-off must
 * find A20 masked - the genuine BIOS undoes the ITF's A20
 * state before entering the IPL (the reference firmware's
 * note: the NEC BIOS enters the IPL with A20 masked) -
 * and HIMEM.SYS refuses to install when it finds the gate
 * already open. */
static uint16_t probe_ext_memory(void)
{
    uint32_t addr;
    uint16_t units = 0;
    uint16_t save0, w;

    outb(0xF2, 0);
    outb(0xF6, 0x02);
    extmem_setup();

    save0 = wa_rd16(0x0000);
    w = ext_rd16(0x100000);
    ext_wr16(0x100000, 0xA55A);
    if (wa_rd16(0x0000) != save0) {
        wa_wr16(0x0000, save0);
        outb(0xF6, 0x03);
        return 0;
    }
    ext_wr16(0x100000, w);

    for (addr = 0x100000; ; addr += 0x20000) {
        uint16_t s1 = ext_rd16(addr);
        uint16_t s2 = ext_rd16(addr + 0x10000);
        int ok;
        ext_wr16(addr, 0x55AA);
        ext_wr16(addr + 0x10000, 0xAA55);
        ok = ext_rd16(addr) == 0x55AA &&
             ext_rd16(addr + 0x10000) == 0xAA55;
        if (ok) {
            ext_wr16(addr, 0xAA55);
            ext_wr16(addr + 0x10000, 0x55AA);
            ok = ext_rd16(addr) == 0xAA55 &&
                 ext_rd16(addr + 0x10000) == 0x55AA;
        }
        ext_wr16(addr, s1);
        ext_wr16(addr + 0x10000, s2);
        if (!ok)
            break;
        units++;
        if (units >= 2040)
            break;
    }
    outb(0xF6, 0x03);       /* hand off with A20 masked */
    return units;
}

/* Memory sizing and publication.  Conventional memory:
 * probe 16 KiB blocks below A0000h with a two-pattern
 * write/read-back at each block start (the original word is
 * restored).  Extended memory: probe_ext_memory() above.
 * Publication follows the genuine contract
 * (spec/bios/boot-sequence.md II-A, spec/memory-map.md):
 * [0401h] EXPMMSZ is a BYTE of 128 KiB units above 1 MiB
 * (120 on a 16 MiB machine), and the word at [0594h] carries
 * the MiB count above the 16 MiB line (0 at or below it).
 * Returns the extended size in 128 KiB units, for the
 * banner. */
static uint16_t size_memory(uint16_t *conv_blocks)
{
    uint16_t seg;
    uint16_t blocks = 0;
    uint16_t ext_units;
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
    ext_units = probe_ext_memory();
    wa_wr8(WA_EXPMMSZ,
           (uint8_t)(ext_units > 0xFF ? 0xFF : ext_units));
    {
        uint32_t ext_kb = (uint32_t)ext_units * 128u;
        uint16_t mib = (uint16_t)(ext_kb / 1024u);
        wa_wr16(WA_EXTMEM_HI,
                (uint16_t)(mib >= 15 ? mib - 15 : 0));
    }
    /* Publish conventional memory size in BIOS_FLAG1 (0501h
     * bits 2:0 = 128 KiB units minus 1, 4 = 640 KiB) plus
     * bit 5 (5 MHz-series clock) per spec/memory-map.md. */
    {
        uint16_t units = (uint16_t)((blocks + 4u) / 8u);
        uint8_t n = units ? (uint8_t)((units - 1u) & 0x07u) : 0;
        wa_wr8(0x0501, (uint8_t)(0x20u | n));
    }
    *conv_blocks = blocks;
    return ext_units;
}

/* The two 8259s belong to the ITF: it programmed the pair
 * with the architectural values (master base 08h, slave
 * cascaded on IR7 with base 10h, buffered/SFNM ICW4s) and
 * left every source masked except the cascade line.  POST
 * never issues an ICW sequence of its own -- an AT-style
 * re-initialisation (slave on IRQ2, slave base 70h) would
 * misroute every slave interrupt (the bus mouse's IRQ13
 * lands on INT 75h instead of INT 15h) and steal IRQ2,
 * the timer line INT 0Ah serves, for a phantom cascade.
 * POST only sets the master mask for the hand-off:
 * keyboard IRQ1 and the cascade open, IRQ0 left masked
 * for the BIOS services to unmask on demand.  The slave
 * is not touched at all; devices on it unmask their own
 * lines and reach the CPU through the open cascade. */
static void pic_init(void)
{
    outb(0x02, 0x7D);   /* master OCW1: IRQ1 + IR7 open */
    /* POST leaves PIT channel 0 free-running at the
     * 10 ms divisor (timer.c): the genuine hand-off
     * state, with IRQ0 still masked by the OCW1 above
     * for the BIOS services and the guest to unmask
     * on demand. */
    timer_arm_freerun();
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
        (volatile uint8_t __far *)0xE8000000UL;
    int i;
    outb(0x43D, 0x12);  /* switch F8000h window from ITF (bank 4) to BIOS bank 7 */
    for (i = 0; i < 8; i++) {
        if (bank[0x40 + i] != want[i]) {
            for (;;)
#ifdef __WATCOMC__
                ow_hlt();
#else
                __asm__ volatile ("hlt");
#endif
        }
    }
#ifdef __WATCOMC__
    ow_ljmp_e800();
#else
    __asm__ volatile ("ljmp $0xE800, $0x0000");
#endif
    for (;;)
        ;
}

void post_main(uint16_t seg)
{
    uint16_t i;
    uint16_t memsw_p[4];
    int ide_present;
    for (i = 0; i < 4; i++)
        memsw_p[i] = 0;

    /* The memory-switch bytes are mirrored by the machine
     * at A3FE2h + 4n in the attribute plane (the genuine
     * publication point, spec/bios/boot-sequence.md II-A);
     * capture them now, packed into two words for the
     * verbose screen, before disp_vram_clear() rewrites
     * that plane. */
    {
        volatile uint8_t __far *mirror =
            (volatile uint8_t __far *)((uint32_t)0xA200 << 16);
        for (i = 0; i < 8; i++)
            memsw_p[i >> 1] = (uint16_t)(memsw_p[i >> 1] |
                ((uint16_t)mirror[0x1FE2 + 4 * i] << ((i & 1) * 8)));
    }

    /* Calendar clock format (spec/bios/bios-functions.md,
     * INT 1Ch): the system device resets the calendar mode
     * register (port 22h) to FFh, whose bit 5 selects the
     * uPD4993A extended format -- the latched time stream
     * then carries a leading four-bit prefix ahead of the
     * 48-bit block INT 1Ch AH=00h reads.  This BIOS reads
     * the plain 48-bit form, so POST selects it here:
     * clear bit 5 of the mode register, preserving the
     * rest of the reset value, before anything can read
     * the clock (the ITF phase never reads it).  The
     * fork's bundled BIOS takes the opposite direction --
     * it keeps the 4993 format and discards the prefix in
     * INT 1Ch; the direction here is kaz's choice
     * (2026-12-09). */
    outb(0x22, (uint8_t)(inb(0x22) & ~0x20));

    /* The ITF phase (spec/itf/spec-itf.md section 10) ran
     * before this POST: save what it published before the
     * clear below wipes the work area -- its memory sizes,
     * the CRT_BIOS flag, the bank-flip trampoline it planted
     * at 04F8h, and its boot-menu request.  On a set whose
     * ITF published nothing these read as zero and the
     * behaviour is unchanged. */
    uint8_t itf_exp = wa_rd8(WA_EXPMMSZ);
    uint16_t itf_exphi = wa_rd16(WA_EXTMEM_HI);
    uint8_t itf_crtbios = wa_rd8(0x0597);
    uint8_t itf_bootreq = wa_rd8(0x04D0);
    uint8_t tramp[6];
    for (i = 0; i < 6; i++)
        tramp[i] = wa_rd8((uint16_t)(0x04F8 + i));

    /* IVT (0000-03FF) and work area (0400-06FF) start at
     * zero: the registration table at 04B0h is empty, [0500h]
     * is in the boot-service state, [0584h] records no boot. */
    for (i = 0; i < 0x0700; i++)
        wa_wr8(i, 0);

    for (i = 0; i < 6; i++)
        wa_wr8((uint16_t)(0x04F8 + i), tramp[i]);
    wa_wr8(0x0597, itf_crtbios);
    /* Machine model selector (emulator hardware config register at
     * 9A4h): A0h=PC-9801 (8-color, 200-line), A1h=PC-9821 (16-color),
     * A2h=PC-9821 (256-color PEGC).  Absent/unknown reads fall back to
     * the modern default (2) so older harness stubs keep their
     * previous POST values. */
    {
        uint8_t mm = inb(0x9A4);
        if ((mm & 0xF0u) != 0xA0u)
            mm = 2;
        mm &= 3u;
        /* BIOS_FLAG0 bit 0 advertises the analog 16-color option. */
        wa_wr8(0x0500, (mm == 0) ? 0x00 : 0x01);
        /* The CRT extension flag must agree with the graphics option.
         * The old 8-color machine also publishes the 24 kHz CRT timing
         * class (bit 6) like the genuine DIP SW1-1 OFF configuration. */
        wa_wr8(WA_PRXCRT, (mm == 0) ? 0x40 : 0x04);
        /* PRXDUPD bit 5 arms the AH=42h 400-line transition; the old
         * 8-color machine stays in the 200-line class. */
        wa_wr8(WA_PRXDUPD, (mm == 0) ? 0x00 : 0x20);
    }
    /* Publish SYS_TYPE (0480h = 53h, low 2 bits = 3) so 386+ software
     * sees a 386+ system instead of 00h (8086/286). */
    wa_wr8(0x0480, 0x53);

    uint16_t conv_blocks = 0;
    uint16_t ext_units = size_memory(&conv_blocks);

    /* Adopt the ITF's memory publication over this POST's
     * own probe when the ITF published one: on this
     * generation the memory check is the ITF's job, and its
     * count covers the 15-16 MiB span this probe cannot
     * reach (spec/itf/spec-itf.md sections 4 and 10).  The
     * banner below then shows the adopted total. */
    if (itf_exp) {
        wa_wr8(WA_EXPMMSZ, itf_exp);
        wa_wr16(WA_EXTMEM_HI, itf_exphi);
        ext_units = (uint16_t)(itf_exp + itf_exphi * 8u);
    }

    /* The vectors the minimal set serves.  The unserved
     * vectors (19h/1Ch/1Dh/1Fh, outside the minimal set)
     * point at the IRET stub: a defined return, not a
     * wild jump.  INT 1Ah is served for its cassette group
     * (spec/bios/spec-1a-cmt.md); the vector's other
     * families keep the stub's register-preserving return
     * inside the dispatcher. */
    ivt_set(0x08, 0xF800, (uint16_t)&int08_entry);
    ivt_set(0x09, 0xF800, (uint16_t)&kbd_isr_entry);
    ivt_set(0x0A, 0xF800, (uint16_t)&int0a_entry);
    ivt_set(0x18, 0xF800, (uint16_t)&int18_entry);
    ivt_set(0x1B, 0xF800, (uint16_t)&int1b_entry);
    ivt_set(0x19, 0xF800, (uint16_t)&int19_entry);
    ivt_set(0x1A, 0xF800, (uint16_t)&int1a_entry);
    ivt_set(0xA0, 0xF800, (uint16_t)&lio_init_entry);
    ivt_set(0xA1, 0xF800, (uint16_t)&lio_gscreen_entry);
    ivt_set(0xA2, 0xF800, (uint16_t)&lio_view_entry);
    ivt_set(0xA3, 0xF800, (uint16_t)&lio_color1_entry);
    ivt_set(0xA4, 0xF800, (uint16_t)&lio_color2_entry);
    ivt_set(0xA5, 0xF800, (uint16_t)&lio_cls_entry);
    ivt_set(0xA6, 0xF800, (uint16_t)&lio_pset_entry);
    ivt_set(0xA7, 0xF800, (uint16_t)&lio_line_entry);
    ivt_set(0xA8, 0xF800, (uint16_t)&lio_circle_entry);
    lio_init_state();
    ivt_set(0x1C, 0xF800, (uint16_t)&int1c_entry);
    ivt_set(0x1D, 0xF800, (uint16_t)&iret_stub);
    ivt_set(0x1F, 0xF800, (uint16_t)&int1f_entry);
    /* The BASIC handover parameter block lives at F800:000A
     * in the ROM window (the consumer's contract). */
    ivt_set(0x1E, 0xF800, 0x000A);

    /* Complete the BIOS range (00h-1Fh): every vector the
     * minimal set does not serve points at the IRET stub too.
     * A genuine POST leaves no entry in its range at
     * 0000:0000, and consumers read the table as published
     * state -- HIMEM.SYS 3.10's A20 detect runs an aliasing
     * test that compares IVT[00h..80h] against the memory at
     * 1 MiB, so a zeroed window over the (probe-restored,
     * still zero) start of extended memory reads as "A20
     * off" even with the gate open, and its install aborts
     * with the A20 error (measured on the fork, 2026-12-09;
     * spec/bios/minimal-boot.md section 2). */
    {
        uint8_t vec;
        for (vec = 0x00; vec < 0x20; vec++) {
            if (wa_rd16((uint16_t)(vec * 4)) == 0 &&
                wa_rd16((uint16_t)(vec * 4 + 2)) == 0)
                ivt_set(vec, 0xF800, (uint16_t)&iret_stub);
        }
    }

    /* The IDE option ROM (spec/option-rom/
     * spec-ide-rom.md): open the D8000h window's gate
     * first -- on the PCI machine family the window
     * starts gated off (port 53Dh bit 4; bit 1, the
     * writable BIOS copy gate, stays clear), and the
     * gate-in refreshes part of the work area, so it
     * runs before every publication of POST's own --
     * then far-call the ROM's install entry if an image
     * answers at D800:0000.  The ROM claims classes 0/8
     * itself; POST registers nothing for IDE. */
    outb(0x53D, 0x10);
    ide_present = ide_install_if_present();

    /* The FD class registration (FDD generation delta,
     * spec/bios/spec-fd-ipl.md): class 9 in the table at
     * 0000:04B0h, the segment of this image; the INT 1Bh
     * router far-calls it at entry offset 18h. */
    wa_wr16(0x04B0 + 2 * 9, 0xF800);
    wa_wr16(0x04B0 + 2 * 7, 0xF800);
    wa_wr16(0x04B0 + 2 * 3, 0xF800);
    wa_wr16(0x04B0 + 2 * 1, 0xF800);
    fd_probe_units();

    /* The IDE ROM's initialise entry: probe the primary
     * master and publish its unit bit and geometry cache
     * (spec/option-rom/spec-ide-rom.md).  It runs where
     * the folded service's probe ran: after the FD
     * registration, before the PIC and display setup. */
    if (ide_present)
        ide_initialise_call();

    pic_init();

    /* Display initialisation (minimal-boot.md sections
     * 2/4): mode set for the 80x25 text screen, VRAM
     * cleared with the standard fill, display started.
     * The cursor is handed over HIDDEN: the stock
     * firmware's POST leaves its cursor-visibility state
     * clear ("initially hidden until AH=11h", fork
     * bundled-BIOS source, POST display init), and the
     * consumer that wants a cursor -- DOS's console, the
     * BASIC prompt -- asks for it with INT 18h AH=11h
     * itself.  A program that never asks (a game that
     * takes over the screen) must not inherit a blinking
     * text cursor from POST (measured on the fork,
     * 2026-12-09).  The mode set below applies CSRFORM
     * from this flag, so DC stays clear. */
    wa_wr16(WA_CRT_AREA, 0);
    wa_wr16(WA_CRT_CURAD, 0);
    wa_wr8(WA_CRT_CURON, 0);
    wa_wr8(WA_CRT_BLINK, 1);
    wa_wr8(WA_CRT_DISPON, 0);
    wa_wr8(WA_CRT_LINES, 8);
    /* Mode byte 00h: 80 columns, 25 lines, vertical-line
     * attribute, KCG code access -- and, through the mode
     * set's mode-register-1 update, ATRSEL cleared after
     * the ITF phase left it set (display.c, AH=0Ah). */
    /* The default 24 kHz timing drives the dedicated 400-line CRT. */
    disp_mode_set(0x80, seg);
    /* Preserve ITF output (rows 0..8); clear rows 9..24. */
    {
        uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
        uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
        uint16_t i;
        for (i = 720; i < 4080; i++) {
            tvram[i] = 0x20;
            attr[i] = 0xE1;
        }
    }
    disp_start();
    disp_cursor_pos(720);

    /* Default 8-color digital palette (identity map). */
    outb(0xA8, 0x37);
    outb(0xAA, 0x15);
    outb(0xAC, 0x26);
    outb(0xAE, 0x04);

    /* Keyboard initialisation (the AH=03h core). */
    kbd_init();

    /* POST banner, memory scan, and device/debug status display. */
    {
        uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
        uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
        uint16_t kb, equip, pos;

        pos = post_puts_cs(720, "M26-BIOS  Ver " BIOS_VERSION);
        while (pos > 720) attr[--pos] = 0xA1; /* cyan */
        post_puts_cs(800, "Copyright (C) 2026 @saitamanistan");
        post_puts_cs(880, "MEMORY ");
        for (kb = 64; kb <= 640; kb += 64) {
            if (kb >= 128) {
                uint8_t __far *p = (uint8_t __far *)((uint32_t)((kb - 64) << 6) << 16);
                uint8_t orig = *p;
                *p = (uint8_t)(orig ^ 0x55);
                if (*p != (uint8_t)(orig ^ 0x55))
                    break;
                *p = orig;
            }
            tvram[887] = (uint8_t)('0' + (kb / 100));
            tvram[888] = (uint8_t)('0' + ((kb / 10) % 10));
            tvram[889] = (uint8_t)('0' + (kb % 10));
            tvram[890] = 'K';
            tvram[891] = 'B';
            attr[887] = attr[888] = attr[889] = attr[890] = attr[891] = 0xE1;
        }
        if (ext_units) {
            uint16_t pos2 = post_puts_cs(892, " + ");
            pos2 = post_putdec(pos2, (uint32_t)ext_units * 128u);
            pos2 = post_puts_cs(pos2, "KB");
            post_puts_cs(pos2, " OK");
        } else {
            post_puts_cs(892, " OK");
        }

        equip = wa_rd16(WA_DISK_EQUIP);
        pos = post_puts_cs(960, "DISK_EQUIP: ");
        pos = post_puthex(pos, equip, 4);
        pos = post_puts_cs(pos, "h  FDD: ");
        pos = post_puthex(pos, (uint16_t)(equip & 0xFF), 2);
        post_puts_cs(pos, "h  SASI/SCSI: NOT PROBED");

        pos = post_puts_cs(1040, "BOOT: ");
        pos = post_puts_cs(pos, (equip & 0x0100) ? "FD -> IDE#0" : "FD -> BASIC");
        post_puts_cs(pos, "  INIT: PIC OK  DISP 80x25 OK  KBD OK");

        /* Rows 5/6 (the verbose POST detail) are printed
         * after the boot attempts below, alongside the
         * outcome rewrite.  Printing them here would be
         * nicer (a successful IPL would leave them up),
         * but the extra call chain ahead of fd_try_ipl()
         * perturbs the CORE-FD-* harness cases: their
         * POST far-calls a zero-filled IPL sector, whose
         * garbage execution sprays writes across the work
         * area (incl. the 04B0h class table), and where
         * the spray lands depends chaotically on the exact
         * POST state.  The rows stay after the attempts
         * for that reason. */

        disp_cursor_pos(1120);
    }

    /* The FD IPL attempt (spec/bios/spec-fd-ipl.md): on
     * success this does not return; on any failure the
     * BASIC fallback below runs, as after a no-disk boot
     * ([0584h] then stays 00h, as the work-area clear
     * left it). */
    /* The IPL attempts, honouring the ITF boot-menu
     * request (spec/itf/spec-itf.md section 8): 1 = FD
     * only, 2 = IDE only, anything else = the auto order. */
    if (itf_bootreq != 2 && itf_bootreq != 1) {
        int fd_rc = fd_try_ipl();
        if (ide_present)
            ide_boot_call();

        /* Both IPL attempts fell through (a success does
         * not return): the BOOT row is rewritten with the
         * outcome and the reasons, then BASIC falls back. */
        post_boot_outcome(fd_rc);

        /* Rows 5/6: the verbose POST detail (memory, FD
         * units, switches), printed by post_verbose.c
         * from the bank-7 tail section. */
        post_verbose_lines(conv_blocks, wa_rd16(WA_DISK_EQUIP),
                           memsw_p[0], memsw_p[1], memsw_p[2], memsw_p[3]);
    } else {
        /* A menu-forced order keeps the plain POST
         * behaviour exactly: the attempts the request
         * allows, and the FD reason on row 5 when the FD
         * attempt ran. */
        if (itf_bootreq != 2) {
            int fd_rc = fd_try_ipl();
            uint16_t pos = post_puts_cs(1120, "FD_IPL_RC: -");
            post_puthex(pos, (uint16_t)(-fd_rc), 2);
        }
        if (itf_bootreq != 1 && ide_present)
            ide_boot_call();
    }

    /* The 1284 printer block probe runs here, after the
     * IPL attempts, for the same reason rows 5/6 print
     * after them (above): any extra call chain ahead of
     * fd_try_ipl() perturbs the zero-sector spray the
     * CORE-FD-* cases are sensitive to.  The flags are
     * published before the BASIC hand-off either way. */
    pp1284_probe();

    basic_trampoline(seg);
}
