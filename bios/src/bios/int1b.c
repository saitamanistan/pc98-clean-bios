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
 * values; BP addresses the saved-register frame at SS:BP,
 * and the authoritative copy of every register is that
 * frame.  Class entries are written against the frame
 * (the FD class is).  The class entry returns with a
 * plain RETF; the stub's pops then read the frame afresh,
 * so the handler's frame writes are what the caller gets
 * back at the IRET.
 *
 * Stack discipline (spec/bios/bios-functions.md, INT 1Bh,
 * "Stack contract"): the whole service runs on the
 * caller's stack, as the reference firmware's hand-written
 * router does -- there is no BIOS-owned runtime stack.
 * An earlier form of this router copied the frame to a
 * BIOS stack at 0030:00FE; that stack top is physical
 * 0003FEh, inside the IVT page, and every call's working
 * depth (168 bytes on the FD READ path, harness-measured
 * 2026-12-09) wrote through vectors D6h-DFh -- among them
 * the FreeDOS kernel's INT DCh service vector, which left
 * FreeDOS(98) at a stable prompt with a dead keyboard
 * (fork-measured 2026-12-09).  The budget the caller's
 * stack imposes is set by the shallowest measured caller,
 * the MS-DOS IPL (SS:SP = 0000:028Ah, its live parameter
 * table at 0000:0200h-0208h): the chain's footprint below
 * the caller's SP must stay above 0209h on that geometry
 * and out of the D6h-DFh vector band on the POST hand-off
 * geometry (SS:SP = 0000:0400h).  CORE-INT1B-CALLER-STACK
 * pins both.
 */

#include <stdint.h>
#include "bios.h"

#ifndef __WATCOMC__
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
    /* Preserve caller interruptability (IF=1) during slow FDD polling so
     * OPNA BGM (INT 14h) and VSYNC (INT 0Ah) continue playing on disk loads. */
    "  testw $0x0200, 22(%bp)\n"
    "  jz 0f\n"
    "  sti\n"
    "0:\n"
    /* Look the class up inline.  The class is the high
     * nibble of the caller's AL (frame offset 16); the
     * class segment is the word at 0000:04B0h + 2*class.
     * DS is borrowed for the read and restored at once;
     * every register's caller value is safe in the frame.
     * The 8086 shifts by one only, so the table index is
     * formed as (AL >> 3) & 1Eh, which is (AL >> 4) * 2. */
    "  mov 16(%bp), %bx\n"
    "  xor %bh, %bh\n"
    "  shr $1, %bx\n"
    "  shr $1, %bx\n"
    "  shr $1, %bx\n"
    "  and $0x1E, %bx\n"
    "  push %ds\n"
    "  xor %ax, %ax\n"
    "  mov %ax, %ds\n"
    "  mov 0x04B0(%bx), %ax\n"
    "  pop %ds\n"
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
     * class entries are written against.  The pops at 2:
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
    "  jmp 2f\n"
    /* Unregistered class: set CF in the stacked FLAGS
     * word (11 words above the frame base: 9 saved
     * registers, then the CPU-pushed IP, CS, FLAGS). */
    "1:\n"
    "  orw $0x0001, 22(%bp)\n"
    "2:\n"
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
