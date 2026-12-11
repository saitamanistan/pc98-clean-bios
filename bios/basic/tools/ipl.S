/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Test IPL for the QEMU integration check (synthetic fixture).
   The BIOS loads this sector at 1FE0:0000.  It copies the tokenized
   program embedded below to segment 1000 and far-jumps to the BASIC
   bank entry E800:0002 -- the measured disk-IPL handover. */
	.code16
	.text
	.globl _start
_start:
	push %cs
	pop %ds
	mov $0x1000, %ax
	mov %ax, %es
	mov $prog, %si
	xor %di, %di
	mov $(prog_end - prog), %cx
	rep movsb
	.byte 0xEA		/* ljmp E800:0002 */
	.word 0x0002, 0xE800
prog:
	.incbin "program.bin"
prog_end:
