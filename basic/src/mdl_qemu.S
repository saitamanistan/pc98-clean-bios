/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* MDL, QEMU/real path: text output straight to the PC-98 text VRAM.
   Character word (AH=0) at A000:cell*2, attribute byte at
   A000:2000+cell -- the measured compat-stub layout.  Cursor kept in
   fixed work cells 0060:1F00 (row) / 0060:1F02 (col).
   Key input goes through BIOS INT 18h AH=00h; that is only safe
   because the cold start runs from the RAM copy of this image with
   the BIOS bank paged back in (the INT 18h handler lives inside
   the F800 window and is hidden while this bank is paged in). */
	.code16
	.text
	.globl mdl_init
mdl_init:
	movw $0, 0x1F00
	movw $0, 0x1F02
	ret
	.globl mdl_putc
mdl_putc:
	push %bp
	mov %sp, %bp
	push %bx
	push %cx
	push %si
	push %es
	mov 4(%bp), %ax		/* int c */
	cmp $0x0A, %al
	je .Lnl
	cmp $0x0D, %al
	je .Lcr
	cmp $0x08, %al
	je .Lbs
	push %ax		/* save the character across the cell math */
	/* cell = row*80 + col = row*64 + row*16 + col (8086 shifts) */
	mov 0x1F00, %ax
	mov %ax, %bx
	mov $6, %cl
	shl %cl, %ax
	mov $4, %cl
	shl %cl, %bx
	add %ax, %bx
	add 0x1F02, %bx		/* bx = cell */
	mov %bx, %si
	shl $1, %si
	mov $0xA000, %ax
	mov %ax, %es
	pop %ax			/* the character */
	xor %ah, %ah
	mov %ax, %es:(%si)
	movb $0xE1, %es:0x2000(%si)
	incw 0x1F02
	cmpw $80, 0x1F02
	jb .Ldone
.Lnl:	movw $0, 0x1F02
	incw 0x1F00
	cmpw $25, 0x1F00
	jb .Ldone
	movw $24, 0x1F00
	jmp .Ldone
.Lcr:	movw $0, 0x1F02
	jmp .Ldone
.Lbs:	cmpw $0, 0x1F02		/* backspace: cursor left, no write; the */
	je .Ldone		/* editor's BS-space-BS sequence erases */
	decw 0x1F02
.Ldone:	pop %es
	pop %si
	pop %cx
	pop %bx
	pop %bp
	ret
	.globl mdl_cls
mdl_cls:
	push %ax
	push %cx
	push %si
	push %es
	mov $0xa000, %ax
	mov %ax, %es
	xor %si, %si
	mov $2000, %cx
1:
	movw $0x0020, %es:(%si)
	movb $0xe1, %es:0x2000(%si)
	add $2, %si
	loop 1b
	movw $0, 0x1f00
	movw $0, 0x1f02
	pop %es
	pop %si
	pop %cx
	pop %ax
	ret
	.globl mdl_getkey
mdl_getkey:
	movb $0x00, %ah
	int $0x18		/* wait for a key; AL = ASCII code */
	xorb %ah, %ah
	ret
	.globl mdl_cmt_open
mdl_cmt_open:
	push %bp
	mov %sp, %bp
	mov 4(%bp), %ax		/* rate in AL */
	movb $0x00, %ah
	int $0x1a		/* AH returns the status */
	movb %ah, %al
	xorb %ah, %ah
	pop %bp
	ret
	.globl mdl_cmt_getc
mdl_cmt_getc:
	movb $0x01, %ah
	int $0x1a		/* AL = byte, AH = status */
	testb %ah, %ah
	jnz 1f
	xorb %ah, %ah
	ret
1:	mov $-1, %ax
	ret
	.globl mdl_cmt_close
mdl_cmt_close:
	movb $0x04, %ah
	int $0x1a
	ret
	.globl mdl_com_open
mdl_com_open:
	movb $0x00, %ah
	int $0x19
	xorb %ah, %ah
	ret
	.globl mdl_com_putc
mdl_com_putc:
	push %bp
	mov %sp, %bp
	mov 4(%bp), %ax
	movb $0x02, %ah
	int $0x19
	pop %bp
	ret
	.globl mdl_com_close
mdl_com_close:
	movb $0x01, %ah
	int $0x19
	ret
	.globl mdl_halt
mdl_halt:
	cli
1:	hlt
	jmp 1b
