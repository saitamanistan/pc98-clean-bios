/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later
 *
 * In-house 32-bit shifts for the BASIC banks, replacing the
 * libgcc helpers __ashlsi3 and __lshrsi3.  Regparmcall multilib
 * convention: value in DX:AX, count in CX (masked to 31 by the
 * helper), result in DX:AX.
 */
	.code16

	.section .text.rint_ashlsi3, "ax"
	.globl __ashlsi3
__ashlsi3:
	and	$31, %cx
	jcxz	.Lashl_done
.Lashl_loop:
	shl	%ax
	rcl	%dx
	loop	.Lashl_loop
.Lashl_done:
	ret

	.section .text.rint_lshrsi3, "ax"
	.globl __lshrsi3
__lshrsi3:
	and	$31, %cx
	jcxz	.Llshr_done
.Llshr_loop:
	shr	%dx
	rcr	%ax
	loop	.Llshr_loop
.Llshr_done:
	ret
