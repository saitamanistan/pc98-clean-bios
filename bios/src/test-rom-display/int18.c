/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* test-rom-display -- INT 18h entry and dispatch.
 *
 * The entry stub is the one place assembly appears, and only as
 * inline asm inside this C file, per the project language
 * policy (launch plan section 2): the interrupt ABI fixes its
 * shape.  It saves every register, builds a far pointer to the
 * saved frame, and calls the C dispatcher; documented outputs
 * (AH=0Bh AL) are written back through the frame.
 *
 * Dispatch regime: the minimal set implements the genuine main
 * table (AH <= 1Eh).  AH = 20h-3Fh is unserved in the main-table
 * regime and AH >= 40h belongs to the graphics module; both
 * fall through unserved here (spec/bios/minimal-boot.md sections
 * 4-5; whether the minimal BIOS publishes the [0597h] regime
 * byte as the genuine ROM does is UNVERIFIED there).
 */

#include <stdint.h>
#include "display.h"

int display_dispatch(struct saved_regs __far *r, uint16_t seg);

void int18_dispatch(struct saved_regs __far *r, uint16_t img_seg)
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    if (ah <= 0x1E)
        (void)display_dispatch(r, img_seg);
    /* Anything else: registers returned unchanged. */
}

__asm__(
    ".text\n"
    ".globl int18_entry\n"
    "int18_entry:\n"
    "  push %ax\n"
    "  push %bx\n"
    "  push %cx\n"
    "  push %dx\n"
    "  push %si\n"
    "  push %di\n"
    "  push %bp\n"
    "  push %ds\n"
    "  push %es\n"
    "  mov %sp, %bp\n"
    "  push %cs\n"        /* arg 2: image segment */
    "  push %ss\n"        /* arg 1: far pointer to the frame */
    "  push %bp\n"
    "  call int18_dispatch\n"
    "  add $6, %sp\n"
    "  pop %es\n"
    "  pop %ds\n"
    "  pop %bp\n"
    "  pop %di\n"
    "  pop %si\n"
    "  pop %dx\n"
    "  pop %cx\n"
    "  pop %bx\n"
    "  pop %ax\n"
    "  iret\n"
);
