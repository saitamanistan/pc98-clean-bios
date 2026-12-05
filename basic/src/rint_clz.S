/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later
 *
 * In-house count-leading-zeros for the BASIC banks, replacing
 * the libgcc helper __clzsi2.  Regparmcall multilib convention:
 * argument in DX:AX, result in AX.  This implementation is a
 * plain bit scan and needs no lookup table, so the 256-byte
 * __clz_tab data object is no longer pulled into either bank.
 * clz(0) is 32, matching the libgcc behaviour the differential
 * runner pins.
 */
	.code16

	.section .text.rint_clzsi2, "ax"
	.globl __clzsi2
__clzsi2:
	test	%dx, %dx
	jnz	.Lclz_hi
	test	%ax, %ax
	jz	.Lclz_zero
	mov	%ax, %dx	/* scan the low word, base count 16 */
	mov	$16, %ax
	jmp	.Lclz_scan
.Lclz_hi:
	xor	%ax, %ax	/* scan the high word, base count 0 */
.Lclz_scan:
	shl	%dx
	jc	.Lclz_done
	inc	%ax
	jmp	.Lclz_scan
.Lclz_done:
	ret
.Lclz_zero:
	mov	$32, %ax
	ret
