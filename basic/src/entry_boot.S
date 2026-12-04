/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Bank entry, real-mode segment setup, and IRET-only interrupt gates. */
	.code16
	.section .text.head, "ax"
	.globl _start0
_start0:
	.byte 0xeb, (service_go - _start0 - 2), 0x90
	.globl _start3
_start3:
	.byte 0xeb, (direct_go - _start3 - 2), 0x90
	.globl _start6
_start6:
	.byte 0xeb, (int1e_ret - _start6 - 2), 0x90
	.globl int1e_ret
int1e_ret:
	iret

service_go:
	xor %ax, %ax
	mov %ax, %es
	andb $0xbf, %es:0x0500
	jmp bootstrap
direct_go:
	xor %ax, %ax
	mov %ax, %es
	orb $0x40, %es:0x0500

	.org 0x40, 0x90
	.globl basic_magic
basic_magic:
	.ascii "PC98BAS1"

bootstrap:
	cli
	cld
	push %ds
	push %cs
	pop %ds
	xor %si, %si
	mov $0x9000, %ax
	mov %ax, %es
	xor %di, %di
	mov $__rom_end, %cx
	shr $1, %cx
	inc %cx
	rep movsw
	pop %ds
	ljmp $0x9000, $ram_entry

ram_entry:
	mov %cs, %ax
	mov %ax, %ss
	mov $0x8000, %sp
	mov $0x043d, %dx
	mov $0x02, %al
	outb %al, %dx
	mov $0x0060, %ax
	mov %ax, %ds
	mov %ax, %ss
	mov %ax, %es
	mov $0xf000, %sp
	sti
	cld

	/* C starts only after its initialized data and BSS have been set up. */
	push %ds
	push %cs
	pop %ds
	mov $__rodata_lma, %si
	mov $__rodata_vma, %di
	mov $__rodata_end, %cx
	sub $__rodata_vma, %cx
	push %es
	push %ds
	mov $0x0060, %ax
	mov %ax, %es
	rep movsb
	pop %ds
	pop %es
	mov $__bss_start, %di
	mov $__bss_end, %cx
	sub %di, %cx
	xor %ax, %ax
	rep stosb
	pop %ds
	call basic_cold_main
	call mdl_halt
1:
	jmp 1b

	.globl cold_restack
cold_restack:
	mov 0x06aa, %sp
	jmp basic_cold_continue

	.globl c6_default
c6_default:
	movb $0xff, %al
	iret

	.globl int_default
int_default:
	iret
