/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int1b.c -- INT 1Bh, the disk-class router.  The genuine
 * entry does not dispatch on AH: the device class is the
 * high nibble of AL, the class segment is the word at
 * 0000:04B0h + 2*class in the registration table, and a
 * registered class is far-called at its entry offset 18h
 * (spec/bios/bios-functions.md, INT 1Bh; this corrects
 * the AH >> 4 reading the M0 stub was written with, which
 * no measurement supported).  An unregistered class
 * returns with CF set in the caller's stacked FLAGS.
 *
 * Register state at the far call: the pushes that built
 * the frame did not disturb the registers themselves, so
 * BX, CX, DX, SI, DI, DS and ES still carry the caller's
 * values; AX carries the class segment and BP the frame
 * base, and the authoritative copy of every register --
 * AX and BP included -- is the saved-register frame at
 * SS:BP.  Class entries are written against the frame
 * (the FD class is).  The class entry returns with a
 * plain RETF; the stub's pops then read the frame afresh,
 * so the handler's frame writes are what the caller gets
 * back at the IRET.
 *
 * The frame the body works on is a copy on the BIOS-owned
 * stack (the POST stack, 0030:FFFE), not the caller's
 * stack: boot loaders call INT 1Bh on shallow stacks of
 * their own with live data immediately below (the MS-DOS
 * IPL: SS:SP = 0000:028Ah, its parameter table at
 * 0000:0200h; spec/bios/spec-fd-ipl.md, "The IPL's
 * stack").  The entry stub builds the frame on the
 * caller's stack (24 bytes with the CPU's pushes -- the
 * call's whole caller-stack cost), copies it to the BIOS
 * stack, and copies it back before the restoring pops;
 * the handler's working depth never touches the caller's
 * stack.
 */

#include <stdint.h>
#include "bios.h"

/* Look the class up; on an unregistered class, set CF in
 * the stacked FLAGS word (11 words above the frame base:
 * 9 saved registers, then the CPU-pushed IP, CS, FLAGS)
 * and return 0.  On a registered class, return its
 * segment with the frame untouched. */
uint16_t int1b_classseg(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t class_ = (uint8_t)((r->ax & 0x00FF) >> 4);
    uint16_t class_seg = wa_rd16((uint16_t)(0x04B0 + 2 * class_));
    (void)seg;
    if (class_seg == 0)
        ((uint16_t __far *)r)[11] |= 0x0001;
    return class_seg;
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
    /* Switch to the BIOS stack and copy the 12-word frame
     * (9 registers + the CPU's IP/CS/FLAGS) across.  Every
     * register is scratch from here: the caller's set is
     * safe in the frame just built.  The caller's SS and
     * frame offset are saved above the copy (at frame+26
     * and frame+24) for the trip back. */
    "  mov %ss, %ax\n"
    "  mov %bp, %bx\n"
    "  mov $0x0030, %cx\n"
    "  mov %cx, %ss\n"
    "  mov $0x00FE, %sp\n"
    "  push %ax\n"
    "  push %bx\n"
    "  mov %ax, %ds\n"
    "  mov %bx, %si\n"
    "  add $22, %si\n"
    "  std\n"
    "  mov $12, %cx\n"
    "2:\n"
    "  lodsw\n"
    "  push %ax\n"
    "  loop 2b\n"
    "  cld\n"
    "  mov %sp, %bp\n"
    "  push %cs\n"
    "  push %ss\n"
    "  push %bp\n"
    "  call int1b_classseg\n"
    "  add $6, %sp\n"
    "  test %ax, %ax\n"
    "  jz 1f\n"
    /* Far-call class_seg:0018h: build the return address
     * and the target on the stack and RETF into the class
     * entry; its RETF lands on int1b_resume.  The 8086
     * has no push-immediate, so the two constants travel
     * through BX, whose caller value the frame still
     * holds (offset 14) and which is restored before the
     * RETF.  BP still addresses the frame and SS:BP is
     * the frame's address, which is the hand-off the
     * class entries are written against.  The pops at 1:
     * read the frame afresh, so frame writes the handler
     * made are what the caller gets back. */
    "  push %cs\n"
    "  mov $int1b_resume, %bx\n"
    "  push %bx\n"
    "  push %ax\n"
    "  mov $0x18, %bx\n"
    "  push %bx\n"
    "  mov 14(%bp), %bx\n"
    "  retf\n"
    "int1b_resume:\n"
    "1:\n"
    /* Copy the (possibly handler-modified) frame back over
     * the caller's frame, switch back to the caller's
     * stack, and let the pops below restore from it. */
    "  mov 24(%bp), %bx\n"
    "  mov 26(%bp), %ax\n"
    "  mov %ax, %es\n"
    "  mov %bx, %di\n"
    "  mov $0x0030, %ax\n"
    "  mov %ax, %ds\n"
    "  mov %bp, %si\n"
    "  mov $12, %cx\n"
    "  cld\n"
    "  rep movsw\n"
    "  mov %es, %ax\n"
    "  mov %ax, %ss\n"
    "  mov %bx, %sp\n"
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
