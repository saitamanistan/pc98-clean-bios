/* Entry trampolines + cold start (machine layer, assembly).
   Contract (measured, basic-handover-protocol.md):
     E800:0000 BIOS-service entry, E800:0002 disk-IPL entry; both
     converge.  [0500]/[0501] are segment-0 cells.  DS=SS=ES=0060,
     SP=F000.  IVT[1E] points at the bank's INT 1Eh stub.
     Zero 0060:06A0+C8, 0060:1400+1B2.
     Program segment = [0500]&40 ? 1600 : 1000, stored at 0060:1410. */
	.code16
	.section .text.head, "ax"
	/* Bank entries per the fork's trampoline contract (roms/pc98bios
	   basic.S header): the BIOS pages this bank in at F800 and far-
	   jumps to offset 0 (boot service), 3 (disk IPL via E800:0002)
	   or 6 (INT 1Eh service via E800:000A), after verifying the
	   PC98BAS1 signature at 0040. */
	.globl _start0
_start0:	.byte	0xeb, (cold_tramp - _start0 - 2)
	.byte	0x90
	.globl _start3
_start3:	.byte	0xeb, (cold_tramp - _start3 - 2)
	.byte	0x90
	.globl _start6
_start6:	.byte	0xeb, (int1e_ret - _start6 - 2)
	.byte	0x90
	.globl int1e_ret
int1e_ret:	iret		/* v1 provides no INT 1Eh services */
	.org	0x40, 0x90
	.globl basic_magic
basic_magic:	.ascii	"PC98BAS1"
cold_tramp:	jmp	cold
cold:
	cli
	cld
	xor %ax, %ax
	mov %ax, %es
	orb $0x20, %es:0x0500	/* segment-0 cell, NOT DS-relative */
	mov $0x0060, %ax
	mov %ax, %ds
	mov %ax, %ss
	mov %ax, %es
	mov $0xF000, %sp
	/* IVT[1E] = E800:000A, the architectural INT 1Eh entry
	   (the BIOS trampoline there pages this bank in at offset 6) */
	xor %ax, %ax
	mov %ax, %es
	mov $0x000A, %ax
	mov %ax, %es:0x78	/* IVT 1Eh offset */
	mov $0xE800, %ax
	mov %ax, %es:0x7A	/* IVT 1Eh segment */
	mov $0x0060, %ax
	mov %ax, %es
	sti
	/* zero work areas (DS=0060) */
	mov $0x06A0, %di
	mov $0x00C8, %cx
	xor %ax, %ax
	rep stosb
	mov $0x1400, %di
	mov $0x01B2, %cx
	rep stosb
	/* program segment from [0500] bit 40 (segment 0) */
	xor %ax, %ax
	mov %ax, %es
	mov $0x1000, %bx
	testb $0x40, %es:0x0500
	jz 1f
	mov $0x1600, %bx
1:	mov $0x0060, %ax
	mov %ax, %es
	mov %bx, 0x1410
	/* copy .rodata/.data from ROM (CS) to DS space, zero .bss */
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
	mov %bx, g_prog_seg
	call mdl_init
	call core_boot
	jmp mdl_halt
