/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int18.c -- INT 18h entry and dispatch.
 *
 * The entry stub is inline asm because the interrupt ABI
 * fixes its shape (the pattern of src/test-rom-display/): it
 * saves every register, builds a far pointer to the saved
 * frame, and calls the C dispatcher; documented outputs are
 * written back through the frame.
 *
 * Dispatch regime: the minimal set implements the genuine
 * main table.  Display functions go to display.c, keyboard
 * functions to keyboard.c; anything else in the table is
 * outside the minimal set and returns with registers
 * unchanged.  AH=06h/09h in particular stay unimplemented -
 * the genuine ROM does not provide them.
 */

#include <stdint.h>
#include "bios.h"

void int18_dispatch(struct saved_regs __far *r, uint16_t img_seg)
{
    if (display_dispatch(r, img_seg))
        return;
    if (graphics_dispatch(r, img_seg))
        return;
    (void)kbd_dispatch(r, img_seg);
}

#ifndef __WATCOMC__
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
#endif
