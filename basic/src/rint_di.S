/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later
 *
 * In-house 64-bit helpers for the BASIC banks, replacing the
 * libgcc __muldi3 and __lshrdi3.  These use the gcc-ia16
 * memory-return convention of the regparmcall multilib:
 *
 *   in:  AX = pointer to the 8-byte result area; the arguments
 *        follow the return address on the stack (two 64-bit
 *        values for __muldi3; one 64-bit value and one int for
 *        __lshrdi3)
 *   out: AX = the result pointer; the callee removes the stack
 *        arguments (ret $16 / ret $10)
 *
 * __muldi3 stores its result through SS (the libgcc choice for
 * this entry point) and __lshrdi3 through DS (likewise); every
 * environment these run in has DS == SS, and mirroring the
 * original choice keeps the contract identical either way.
 */
	.code16

	.section .text.rint_ashldi3, "ax"
	.globl __ashldi3
/* stack frame: 8(%bp)=w0 10(%bp)=w1 12(%bp)=w2 14(%bp)=w3
 *              16(%bp)=count ; SI = result pointer */
__ashldi3:
	push	%si
	push	%di
	push	%bp
	mov	%sp, %bp
	xchg	%ax, %si	/* SI = result pointer */
	mov	16(%bp), %di	/* DI = count */
	test	%di, %di
	jz	.Lshl_copy
	cmp	$32, %di
	jae	.Lshl_big
	/* 0 < count < 32 */
	mov	%di, %cx
	mov	8(%bp), %ax
	mov	10(%bp), %dx
	call	__ashlsi3	/* DX:AX = low pair << count */
	mov	%ax, (%si)
	mov	%dx, 2(%si)
	mov	%di, %cx
	mov	12(%bp), %ax
	mov	14(%bp), %dx
	call	__ashlsi3	/* DX:AX = high pair << count */
	push	%ax
	push	%dx
	mov	$32, %cx
	sub	%di, %cx	/* 32 - count */
	mov	8(%bp), %ax
	mov	10(%bp), %dx
	call	__lshrsi3	/* DX:AX = low pair >> (32-count) */
	pop	%cx		/* high pair result high */
	or	%cx, %dx
	mov	%dx, 6(%si)
	pop	%cx		/* high pair result low */
	or	%cx, %ax
	mov	%ax, 4(%si)
	jmp	.Lshl_out
.Lshl_big:
	cmp	$64, %di
	jae	.Lshl_zero
	mov	%di, %cx
	sub	$32, %cx	/* count - 32 */
	mov	8(%bp), %ax
	mov	10(%bp), %dx
	call	__ashlsi3
	mov	%ax, 4(%si)
	mov	%dx, 6(%si)
	xor	%ax, %ax
	mov	%ax, (%si)
	mov	%ax, 2(%si)
	jmp	.Lshl_out
.Lshl_zero:
	xor	%ax, %ax
	mov	%ax, (%si)
	mov	%ax, 2(%si)
	mov	%ax, 4(%si)
	mov	%ax, 6(%si)
	jmp	.Lshl_out
.Lshl_copy:
	mov	8(%bp), %ax
	mov	%ax, (%si)
	mov	10(%bp), %ax
	mov	%ax, 2(%si)
	mov	12(%bp), %ax
	mov	%ax, 4(%si)
	mov	14(%bp), %ax
	mov	%ax, 6(%si)
.Lshl_out:
	mov	%si, %ax	/* return result pointer */
	pop	%bp
	pop	%di
	pop	%si
	ret	$10

	.section .text.rint_lshrdi3, "ax"
	.globl __lshrdi3
/* stack frame: 8(%bp)=w0 10(%bp)=w1 12(%bp)=w2 14(%bp)=w3
 *              16(%bp)=count ; SI = result pointer */
__lshrdi3:
	push	%si
	push	%di
	push	%bp
	mov	%sp, %bp
	xchg	%ax, %si	/* SI = result pointer */
	mov	16(%bp), %di	/* DI = count */
	test	%di, %di
	jz	.Ldi_copy
	cmp	$32, %di
	jae	.Ldi_big
	/* 0 < count < 32 */
	mov	%di, %cx
	mov	12(%bp), %ax
	mov	14(%bp), %dx
	call	__lshrsi3	/* DX:AX = high pair >> count */
	mov	%ax, 4(%si)
	mov	%dx, 6(%si)
	mov	%di, %cx
	mov	8(%bp), %ax
	mov	10(%bp), %dx
	call	__lshrsi3	/* DX:AX = low pair >> count */
	push	%ax
	push	%dx
	mov	$32, %cx
	sub	%di, %cx	/* 32 - count */
	mov	12(%bp), %ax
	mov	14(%bp), %dx
	call	__ashlsi3	/* DX:AX = high pair << (32-count) */
	pop	%cx		/* low pair result high */
	or	%cx, %dx
	mov	%dx, 2(%si)
	pop	%cx		/* low pair result low */
	or	%cx, %ax
	mov	%ax, (%si)
	jmp	.Ldi_out
.Ldi_big:
	cmp	$64, %di
	jae	.Ldi_zero
	mov	%di, %cx
	sub	$32, %cx	/* count - 32 */
	mov	12(%bp), %ax
	mov	14(%bp), %dx
	call	__lshrsi3
	mov	%ax, (%si)
	mov	%dx, 2(%si)
	xor	%ax, %ax
	mov	%ax, 4(%si)
	mov	%ax, 6(%si)
	jmp	.Ldi_out
.Ldi_zero:
	xor	%ax, %ax
	mov	%ax, (%si)
	mov	%ax, 2(%si)
	mov	%ax, 4(%si)
	mov	%ax, 6(%si)
	jmp	.Ldi_out
.Ldi_copy:
	mov	8(%bp), %ax
	mov	%ax, (%si)
	mov	10(%bp), %ax
	mov	%ax, 2(%si)
	mov	12(%bp), %ax
	mov	%ax, 4(%si)
	mov	14(%bp), %ax
	mov	%ax, 6(%si)
.Ldi_out:
	mov	%si, %ax	/* return the result pointer */
	pop	%bp
	pop	%di
	pop	%si
	ret	$10

	.section .text.rint_muldi3, "ax"
	.globl __muldi3
/* stack frame: 8(%bp)=a0 10(%bp)=a1 12(%bp)=a2 14(%bp)=a3
 *              16(%bp)=b0 18(%bp)=b1 20(%bp)=b2 22(%bp)=b3
 * locals: -10(%bp)=result pointer, -8..-2(%bp)=r0..r3 */
__muldi3:
	push	%si
	push	%di
	push	%bp
	mov	%sp, %bp
	sub	$10, %sp
	mov	%ax, -10(%bp)	/* result pointer */
	xor	%ax, %ax
	mov	%ax, -8(%bp)
	mov	%ax, -6(%bp)
	mov	%ax, -4(%bp)
	mov	%ax, -2(%bp)
	/* a0*b0 -> r0,r1,r2,r3 */
	mov	8(%bp), %ax
	mulw	16(%bp)
	add	%ax, -8(%bp)
	adc	$0, %dx
	add	%dx, -6(%bp)
	adcw	$0, -4(%bp)
	adcw	$0, -2(%bp)
	/* a0*b1 -> r1,r2,r3 */
	mov	8(%bp), %ax
	mulw	18(%bp)
	add	%ax, -6(%bp)
	adc	$0, %dx
	add	%dx, -4(%bp)
	adcw	$0, -2(%bp)
	/* a1*b0 -> r1,r2,r3 */
	mov	10(%bp), %ax
	mulw	16(%bp)
	add	%ax, -6(%bp)
	adc	$0, %dx
	add	%dx, -4(%bp)
	adcw	$0, -2(%bp)
	/* a0*b2 -> r2,r3 */
	mov	8(%bp), %ax
	mulw	20(%bp)
	add	%ax, -4(%bp)
	adc	$0, %dx
	add	%dx, -2(%bp)
	/* a1*b1 -> r2,r3 */
	mov	10(%bp), %ax
	mulw	18(%bp)
	add	%ax, -4(%bp)
	adc	$0, %dx
	add	%dx, -2(%bp)
	/* a2*b0 -> r2,r3 */
	mov	12(%bp), %ax
	mulw	16(%bp)
	add	%ax, -4(%bp)
	adc	$0, %dx
	add	%dx, -2(%bp)
	/* a0*b3 -> r3 */
	mov	8(%bp), %ax
	mulw	22(%bp)
	add	%ax, -2(%bp)
	/* a1*b2 -> r3 */
	mov	10(%bp), %ax
	mulw	20(%bp)
	add	%ax, -2(%bp)
	/* a2*b1 -> r3 */
	mov	12(%bp), %ax
	mulw	18(%bp)
	add	%ax, -2(%bp)
	/* a3*b0 -> r3 */
	mov	14(%bp), %ax
	mulw	16(%bp)
	add	%ax, -2(%bp)
	/* store the result through SS, as the original does */
	mov	-10(%bp), %si
	mov	-8(%bp), %ax
	mov	%ax, %ss:(%si)
	mov	-6(%bp), %ax
	mov	%ax, %ss:2(%si)
	mov	-4(%bp), %ax
	mov	%ax, %ss:4(%si)
	mov	-2(%bp), %ax
	mov	%ax, %ss:6(%si)
	mov	%si, %ax	/* return the result pointer */
	mov	%bp, %sp
	pop	%bp
	pop	%di
	pop	%si
	ret	$16
