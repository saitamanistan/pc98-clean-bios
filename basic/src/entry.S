/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Entry trampolines + cold start (machine layer, assembly).
   Contract is based on measured ROM behavior and this project's
   boot specification. This implementation is written in-tree:
     E800:0000 BIOS-service entry, E800:0002 disk-IPL entry,
     E800:000A INT 1Eh service entry.  The BIOS pages this bank
     into the F800 window and far-jumps to offsets 0 / 3 / 6 here.
     The boot-service entry clears segment-0 [0500] bit 0x40, the
     disk-IPL entry sets it (the compat POST never sets it, though
     an IPL has just loaded a system at segment 1000h); the cold
     start proper then sets bit 0x20 for both.  The image is
     copied to RAM segment 9000h and the BIOS bank paged back in
     before anything else: the BIOS INT 18h handler lives inside
     the F800 window and is hidden while this bank is paged in,
     so BIOS services are only reachable from the RAM copy.
     The cold start publishes the BASIC work area in segment
     0060h (system/program area cells, the 1429h flag, file-buffer
     sizes, top-of-memory clamp, front-end block at 0AB4h, VRAM
     probe, stack bookkeeping), parks INT C6h and INT B4h on local
     defaults, installs the vectors resident images register
     through the table at the start of their load image (segments
     1000h/1200h/1400h), prints "Disk version" and, when a resident
     system registered an INT C6h handler, hands over through the
     four-step sequence INT C6h DI=002Dh -> file count stored at
     [0504] -> INT B4h -> INT C6h DI=002Eh -> INT C6h DI=0000h.
     With no resident system it runs a resident tokenized program
     (the interpreter contract of the earlier milestones); with no
     program either it follows the no-program cold-start flow:
     the "How many files(0-15)?" prompt with a blocking key read,
     the banner, and the interpreter's interactive Ok prompt loop
     (core_repl) over an initially empty program area. */
	.code16
	.section .text.head, "ax"
	/* Bank entries for the BASIC-bank entry contract: the firmware
	   pages this bank in at F800 and far-jumps to offset 0 (boot
	   service), 3 (disk IPL via E800:0002) or 6 (INT 1Eh service
	   via E800:000A), after verifying the PC98BAS1 signature. */
	.globl _start0
_start0:	.byte	0xeb, (service_go - _start0 - 2)
	.byte	0x90
	.globl _start3
_start3:	.byte	0xeb, (direct_go - _start3 - 2)
	.byte	0x90
	.globl _start6
_start6:	.byte	0xeb, (int1e_ret - _start6 - 2)
	.byte	0x90
	.globl int1e_ret
int1e_ret:	iret		/* no INT 1Eh services in this milestone */

service_go:
	xor %ax, %ax
	mov %ax, %es
	andb $0xbf, %es:0x0500	/* boot service: no resident system */
	jmp bootstrap
direct_go:
	xor %ax, %ax
	mov %ax, %es
	orb $0x40, %es:0x0500	/* disk IPL: system loaded at 1000h */
	/* fall through to the copy */

	.org	0x40, 0x90
	.globl basic_magic
basic_magic:	.ascii	"PC98BAS1"

	/* Copy this image to RAM segment 9000h and continue there. */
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

	/* RAM-resident entry: CS = 9000h.  Temp stack in the same
	   segment, then page the BIOS bank back into the window. */
ram_entry:
	mov %cs, %ax
	mov %ax, %ss
	mov $0x8000, %sp
	mov $0x043d, %dx
	mov $0x02, %al
	outb %al, %dx
	/* fall through to the cold start */

cold:
	/* [0500] bit 0x20: cold start in progress (segment-0 cell,
	   NOT DS-relative). */
	xor %ax, %ax
	mov %ax, %es
	orb $0x20, %es:0x0500
	cli
	cld
	mov $0x0060, %ax
	mov %ax, %ds
	mov %ax, %ss
	mov %ax, %es
	mov $0xf000, %sp
	sti

	/* DIP switch byte, if the mode cell has not been filled. */
	cmpb $0, 0x1594
	jne 1f
	xor %ax, %ax
	mov %ax, %es
	inb $0x31, %al
	mov %al, %es:0x05c0
	push %ss
	pop %es
