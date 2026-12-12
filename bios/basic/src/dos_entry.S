/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* The DOS fixed entry (spec/bios/spec-dos-fixed-entry.md):
   an island at F800:611E (FD80:091E), the address every
   NEC MS-DOS IO.SYS far-jumps to on its return-to-BIOS
   exit.  The code is BIOS-owned -- a warm re-entry into
   the boot process -- but it is hosted in the BASIC cold
   image, because window 611Eh sits inside the cold span
   and the cold code is the one component the layout rules
   allow to be displaced; cold.ld splits the cold link
   around this island and ASSERTs both sides.

   The entry trusts nothing: the exit is armed during
   SYSINIT but fires from an unknown context (DS is the
   only documented state, 0; SS:SP and the registers are
   untrusted).  It therefore mirrors bios_entry's own
   prologue -- interrupts off, segments zeroed, the POST
   stack (0030:FFFE) loaded -- and far-jumps to
   bios_entry, which re-runs the boot process from its
   defined head.  It writes no memory before the jump. */
	.code16
	.section .text.dos_entry,"ax",@progbits
	.globl dos_fixed_entry
dos_fixed_entry:
	cli
	xor %ax, %ax
	mov %ax, %ds
	mov %ax, %es
	mov $0x0030, %ax	/* POST stack at 0030:FFFE */
	mov %ax, %ss
	mov $0xFFFE, %sp
	ljmp $0xF800, $0x0000	/* bios_entry */
