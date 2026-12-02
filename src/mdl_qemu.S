/* MDL, QEMU/real path: text output straight to the PC-98 text VRAM.
   Character word (AH=0) at A000:cell*2, attribute byte at
   A000:2000+cell -- the measured compat-stub layout.  Cursor kept in
   fixed work cells 0060:1F00 (row) / 0060:1F02 (col). */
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
	movb $0x07, %es:0x2000(%bx)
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
.Ldone:	pop %es
	pop %si
	pop %cx
	pop %bx
	pop %bp
	ret
	.globl mdl_halt
mdl_halt:
	cli
1:	hlt
	jmp 1b
