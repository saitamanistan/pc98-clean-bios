/* MDL, harness stub: output captured to a RAM buffer.
   OUT_LEN word at linear 30000, OUT_BUF at linear 30010.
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
	mov $0x2000, %di
	mov $__rodata_end, %cx
	sub $0x2000, %cx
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
	mov $0x2000, %di
	mov $__rodata_end, %cx
	sub $0x2000, %cx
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
