/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* Runtime IDE probe for tests/minimal-boot.md MB-IDE-READ.
 *
 * The BIOS boots this 2HD floppy probe, asks the project INT 1Bh IDE class
 * for its geometry, then reads LBA 0 into physical 10000h. The harness checks
 * the recorded registers, fixed-disk publication, class table, and sector
 * bytes through QMP. It does not issue any disk write command.
 * Result block at physical 70000h:
 *   +00 magic D00Dh (written last)
 *   +02 AX, +04 BX, +06 CX, +08 DX, +0A FLAGS after AH=84h
 *   +0C AX, +0E FLAGS after AH=06h
 */
    .code16
    .text
    .globl _start
_start:
    /* Use a private stack and keep DS at zero for BIOS work-area state. */
    xor %ax, %ax
    mov %ax, %ss
    mov $0x8000, %sp
    mov %ax, %ds
    mov $0x7000, %ax
    mov %ax, %es

    /* INT 1Bh AH=84h, class 00h: sector size and CHS geometry. */
    mov $0x8400, %ax
    int $0x1b
    mov %ax, %es:0x02
    mov %bx, %es:0x04
    mov %cx, %es:0x06
    mov %dx, %es:0x08
    pushf
    pop %ax
    mov %ax, %es:0x0a

    /* INT 1Bh AH=06h, class 00h: one 512-byte LBA 0 read. */
    mov $0x1000, %ax
    mov %ax, %es
    mov $0x0600, %ax
    mov $0x0200, %bx
    xor %cx, %cx
    xor %dx, %dx
    xor %bp, %bp
    int $0x1b
    pushf
    push %ax
    mov $0x7000, %ax
    mov %ax, %es
    pop %ax
    mov %ax, %es:0x0c
    pop %ax
    mov %ax, %es:0x0e

    /* Publish completion only after all observations are stored. */
    mov $0xd00d, %ax
    mov %ax, %es:0x00
1:
    cli
    hlt
    jmp 1b
