/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int1e_thunk.S -- the INT 1Eh seat at window offset
 * 7FECh (FD80:27ECh), the address NEC MS-DOS forces
 * into the INT 1Eh vector during SYSINIT
 * (spec/bios/spec-dos-fixed-entry.md).  The genuine
 * image has a designed thunk there -- a near call to
 * an unidentified routine, then retf.  Until a caller
 * of the seat is identified, this BIOS deliberately
 * provides the minimum the seat must not fail at: a
 * lone retf, touching no register, flag or memory
 * cell, pinned by an ASSERT in bios.ld.  (Before this
 * the seat was zeros -- a zero-slide into the reset
 * vector if ever reached as a far entry.)
 */
	.code16
	.section .text.int1e,"ax",@progbits
	.globl int1e_thunk
int1e_thunk:
	lret
