/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int1b.c -- INT 1Bh, the disk-class router
 * (spec/bios/boot-sequence.md section I-2): the class is
 * AH >> 4; the class segment is the word at
 * 0000:04B0h + 2*class in the registration table; a
 * registered class is far-called at its entry offset 18h.
 *
 * M0 registers no class - the table is empty in the
 * minimal image (the FD class arrives with the deferred
 * FD stage) - so every call here is to an unregistered
 * class and returns with CF set in the caller's stacked
 * FLAGS.  The far-call path lands with the first stage
 * that registers a class.
 */

#include <stdint.h>
#include "bios.h"

void int1b_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t class_ = (uint8_t)((r->ax >> 8) >> 4);
    uint16_t class_seg = wa_rd16((uint16_t)(0x04B0 + 2 * class_));
    (void)seg;
    (void)class_seg;   /* no class can be registered in M0 */
    /* The stacked FLAGS word sits 11 words above the frame
     * base: 9 saved registers, then the CPU-pushed IP, CS
     * and FLAGS.  Set CF there; the stub's IRET returns it
     * to the caller. */
    ((uint16_t __far *)r)[11] |= 0x0001;
}

__asm__(
    ".text\n"
    ".globl int1b_entry\n"
    "int1b_entry:\n"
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
    "  push %cs\n"
    "  push %ss\n"
    "  push %bp\n"
    "  call int1b_dispatch\n"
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