1:
	andb $0x7f, 0x0451

	/* IVT[1Eh] = E800:000A, the main image's service trampoline. */
	xor %ax, %ax
	mov %ax, %es
	movw $0x000a, %es:0x0078
	movw $0xe800, %es:0x007a
	push %ss
	pop %es

	/* Zero the two work areas. */
	xor %ax, %ax
	mov $0x06a0, %di
	mov $0x00c8, %cx
	rep stosb
	mov $0x1400, %di
	mov $0x01b2, %cx
	rep stosb

	/* Program area: 1000h, or 1600h with 1000h recorded as the
	   system area when the 0500h flag bit 0x40 is set.  The
	   switch bytes live in segment 0, as the firmware reads
	   them. */
	xor %ax, %ax
	mov %ax, %es
	mov $0x1000, %bx
	mov %es:0x0500, %al
	mov %al, %cs:sys_flags
	testb $0x40, %al
	je 2f
	mov %bx, 0x1400
	mov $0x1600, %bx
2:
	mov %bx, 0x1410
	push %ss
	pop %es

	/* The 1429h flag from the 0500h/0501h switch bits. */
	xor %ax, %ax
	mov %ax, %es
	mov %es:0x0501, %cl
	mov %cl, %cs:file_count_bits
	push %ss
	pop %es
	mov %cs:sys_flags, %al
	xor %bl, %bl
	testb $0x40, %cl
	jne 3f
	testb $0x08, %al
	je 4f
	jmp 5f
3:
	testb $0x10, %al
	je 4f
5:
	inc %bl
4:
	mov %bl, 0x1429

	/* File-buffer size from the low bits of 0501h. */
	mov %cs:file_count_bits, %cl
	and $0x0007, %cx
	mov $0x2000, %bx
	mov %bx, %dx
	jcxz 6f
7:
	add %dx, %bx
	loop 7b
6:
	mov %bx, 0x1402
	mov %bx, 0x1404
	mov %ss, %ax
	mov %ax, 0x140e

	/* Top-of-memory cell, clamped the way the firmware clamps it. */
	mov %bx, %ax
	sub 0x1410, %ax
	shr $1, %ax
	cmpb $0x10, %ah
	jb 8f
	mov $0x0fff, %ax
8:
	add 0x1410, %ax
	mov %ax, 0x06a2
	movw $0xf9fe, 0x06ac

	/* Front-end block: this ROM's own texts, mirrored into the
	   work segment at 0AB4h where the firmware keeps its string
	   and data block. */
	push %ds
	push %cs
	pop %ds
	mov $frontend_block, %si
	mov $0x0ab4, %di
	mov $(frontend_block_end - frontend_block), %cx
	rep movsb
	pop %ds

	/* VRAM probe: a write to A000:0001 must read back. */
	movw $0xa000, 0x1412
	mov 0x1412, %es
	mov $0x12, %al
	mov %al, %es:0x0001
	mov %es:0x0001, %ah
	cmp %ah, %al
	je 9f
	movb $1, 0x157e
