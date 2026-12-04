/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* MDL, harness stub: output captured to a RAM buffer.
   OUT_LEN word at linear 30000, OUT_BUF at linear 30010.
   Key input is scripted (spec 4.1): script bytes at linear 38010,
   read pointer word at linear 38000 (a separate segment, so the
   growing output buffer can never overwrite the script); an
   exhausted script yields CR so prompt reads always terminate.
   mdl_halt spins on a single instruction; the harness stops the
   emulation when the PC reaches it (address from the symbol map). */
	.code16
	.text
	.globl mdl_init
mdl_init:
	push %es
	mov $0x3000, %ax
	mov %ax, %es
	movw $0, %es:0
	pop %es
	ret
	.globl mdl_putc
mdl_putc:
	push %bp
	mov %sp, %bp
	push %bx
	push %es
	mov $0x3000, %ax
	mov %ax, %es
	mov %es:0, %bx		/* len */
	mov 4(%bp), %ax
	mov %al, %es:0x10(%bx)
	inc %bx
	mov %bx, %es:0
	pop %es
	pop %bx
	pop %bp
	ret
	.globl mdl_cls
mdl_cls:
	push %es
	mov $0x3000, %ax
	mov %ax, %es
	movw $0, %es:0
	pop %es
	ret
	.globl mdl_getkey
mdl_getkey:
	push %bx
	push %es
	mov $0x3800, %ax
	mov %ax, %es
	mov %es:0x00, %bx	/* script pointer */
	movb %es:0x10(%bx), %al
	testb %al, %al
	jz 1f
	inc %bx
	mov %bx, %es:0x00
	xorb %ah, %ah
	jmp 2f
1:
	mov $0x0d, %ax		/* script exhausted: carriage return */
2:
	pop %es
	pop %bx
	ret
	.globl mdl_cmt_open
mdl_cmt_open:
	push %es
	mov $0x3a00, %ax
	mov %ax, %es
	movw $0, %es:0		/* rewind the stream pointer */
	pop %es
	xor %ax, %ax
	ret
	.globl mdl_cmt_getc
mdl_cmt_getc:
	push %bx
	push %es
	mov $0x3a00, %ax
	mov %ax, %es
	mov %es:0, %bx		/* stream pointer */
	cmp %es:2, %bx		/* against the supplied length */
	jae 1f
	movb %es:0x10(%bx), %al
	inc %bx
	mov %bx, %es:0
	xorb %ah, %ah
	jmp 2f
1:	mov $-1, %ax		/* the supplied stream is spent */
2:	pop %es
	pop %bx
	ret
	.globl mdl_cmt_close
mdl_cmt_close:
	ret
	.globl mdl_com_open
mdl_com_open:
	push %es
	mov $0x3c00, %ax
	mov %ax, %es
	movw $0, %es:0
	pop %es
	xor %ax, %ax
	ret
	.globl mdl_com_putc
mdl_com_putc:
	push %bp
	mov %sp, %bp
	push %bx
	push %es
	mov $0x3c00, %ax
	mov %ax, %es
	mov %es:0, %bx
	mov 4(%bp), %ax
	mov %al, %es:0x10(%bx)
	inc %bx
	mov %bx, %es:0
	pop %es
	pop %bx
	pop %bp
	ret
	.globl mdl_com_close
mdl_com_close:
	ret
	.globl mdl_halt
mdl_halt:
1:	jmp 1b

/* Harness entry trampolines: same DS/rodata setup as the cold start,
   program segment fixed at 1000.  Addresses are taken from the
   symbol map by tools/harness.py. */
	.globl harness_list
harness_list:
	mov $0x0060, %ax
	mov %ax, %ds
	mov %ax, %ss
	mov %ax, %es
	mov $0xF000, %sp
	cld
	push %ds
	push %cs
	pop %ds
	mov $__rodata_lma, %si
	mov $__rodata_vma, %di
	mov $__rodata_end, %cx
	sub $__rodata_vma, %cx
	rep movsb
	pop %ds
	mov $__bss_start, %di
	mov $__bss_end, %cx
	sub %di, %cx
	xor %ax, %ax
	rep stosb
	movw $0x1000, g_prog_seg
	call mdl_init
	call core_list
	jmp mdl_halt
	.globl harness_run
harness_run:
	mov $0x0060, %ax
	mov %ax, %ds
	mov %ax, %ss
	mov %ax, %es
	mov $0xF000, %sp
	cld
	push %ds
	push %cs
	pop %ds
	mov $__rodata_lma, %si
	mov $__rodata_vma, %di
	mov $__rodata_end, %cx
	sub $__rodata_vma, %cx
	rep movsb
	pop %ds
	mov $__bss_start, %di
	mov $__bss_end, %cx
	sub %di, %cx
	xor %ax, %ax
	rep stosb
	movw $0x1000, g_prog_seg
	call mdl_init
	call core_run
	jmp mdl_halt
