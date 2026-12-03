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
 * Stage 1 (this file): the entry, the IVT/work-area clear,
 * and the trampoline.  Memory sizing, the IVT installation
 * and the PIC/display/keyboard initialisation land in the
 * following stages.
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
 * deliberately does not serve (INT 19h/1Ah/1Ch/1Dh/1Fh are
 * outside the minimal set, spec/bios/minimal-boot.md
 * section 9): a caller meets a defined return, not a wild
 * jump. */
__asm__(
    ".text\n"
    ".globl iret_stub\n"
    "iret_stub:\n"
    "  iret\n"
);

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

    basic_trampoline(seg);
}