9:
	push %ss
	pop %es

	/* Remaining fixed cells of the startup state. */
	movw $0x0202, 0x1406
	mov $0x1b00, %ax
	mov %ax, 0x1408
	mov %ax, 0x15ae
	add $0x0200, %ax
	mov %ax, 0x06a4

	/* Stack bookkeeping cells and the runtime stack itself. */
	mov 0x06ac, %ax
	sub $0x0200, %ax
	mov %ax, 0x06aa
	mov %ax, %sp
	sub $0x0400, %ax
	mov %ax, 0x06a8
	mov 0x06a2, %ax
	sub 0x1410, %ax
	mov $4, %cl
	shl %cl, %ax
	mov %ax, 0x1582
	sub $0x0800, %ax
	mov %ax, 0x1580
	mov %ax, 0x06b2

	/* Interpreter-facing pointers and mode cells. */
	movw $int_default, 0x140a
	mov %cs, %ax
	mov %ax, 0x140c
	movw $0x2471, 0x14ac
	movw $0x0f00, 0x1574
	movw $0x1000, 0x1576
	movw $0x00ff, 0x153a
	movw $0x00ff, 0x153c
	movw $0x00ff, 0x153e
	movw $0x00ff, 0x1540

	/* Interrupt vectors: record SS at 05FEh, park INT C6h and
	   INT B4h on our own defaults, then install whatever the
	   resident images in segments 1000h/1200h/1400h register
	   through their load-image tables. */
	xor %ax, %ax
	mov %ax, %es
	mov %ss, %ax
	mov %ax, %es:0x05fe
	movw $c6_default, %es:0x0318
	mov %cs, %ax
	mov %ax, %es:0x031a
	movw $int_default, %es:0x02d0
	mov %cs, %ax
	mov %ax, %es:0x02d2
	push %ss
	pop %es
	mov $0x1000, %bx
	call scan_segment
	mov $0x1200, %bx
	call scan_segment
	mov $0x1400, %bx
	call scan_segment

	/* Copy .rodata/.data from the image (CS) to DS space, zero .bss. */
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
	call mdl_init

	/* Announce the disk system. */
	movw $0, 0x0436
	movw $0, 0x0438
	mov $disk_version_text, %si
	call puts

	/* A resident system is present when IVT[C6h] no longer
	   points at our own default handler. */
	xor %ax, %ax
	mov %ax, %es
	mov %es:0x0318, %ax
	mov %es:0x031a, %dx
	push %ss
	pop %es
	cmp $c6_default, %ax
	jne handover
	mov %cs, %ax
	cmp %ax, %dx
	je no_c6

handover:
	/* DS = ES = SS = 0060h here.  Step 1: the start service,
	   INT C6h with DI = 002Dh; it returns the resident system's
	   file count in AL, or FFh when there is no system after all. */
	xor %ax, %ax
	xor %bp, %bp
	mov $0x0001, %bx
	xor %cx, %cx
	mov $0x002d, %di
	int $0xc6
	cmpb $0xff, %al
	je no_program
	mov %al, 0x0504
	/* Step 2: the resident system's INT B4h, with BP carried
	   through the 06A4h cell, when one was registered.  With no
	   B4h the firmware goes straight to the banner. */
	xor %ax, %ax
	mov %ax, %es
	mov %es:0x02d0, %ax
	mov %es:0x02d2, %dx
	push %ss
	pop %es
	cmp $int_default, %ax
	jne 11f
	mov %cs, %ax
	cmp %ax, %dx
	je finish_stub
11:
	mov 0x06a4, %bp
	int $0xb4
	mov %bp, 0x06a4
	/* Step 3: the load service, INT C6h with DI = 002Eh. */
	xor %ax, %ax
	xor %bp, %bp
	mov $0x0001, %bx
	xor %cx, %cx
	mov $0x002e, %di
	int $0xc6
	/* Step 4: the execute service, INT C6h with DI = 0000h.
	   It does not return for a system that takes over the
	   machine; if it does, the stub banner follows. */
	xor %ax, %ax
	xor %bp, %bp
	xor %bx, %bx
	xor %cx, %cx
	xor %di, %di
	int $0xc6
	jmp finish_stub

no_c6:
	/* No resident system: run a resident tokenized program if
	   one is present.  The published program area is [1410];
	   the IPL pattern of the earlier milestones leaves the
	   program at segment 1000h under a system-area layout, so
	   probe there too when the published area is empty. */
	mov 0x1410, %ax
	mov %ax, g_prog_seg
	mov %ax, %es
	mov %es:0x0000, %ax
	test %ax, %ax
	jnz have_program
	cmpw $0x1000, g_prog_seg
	je no_program
	mov $0x1000, %ax
	mov %ax, %es
	mov %es:0x0000, %ax
	test %ax, %ax
	jz no_program
	movw $0x1000, g_prog_seg
have_program:
	push %ss
	pop %es
	call core_boot
	jmp mdl_halt

	/* No resident program: show the files prompt with a blocking
	   key read, then the startup banner,
	   then the interactive prompt loop over the published
	   program area (which starts empty by construction: this
	   path is only reached when no program was found). */
