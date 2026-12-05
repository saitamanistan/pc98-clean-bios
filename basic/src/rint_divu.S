/* Copyright (C) 2026 @saitamanistan
 *
 * rint_divu.S -- unsigned 32-bit division core and wrappers.
 *
 * Part of the in-house runtime that replaces the libgcc integer
 * helpers (see tests/libgcc-inventory.md).  Compiler plumbing:
 * bit-exact against the requested C operation
 * (spec/basic/numeric-runtime.md).
 *
 * ABI (gcc-ia16 regparmcall multilib, verified against the libgcc
 * build it replaces):
 *   __ia16_ldivmodu   in:  dividend DX:AX, divisor CX:BX
 *                     out: quotient DX:AX, remainder CX:BX
 *   __udivsi3/__umodsi3
 *                     in:  dividend DX:AX, divisor on the stack
 *                          (the wrapper thunk moves it to CX:BX)
 *                     out: quotient / remainder in DX:AX
 * Division by zero is outside the helpers' contract (the language
 * layer owns it); the unsigned core returns quotient = all ones,
 * remainder = dividend, and never traps or loops.
 *
 * Only the unsigned half lives here: the gfx extension bank needs
 * __udivsi3 but not the signed family, and archive members are
 * pulled per object file.  The signed family is rint_divs.S.
 */
	.code16
	.section .text.rint_ldivmodu, "ax"
	.globl __ia16_ldivmodu
__ia16_ldivmodu:
	test	%bx, %bx
	jnz	.Lu_nonzero
	test	%cx, %cx
	jnz	.Lu_nonzero
	/* divisor == 0: quotient all-ones, remainder = dividend */
	mov	%dx, %cx	/* remainder high = dividend high */
	mov	%ax, %bx	/* remainder low  = dividend low  */
	mov	$-1, %dx
	mov	$-1, %ax
	ret
.Lu_nonzero:
	push	%si
	push	%di
	push	%bp
	mov	%sp, %bp
	push	%bx		/* saved divisor low  at -2(%bp) */
	push	%cx		/* saved divisor high at -4(%bp) */
	xor	%di, %di	/* remainder SI:DI = 0 */
	mov	%di, %si
	mov	$32, %cx	/* bit count */
.Lu_loop:
	shl	%ax
	rcl	%dx
	rcl	%di
	rcl	%si
	cmp	-4(%bp), %si	/* remainder high vs divisor high */
	jne	.Lu_decide
	cmp	-2(%bp), %di	/* remainder low vs divisor low */
.Lu_decide:
	jb	.Lu_next
	sub	-2(%bp), %di
	sbb	-4(%bp), %si
	inc	%ax		/* quotient bit (bit 0 is 0 after the shift) */
.Lu_next:
	loop	.Lu_loop
	pop	%cx		/* discard saved divisor */
	pop	%bx
	pop	%bp
	mov	%si, %cx	/* remainder -> CX:BX */
	mov	%di, %bx
	pop	%di
	pop	%si
	ret


	.section .text.rint_udivsi3, "ax"
	.globl __udivsi3
__udivsi3:
	pop	%cx
	mov	%sp, %bx
	xchg	%cx, %ss:2(%bx)
	pop	%bx
	jmp	__ia16_ldivmodu

	.section .text.rint_umodsi3, "ax"
	.globl __umodsi3
__umodsi3:
	pop	%cx
	mov	%sp, %bx
	xchg	%cx, %ss:2(%bx)
	pop	%bx
	call	__ia16_ldivmodu
	mov	%cx, %dx
	mov	%bx, %ax
	ret
