# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# int08.S -- the interval-timer IRQ handler (INT 08h)
# and the continue sequence it shares with INT 1Ch
# AH=03h: the genuine delivery contract of
# spec/bios/spec-1c-02.md and spec-1c-03.md, in the
# measured handler shape -- only AX and DS are pushed,
# and the handler works with DS = 0.  It counts
# CA_TIM_CNT (058Ah) down on each tick.  A non-final
# tick sends the EOI and runs the continue sequence;
# the final tick masks IRQ0 (the wait-port write
# precedes the PIC write on this path only), sends
# the EOI, reloads nothing and invokes the callback
# through the INT 07h vector.  A tick at count 0
# wraps the cell to FFFFh and runs the continue
# sequence.
#
# The EOI is load-bearing beyond the timer itself:
# the request is latched by the master PIC, and a
# Note: the call and the return use the explicit 16-bit
# forms (callw / retw).  In .code16gcc mode the assembler
# encodes a plain call / ret with an operand-size prefix
# (a 32-bit call and return), which pairs only with
# itself: a C near call into this tail (timer_set tail-
# jumps here) pushes a 16-bit return that a 32-bit ret
# would over-pop, corrupting the caller frame.
# handler that returns without the EOI leaves that
# request in service forever; in fully nested mode it
# inhibits every lower-priority line (IRQ1-IRQ7) for
# the rest of the session, so a guest that unmasks
# IRQ0 and then waits for its INT 0Ah (IRQ2)
# interrupt waits forever (measured on the fork,
# 2026-12-09).
#
# The continue sequence is asm, not C, for a register
# reason: the C port primitives move the port number
# through DX, and the handler may not clobber any
# register of the interrupted context beyond the AX
# it saves.  With immediate port numbers the sequence
# runs on AX alone, so timer_set (timer.c) can call
# it under the C convention too (AX is caller-saved
# there; nothing else is touched).
#
# Placement: the bank-7 tail section (.text.timer,
# bios.ld) with the INT 1Ch timer service; the BIOS
# main image has no room.  POST installs this
# handler at vector 08h (post.c).

    .code16gcc
    .section .text.timer
    .globl int08_entry
int08_entry:
    push %ax
    push %ds
    xor %ax, %ax
    mov %ax, %ds
    decw 0x058A
    jnz int08_cont
    # final tick: mask IRQ0 (5Fh first), EOI, callback
    inb $0x02, %al
    orb $0x01, %al
    outb %al, $0x5F
    outb %al, $0x02
    mov $0x20, %al
    outb %al, $0x00
    outb %al, $0x5F
    int $0x07
    jmp int08_done
int08_cont:
    # non-final tick: EOI, then the continue sequence
    mov $0x20, %al
    outb %al, $0x00
    outb %al, $0x5F
    callw timer_continue_hw
int08_done:
    pop %ds
    pop %ax
    iret

# The continue sequence (INT 1Ch AH=03h): reload
# the 10 ms divisor (24576 at the 2.4576 MHz PIT
# clock) and refresh the IRQ0 unmask.  No PIT
# control write, and CA_TIM_CNT is not consulted.
# The PIC write precedes the wait-port write on
# this path (spec-1c-03.md).  Clobbers AX only.
    .globl timer_continue_hw
timer_continue_hw:
    mov $0x00, %al
    outb %al, $0x71
    mov $0x60, %al
    outb %al, $0x71
    inb $0x02, %al
    andb $0xFE, %al
    outb %al, $0x02
    outb %al, $0x5F
    retw
