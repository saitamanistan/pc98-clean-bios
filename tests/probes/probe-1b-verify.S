/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* Probe IPL for spec-1b-01/21/31/52: INT 1Bh floppy VERIFY
 * (command nibble 1) and diagnostic READ (command nibble 2).
 *
 * Runs on pc9801 (the legacy INT 1Bh frame) and addresses the very
 * drive the IPL booted from: AL=90h (floppy class, unit 0), against
 * cylinder 0, head 0, sector 1 of the 2HD boot image (CH=3 selects
 * 1024-byte sectors, BX=1024 the transfer length, buffer at
 * 0800:0000 given in ES:BP, the BIOS transfer convention).
 * Calls, in order:
 *   0: AH=01h VERIFY          3: AH=02h diagnostic READ
 *   1: AH=21h VERIFY          4: AH=52h diagnostic READ
 *   2: AH=31h VERIFY
 * For call i: result+0x10+i = AH returned, result+0x20+i = CF.
 * result+0x30/0x31: first two bytes landed in the buffer by call 3
 * (recorded for information; the byte-level semantics of the
 * diagnostic read are UNVERIFIED, see spec-1b-52).
 * Spec assertion: every call returns AH=00h with CF=0.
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

    movb $0x01, %ah
    movb $0x90, %al
    movb $3, %ch
    movb $0, %cl
    movb $0, %dh
    movb $1, %dl
    movw $1024, %bx
    movw $0, %bp
    int $0x1b
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    pushw %es
    movw $0x7000, %ax
    movw %ax, %es
    movb %bl, %es:0x10
    movb %bh, %es:0x20
    popw %es

    movb $0x21, %ah
    movb $0x90, %al
    movb $3, %ch
    movb $0, %cl
    movb $0, %dh
    movb $1, %dl
    movw $1024, %bx
    movw $0, %bp
    int $0x1b
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    pushw %es
    movw $0x7000, %ax
    movw %ax, %es
    movb %bl, %es:0x11
    movb %bh, %es:0x21
    popw %es

    movb $0x31, %ah
    movb $0x90, %al
    movb $3, %ch
    movb $0, %cl
    movb $0, %dh
    movb $1, %dl
    movw $1024, %bx
    movw $0, %bp
    int $0x1b
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    pushw %es
    movw $0x7000, %ax
    movw %ax, %es
    movb %bl, %es:0x12
    movb %bh, %es:0x22
    popw %es

    movb $0x02, %ah
    movb $0x90, %al
    movb $3, %ch
    movb $0, %cl
    movb $0, %dh
    movb $1, %dl
    movw $1024, %bx
    movw $0, %bp
    int $0x1b
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    movb %es:0, %cl
    movb %es:1, %ch
    pushw %es
    movw $0x7000, %ax
    movw %ax, %es
    movb %bl, %es:0x13
    movb %bh, %es:0x23
    movb %cl, %es:0x30
    movb %ch, %es:0x31
    popw %es

    movb $0x52, %ah
    movb $0x90, %al
    movb $3, %ch
    movb $0, %cl
    movb $0, %dh
    movb $1, %dl
    movw $1024, %bx
    movw $0, %bp
    int $0x1b
    movb %ah, %bl
    movb $0, %bh
    adcb $0, %bh
    pushw %es
    movw $0x7000, %ax
    movw %ax, %es
    movb %bl, %es:0x14
    movb %bh, %es:0x24
    popw %es

    pushw %es
    movw $0x7000, %ax
    movw %ax, %es
    movw $0xd00d, %es:0x00
    popw %es
    cli
1:  hlt
    jmp 1b
