/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Entry stub for the libgcc differential-test driver.
 * The host runner loads the flat image at segment 0x1000 with
 * SS:SP and DS set up, starts execution here, and stops it when
 * the program counter reaches diff_halt.
 */
	.code16
	.section .text.entry
	.globl _start
_start:
	call diff_main
	.globl diff_halt
diff_halt:
	hlt
	jmp diff_halt
