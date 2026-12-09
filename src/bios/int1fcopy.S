
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# void int1f_xcopy(uint32_t src, uint32_t dst, uint32_t n)
# Copy n bytes (1..65536) between two linear addresses for
# the INT 1Fh AH=90h block move (src/bios/int1f.c).  The copy
# enters protected mode just long enough to load FS with a
# flat data descriptor ("unreal mode"); the byte loop then
# addresses memory through FS with 32-bit offsets, which is
# what lets a chunk cross the 1 MiB line while the caller
# holds the A20 gate released.  The caller's GDTR and FS are
# restored before returning.  Interrupts are off inside and
# restored from the saved FLAGS at exit.
#
# The GDT and its lgdt pseudo-descriptor are constants in
# this section (below): the descriptor is read-only in use,
# so it no longer needs 22 bytes of the caller's stack every
# call.  The saved GDTR (6 bytes) lives in the INT 1Fh save
# block at segment 0 (INT1F_SAVEGDTR, 0660h; see int1f.c) --
# the service is non-reentrant and runs with interrupts off,
# so a single fixed save slot is sufficient.  Keeping the
# scratch off the stack is what lets the whole INT 1Fh chain
# run on the handler's small private stack (int1f.c).
    .code16gcc
    .section .text.int1f
    .globl int1f_xcopy
int1f_xcopy:
    push %bp
    mov %sp, %bp
    pushf
    cli
    push %fs
    pushl %ebx
    pushl %ecx
    pushl %edx
    push %ds
    xorw %ax, %ax
    movw %ax, %ds           # DS = 0: the save block's segment
    sgdt 0x0660
    lgdt %cs:int1f_gdtr
    mov %cr0, %eax
    or $1, %al
    mov %eax, %cr0
    jmp 1f
1:  mov $8, %ax
    mov %ax, %fs
    mov %cr0, %eax
    and $0xFE, %al
    mov %eax, %cr0
    jmp 2f
2:  mov 4(%bp), %ebx
    mov 8(%bp), %edx
    mov 12(%bp), %ecx
3:  test %ecx, %ecx
    jz 4f
    addr32 mov %fs:(%ebx), %al
    addr32 mov %al, %fs:(%edx)
    inc %ebx
    inc %edx
    dec %ecx
    jmp 3b
4:  lgdt 0x0660             # restore the caller's GDTR
    pop %ds
    popl %edx
    popl %ecx
    popl %ebx
    pop %fs
    popf
    pop %bp
    retw

# The flat GDT: a null descriptor and one data descriptor
# (base 0, limit 4 GiB).  int1f_gdtr is the lgdt
# pseudo-descriptor for it; its base is the descriptor's
# linear address in the F800h window, fixed at link time.
    .globl int1f_gdt
int1f_gdt:
    .word 0, 0, 0, 0
    .word 0xFFFF            # limit 0-15
    .word 0x0000            # base 0-15
    .word 0x9200            # base 16-23 = 0, access 92h
    .word 0x00CF            # limit 16-19 = F, flags C, base 24-31 = 0
    .globl int1f_gdtr
int1f_gdtr:
    .word 15
    .long int1f_gdt + 0xF8000

# int1f_trampoline -- the INT 1Fh entry body (int1f_entry in
# int1f.c jumps here; the main image has no room for it).
# Implements the stack contract documented in int1f.c:
# stage 1 stashes the caller's SS:SP and the two registers
# the switch itself needs (AX, DS) in the save block at
# segment 0 -- 0658h INT1F_SAVESP, 065Ah INT1F_SAVESS,
# 065Ch INT1F_SAVEAX, 065Eh INT1F_SAVEDS -- using four bytes
# of the caller's stack beyond the CPU interrupt frame;
# stage 2 switches to the private stack (0000:0700); stage 3
# builds the saved_regs frame there in the push order the
# dispatch expects (AX first, ES last), taking AX/DS from
# the save block; stage 4, with every register restored to
# the caller's value, switches SS:SP back with a single LSS
# (the SS override addresses the save block through the
# private stack's segment, which is still 0000) and returns
# through the caller's interrupt frame.
    .globl int1f_trampoline
int1f_trampoline:
    push %ax
    pushw %ds
    xorw %ax, %ax
    movw %ax, %ds
    movw %sp, %ax
    addw $4, %ax
    movw %ax, 0x0658
    movw %ss, %ax
    movw %ax, 0x065A
    popw 0x065E
    popw 0x065C
    xorw %ax, %ax
    movw %ax, %ss
    movw $0x0700, %sp
    pushw 0x065C
    push %bx
    push %cx
    push %dx
    push %si
    push %di
    push %bp
    pushw 0x065E
    pushw %es
    mov %sp, %bp
    pushw %cs
    pushw %ss
    push %bp
    callw int1f_dispatch
    add $6, %sp
    # The dispatch returns the carry in AX; write it into
    # the caller's stacked FLAGS (saved entry SP + 4, in the
    # caller's SS -- reached through ES, loaded from the
    # save block).  The frame on this private stack is a
    # copy; the word the IRET will pop lives on the caller's
    # stack.  BX and ES are scratch: the pops below restore
    # both from the frame.
    test %ax, %ax
    movw 0x0658, %bx
    movw 0x065A, %es
    jnz 1f
    andw $0xFFFE, %es:4(%bx)
    jmp 2f
1:  orw $1, %es:4(%bx)
2:  popw %es
    popw %ds
    pop %bp
    pop %di
    pop %si
    pop %dx
    pop %cx
    pop %bx
    pop %ax
    lss %ss:0x0658, %sp
    iret
