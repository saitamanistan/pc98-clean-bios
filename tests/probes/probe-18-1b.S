/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* Probe IPL for spec-18-1b: INT 18h AH=1Bh (KCG access mode set).
 *
 * Precondition: CRT_MODE (0053Ch) bit 3 set by the probe itself.
 *   call AL=0 -> record CRT_MODE at result+0x10 (spec: bit 3 clear)
 *   call AL=1 -> record CRT_MODE at result+0x11 (spec: bit 3 set),
 *                and AX after the call at result+0x13/0x14 (spec:
 *                registers preserved, so AL=1, AH=1Bh)
 *   call AL=2 -> record CRT_MODE at result+0x12 (spec: unchanged)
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
    movw $0x7000, %ax
    movw %ax, %es

    orb $0x08, 0x053c

    movb $0x1b, %ah
    movb $0x00, %al
    int $0x18
    movb 0x053c, %al
    movb %al, %es:0x10

    movb $0x1b, %ah
    movb $0x01, %al
    int $0x18
    movb %al, %es:0x13
    movb %ah, %es:0x14
    movb 0x053c, %al
    movb %al, %es:0x11

    movb $0x1b, %ah
    movb $0x02, %al
    int $0x18
    movb 0x053c, %al
    movb %al, %es:0x12

    movw $0xd00d, %es:0x00
    cli
1:  hlt
    jmp 1b
