/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Harness boot trampolines: establish the 16-bit segment ABI, copy
   initialized data, clear BSS and enter the C test target. */
	.code16
	.text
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
