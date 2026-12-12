# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# extmem.S -- the 386-level helpers for the POST extended
# memory probe (post.c).  They live in assembly because the
# rest of the BIOS is compiled -march=i8086, whose assembler
# rejects the protected-mode instructions outright; this
# file is assembled with -Wa,-march=i386 (see src/Makefile)
# and the instruction-size suffixes below (pushw / pushl /
# retw) pin the 16-bit encodings that mode would otherwise
# widen.  The encodings were verified by disassembly.
#
# Calling convention matches the C code: near call, args on
# the stack, result in AX, EBX/EAX preserved by the callees.

    .code16gcc
    .text

# uint16_t ext_rd16(uint32_t addr)
# Read one word at a physical address above 1 MiB through
# FS, the unreal-mode flat segment set up by extmem_enter.
    .globl ext_rd16
ext_rd16:
    push %bp
    mov %sp, %bp
    pushl %ebx
    mov 4(%bp), %ebx
    addr32 mov %fs:(%ebx), %ax
    popl %ebx
    pop %bp
    retw

# void ext_wr16(uint32_t addr, uint16_t v)
    .globl ext_wr16
ext_wr16:
    push %bp
    mov %sp, %bp
    pushl %ebx
    pushl %eax
    mov 4(%bp), %ebx
    mov 8(%bp), %ax
    addr32 mov %ax, %fs:(%ebx)
    popl %eax
    popl %ebx
    pop %bp
    retw

# void extmem_enter(void)
# Brief protected-mode excursion: load FS with the flat
# data descriptor (selector 08h) from the GDT post.c built
# at linear 0600h, then return to real mode.  FS keeps the
# descriptor cache - base 0, 4 GiB limit - which is what
# makes the accesses above work in real mode ("unreal
# mode").  The short jumps flush the prefetch queue after
# each CR0 write.  DS and FLAGS are preserved.
    .globl extmem_enter
extmem_enter:
    pushfw
    cli
    pushw %ds
    xor %ax, %ax
    mov %ax, %ds
    lgdt 0x0600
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
2:  popw %ds
    popfw
    retw
