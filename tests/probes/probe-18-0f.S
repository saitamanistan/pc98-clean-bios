/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* Probe IPL for spec-18-0f: INT 18h AH=0Fh (text display area set,
 * multiple partitions).
 *
 * A two-entry partition table is built at 0800:0040 (each entry is
 * start-word, line-count-word).  The four work-area cells the
 * function publishes are pre-filled with sentinels, then the call is
 * made with BX=0800h (table segment), CX=0040h (table offset),
 * DH=1 (partition number), DL=2 (entry count).
 *   result+0x10: word at 0053Eh after the call (spec: 0040h)
 *   result+0x12: word at 00540h after the call (spec: 0800h)
 *   result+0x14: byte at 00547h after the call (spec: 01h)
 *   result+0x15: byte at 0053Dh after the call (spec: 02h)
 * Result block at physical 0x70000; word at +0 is the done magic.
 */
    .code16
    .text
    .globl _start
_start:
    cli
    xorw %ax, %ax
    movw %ax, %ds
    movw %ax, %ss
    movw $0x7c00, %sp
    sti

    movw $0x0800, %ax
    movw %ax, %es
    movw $0x0000, %es:0x40
    movw $20, %es:0x42
    movw $0x0640, %es:0x44
    movw $5, %es:0x46

    movw $0x7000, %ax
    movw %ax, %es

    movw $0x1111, 0x053e
    movw $0x2222, 0x0540
    movb $0x33, 0x0547
    movb $0x44, 0x053d

    movw $0x0800, %bx
    movw $0x0040, %cx
    movw $0x0102, %dx
    movb $0x0f, %ah
    int $0x18

    movw 0x053e, %ax
    movw %ax, %es:0x10
    movw 0x0540, %ax
    movw %ax, %es:0x12
    movb 0x0547, %al
    movb %al, %es:0x14
    movb 0x053d, %al
    movb %al, %es:0x15

    movw $0xd00d, %es:0x00
    cli
1:  hlt
    jmp 1b
