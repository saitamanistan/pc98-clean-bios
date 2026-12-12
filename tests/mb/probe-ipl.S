/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* probe-ipl.S - IPL hand-off probe for tests/minimal-boot.md MB-3.
 *
 * Loaded by the BIOS as a floppy IPL (raw 2HD image, sector 1).
 * Records the complete entry register state and the two work-area
 * bytes the boot contract names into a result block at physical
 * 0x70000, then halts.  The result block layout:
 *   +0x00 word  magic 0xD00D (written last)
 *   +0x02 word  AX    +0x04 word  BX    +0x06 word  CX    +0x08 word  DX
 *   +0x0A word  SI    +0x0C word  DI    +0x0E word  BP    +0x10 word  SP
 *   +0x12 word  SS    +0x14 word  DS    +0x16 word  ES    +0x18 word  CS
 *   +0x1A word  FLAGS (as pushed at entry)
 *   +0x1C byte  [0000:0584] (DISK_BOOT)
 *   +0x1D byte  [0000:0500] (BIOS_FLAG0)
 *   +0x1E byte  1 if the byte at load-segment offset 0x3FE is the
 *               0xA5 sentinel mkprobe planted at image offset 1022
 *               (i.e. a full 1024-byte load reached RAM)
 *   +0x1F byte  1 if the byte at load-segment offset 0x1FE is the
 *               0x5A sentinel planted at image offset 510
 * The probe makes no BIOS calls and assumes nothing about its load
 * segment; the first instructions touch no stack and no DS-relative
 * memory, so SP/FLAGS are the values at entry.
 */
    .code16
    .text
    .globl _start
_start:
    mov %sp, %cs:save_sp_tmp
    pushf
    pop %cs:save_flags_tmp
    mov %ax, %cs:save_ax
    mov %bx, %cs:save_bx
    mov %cx, %cs:save_cx
    mov %dx, %cs:save_dx
    mov %si, %cs:save_si
    mov %di, %cs:save_di
    mov %bp, %cs:save_bp
    mov %ss, %cs:save_ss
    mov %ds, %cs:save_ds
    mov %es, %cs:save_es
    mov %cs, %cs:save_cs
    mov %cs:save_sp_tmp, %ax
    mov %ax, %cs:save_sp
    mov %cs:save_flags_tmp, %ax
    mov %ax, %cs:save_flags
    /* own stack, DS=0 for work-area reads */
    xor %ax, %ax
    mov %ax, %ss
    mov $0x8000, %sp
    mov %ax, %ds
    /* result segment */
    mov $0x7000, %ax
    mov %ax, %es
    /* copy the 13 saved words (AX..FLAGS, in result order) */
    mov %cs, %ax
    mov %ax, %ds
    mov $save_ax, %si
    mov $2, %di
    mov $13, %cx
    rep movsw
    xor %ax, %ax
    mov %ax, %ds
    mov 0x0584, %al
    mov %al, %es:0x1c
    mov 0x0500, %al
    mov %al, %es:0x1d
    mov %cs:0x1fe, %al
    cmp $0x5a, %al
    je 1f
    mov $0, %al
    jmp 2f
1:  mov $1, %al
2:  mov %al, %es:0x1f
    mov %cs:0x3fe, %al
    cmp $0xa5, %al
    je 3f
    mov $0, %al
    jmp 4f
3:  mov $1, %al
4:  mov %al, %es:0x1e
    /* magic last */
    movw $0xd00d, %es:0
5:  cli
    hlt
    jmp 5b

    .org 0x100
save_ax:      .word 0
save_bx:      .word 0
save_cx:      .word 0
save_dx:      .word 0
save_si:      .word 0
save_di:      .word 0
save_bp:      .word 0
save_sp:      .word 0
save_ss:      .word 0
save_ds:      .word 0
save_es:      .word 0
save_cs:      .word 0
save_flags:   .word 0
save_sp_tmp:  .word 0
save_flags_tmp: .word 0
