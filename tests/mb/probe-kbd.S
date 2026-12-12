/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* probe-kbd.S - keyboard read probe for tests/minimal-boot.md MB-5.
 *
 * Loaded by the BIOS as a floppy IPL.  Performs two INT 18h AH=00h
 * reads with progress markers in a result block at physical
 * 0x70000:
 *   +0x00 word  magic 0xD00D (written last)
 *   +0x02 byte  stage: 1 = first read pending, 2 = first read
 *               returned, 3 = second read returned
 *   +0x03 byte  AL returned by the first read
 *   +0x04 byte  AL returned by the second read
 * Uses the stack exactly as handed off by the BIOS.
 */
    .code16
    .text
    .globl _start
_start:
    mov $0x7000, %ax
    mov %ax, %es
    movb $1, %es:2
    mov $0x00, %ah
    int $0x18
    mov %al, %es:3
    movb $2, %es:2
    mov $0x00, %ah
    int $0x18
    mov %al, %es:4
    movb $3, %es:2
    movw $0xd00d, %es:0
1:  cli
    hlt
    jmp 1b
