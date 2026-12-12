/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* Probe IPL for spec-19-00..06: the INT 19h RS-232C function set.
 *
 * The channel-open far pointer at 00556h is zeroed first, so the
 * channel is in the defined closed state.  Calls are then made in
 * the order AH = 07h, 02h, 03h, 04h, 05h, 06h, 00h, 01h (the gated
 * functions are exercised before the initialising ones, which could
 * change the gate state).  For call i (0-based, in that order):
 *   result+0x10+i: AH returned
 *   result+0x20+i: CF returned (0 or 1; recorded for information --
 *                  the phase-3 spec does not fix a CF convention
 *                  for this vector)
 * Spec assertions (see test-19-set.c): AH=07h returns AH=00h;
 * AH=02h..06h with the channel closed return AH=01h.  The AH values
 * returned by 00h/01h are recorded but not asserted (UNVERIFIED).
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

    xorw %ax, %ax
    movw %ax, 0x0556
    movw %ax, 0x0558

    movb $0x07, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x10
    movb %bh, %es:0x20

    movb $0x02, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x11
    movb %bh, %es:0x21

    movb $0x03, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x12
    movb %bh, %es:0x22

    movb $0x04, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x13
    movb %bh, %es:0x23

    movb $0x05, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x14
    movb %bh, %es:0x24

    movb $0x06, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x15
    movb %bh, %es:0x25

    movb $0x00, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x16
    movb %bh, %es:0x26

    movb $0x01, %ah
    movb $0x00, %al
    int $0x19
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %bl, %es:0x17
    movb %bh, %es:0x27

    movw $0xd00d, %es:0x00
    cli
1:  hlt
    jmp 1b
