/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* Probe IPL for spec-18-17 / spec-18-18: INT 18h buzzer pair.
 *
 * The buzzer gate is system-PPI port C bit 3 (active low), readable
 * at port 35h; the BIOS functions drive it through the 8255 BSR
 * control port 37h.  The probe forces a known gate state through
 * port 37h itself before each call, so the assertions do not depend
 * on the POST state.
 *   force bit3=1 (off), record port C at result+0x10
 *   call AH=17h -> record AX at result+0x13/0x14 (spec: preserved),
 *                  port C at result+0x11 (spec: bit 3 = 0, sounding)
 *   force bit3=0 (on)
 *   call AH=18h -> port C at result+0x12 (spec: bit 3 = 1, stopped)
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

    movb $0x07, %al
    outb %al, $0x37
    inb $0x35, %al
    movb %al, %es:0x10

    movb $0x17, %ah
    movb $0x00, %al
    int $0x18
    movb %al, %es:0x13
    movb %ah, %es:0x14
    inb $0x35, %al
    movb %al, %es:0x11

    movb $0x06, %al
    outb %al, $0x37

    movb $0x18, %ah
    int $0x18
    inb $0x35, %al
    movb %al, %es:0x12

    movw $0xd00d, %es:0x00
    cli
1:  hlt
    jmp 1b