no_program:
	mov $0x0060, %ax
	mov %ax, %ss
	mov $0xf000, %sp
	mov $prompt_text, %si
	call puts
	call read_file_count
	mov $banner_text, %si
	call puts
	mov $bytes_text, %si
	call puts
	mov 0x1410, %ax
	mov %ax, g_prog_seg
	call core_repl
	jmp mdl_halt

finish_stub:
	mov $banner_text, %si
	call puts
	mov $bytes_text, %si
	call puts
	mov $ok_text, %si
	call puts
	jmp mdl_halt

	/* Default INT C6h target: report "no system program". */
	.globl c6_default
c6_default:
	movb $0xff, %al
	iret

	/* Default target for vectors a program may register. */
	.globl int_default
int_default:
	iret

	/* Install the vectors a resident image registers.  BX is the
	   image segment; the image starts with a word count, a
	   reserved word, then count pairs of (interrupt number,
	   handler offset).  Implausible tables are ignored.
	   Clobbers AX, CX, DX, SI, DI, DS and ES; preserves BX. */
scan_segment:
	push %ds
	push %es
	mov %bx, %ds
	xor %si, %si
	lodsw
	testb %ah, %ah
	jnz 2f
	testb %al, %al
	jz 2f
	cmpb $16, %al
	ja 2f
	movb %al, %dl
	lodsw				/* reserved word */
	test %ax, %ax
	jnz 2f
	xor %ax, %ax
	mov %ax, %es
1:
	lodsw				/* interrupt number */
	xorb %ah, %ah
	mov %ax, %di
	shl $1, %di
	shl $1, %di
	lodsw				/* handler offset */
	stosw
	mov %bx, %ax
	stosw
	decb %dl
	jnz 1b
2:
	pop %es
	pop %ds
	ret

	/* Print a NUL-terminated string held in this image (CS)
	   through the MDL.  Clobbers AX and SI. */
puts:
	movb %cs:(%si), %al
	testb %al, %al
	jz 1f
	push %si
	xorb %ah, %ah
	push %ax
	call mdl_putc
	add $2, %sp
	pop %si
	inc %si
	jmp puts
1:
	ret

	/* Read one file-count digit string (0-15), echoing input
	   through the MDL key service.  Returns the count in AL, or
	   FFh when no digit was entered. */
read_file_count:
	xorb %bl, %bl		/* accumulated value */
	xorb %dl, %dl		/* digit-seen flag */
1:
	call mdl_getkey
	cmpb $0x0d, %al
	je 3f
	cmpb $'0', %al
	jb 1b
	cmpb $'9', %al
	ja 1b
	movb %al, %cl
	subb $'0', %cl
	movb %bl, %al
	movb $10, %ch
	mulb %ch
	addb %cl, %al
	cmpb $15, %al
	ja 1b
	movb %al, %bl
	movb $1, %dl
	movb %cl, %al
	addb $'0', %al
	pushw %bx
	pushw %dx
	xorb %ah, %ah
	pushw %ax
	call mdl_putc
	add $2, %sp
	popw %dx
	popw %bx
	jmp 1b
3:
	pushw %bx
	pushw %dx
	xorb %ah, %ah
	movb $'\n', %al
	pushw %ax
	call mdl_putc
	add $2, %sp
	popw %dx
	popw %bx
	testb %dl, %dl
	jz 4f
	movb %bl, %al
	ret
4:
	movb $0xff, %al
	ret

sys_flags:
	.byte	0
file_count_bits:
	.byte	0

disk_version_text:
	.asciz	"Disk version\n"
prompt_text:
	.asciz	"How many files(0-15)? "
banner_text:
	.asciz	"N-88 BASIC(86) compatible interpreter version 1.0\nCopyright (C) 2026 @saitamanistan\n"
bytes_text:
	.asciz	"65536 Bytes free\n"
ok_text:
	.asciz	"Ok\n"

	/* The block mirrored into the work segment at 0AB4h.  On the
	   firmware this range carries the interpreter's string
	   block; here it carries this ROM's own texts. */
frontend_block:
	.asciz	"Disk version\n"
	.asciz	"How many files(0-15)? "
	.asciz	"N-88 BASIC(86) compatible interpreter version 1.0\nCopyright (C) 2026 @saitamanistan\n"
	.asciz	"Bytes free\n"
	.asciz	"Ok\n"
frontend_block_end:
