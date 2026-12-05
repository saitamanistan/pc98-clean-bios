/* Copyright (C) 2026 @saitamanistan
 *
 * rint_divs.S -- signed 32-bit division and modulo.
 *
 * Part of the in-house runtime that replaces the libgcc integer
 * helpers (see tests/libgcc-inventory.md).  Compiler plumbing:
 * bit-exact C semantics (truncated division, remainder takes the
 * dividend's sign), via the unsigned core in rint_divu.S.
 *
 * ABI (gcc-ia16 regparmcall multilib, verified against the libgcc
 * build it replaces):
 *   __ia16_ldivmods   in:  dividend DX:AX, divisor CX:BX
 *                     out: quotient DX:AX, remainder CX:BX
 *   __divsi3/__modsi3 in:  dividend DX:AX, divisor on the stack
 *                          (the wrapper thunk moves it to CX:BX)
 *                     out: quotient / remainder in DX:AX
 */
	.code16
	.section .text.rint_ldivmods, "ax"
	.globl __ia16_ldivmods
__ia16_ldivmods:
	test	%cx, %cx
	js	.Ls_ndiv
	test	%dx, %dx
	js	.Ls_nndd
	jmp	__ia16_ldivmodu
.Ls_nndd:			/* divisor >= 0, dividend < 0 */
	call	.Lneg_da
	call	__ia16_ldivmodu
	call	.Lneg_cb
	jmp	.Lneg_da	/* negate quotient, then return */
.Ls_ndiv:			/* divisor < 0 */
	call	.Lneg_cb	/* negate divisor */
	test	%dx, %dx
	js	.Ls_both
	call	__ia16_ldivmodu
	jmp	.Lneg_da	/* negate quotient, then return */
.Ls_both:			/* both < 0 */
	call	.Lneg_da
	call	__ia16_ldivmodu
	jmp	.Lneg_cb	/* negate remainder, then return */
.Lneg_da:			/* negate DX:AX */
	neg	%ax
	adc	$0, %dx
	neg	%dx
	ret
.Lneg_cb:			/* negate CX:BX */
	neg	%bx
	adc	$0, %cx
	neg	%cx
	ret

/* The public wrappers share one thunk: move the stack divisor
 * into CX:BX and relocate the return address so the core's RET
 * returns to the caller with the arguments consumed. */
	.section .text.rint_divsi3, "ax"
	.globl __divsi3
__divsi3:
	pop	%cx
	mov	%sp, %bx
	xchg	%cx, %ss:2(%bx)
	pop	%bx
	jmp	__ia16_ldivmods

	.section .text.rint_modsi3, "ax"
	.globl __modsi3
__modsi3:
	pop	%cx
	mov	%sp, %bx
	xchg	%cx, %ss:2(%bx)
	pop	%bx
	call	__ia16_ldivmods
	mov	%cx, %dx
	mov	%bx, %ax
	ret

