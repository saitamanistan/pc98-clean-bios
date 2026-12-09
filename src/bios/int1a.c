/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int1a.c -- INT 1Ah, the cassette group AH=00h-05h
 * (spec/bios/spec-1a-cmt.md).
 *
 * On the original generation the cassette interface is the
 * C-bus board PC-9801-03: one muPD8251 USART, the FSK modem
 * board-side analogue - at the port, only bytes exist.  The
 * group provides the byte-stream primitives the BASIC
 * loader consumes: open at the CAS1:/CAS2: rate, receive
 * with error reporting, transmit, close.
 *
 * The per-function assignments, the port map and the USART
 * programming are this project's assignments, recorded in
 * the spec sheet's project-assignment section: the genuine
 * record fixes the group's shape (status in AH, 00h the
 * no-error value; the genuine BASIC calling AH=01h/02h/04h)
 * and leaves the rest UNVERIFIED.  The vector's other
 * families (the bit-4 banked family, AH=30h print-string)
 * are outside this item and keep the previous behaviour:
 * registers unchanged on return.
 *
 * Ports (project assignment): 91h USART data, 93h USART
 * command/status, 95h/97h the control latch (low/high).
 * Latch bit 4 of the low byte is the clock-divider select:
 * set = 600 bit/s (CAS2:), clear = 1200 bit/s (CAS1:); no
 * motor bit is driven.
 */

#include <stdint.h>
#include "bios.h"

#define PORT_CMT_DATA   0x91
#define PORT_CMT_CMD    0x93
#define PORT_CMT_LATCH  0x95    /* low byte; high byte at 97h */

#define CST_TXRDY       0x01
#define CST_RXRDY       0x02
#define CST_ERR         0x38    /* PE | OE | FE */

/* Asynchronous mode: x16 (the board's established clocks),
 * 8-bit character, no parity, 1 stop bit. */
#define CMT_MODE        0x4E
/* Run command: transmit + receive enabled, error reset. */
#define CMT_CMD_RUN     0x15

static void cmt_open(struct saved_regs __far *r)
{
    uint8_t rate = (uint8_t)(r->ax & 0xFF);
    outb(PORT_CMT_LATCH, (uint8_t)(rate == 0x02 ? 0x10 : 0x00));
    outb((uint16_t)(PORT_CMT_LATCH + 2), 0x00);
    /* The 8251 reset dance (the keyboard module's pattern):
     * three mode-phase bytes and the internal-reset command
     * reach the reset state from any phase; then the mode
     * byte and the run command. */
    outb(PORT_CMT_CMD, 0x00);
    outb(PORT_CMT_CMD, 0x00);
    outb(PORT_CMT_CMD, 0x00);
    outb(PORT_CMT_CMD, 0x40);
    outb(PORT_CMT_CMD, CMT_MODE);
    outb(PORT_CMT_CMD, CMT_CMD_RUN);
    r->ax = (uint16_t)(r->ax & 0x00FF);         /* AH = 00h */
}

static void cmt_recv(struct saved_regs __far *r)
{
    for (;;) {
        uint8_t st = inb(PORT_CMT_CMD);
        if (st & CST_ERR) {
            /* A flagged byte is not a good byte: discard it
             * if one is latched, reset the flags, report. */
            if (st & CST_RXRDY)
                (void)inb(PORT_CMT_DATA);
            outb(PORT_CMT_CMD, CMT_CMD_RUN);
            r->ax = (uint16_t)((r->ax & 0x00FF) | 0x0100);
            return;
        }
        if (st & CST_RXRDY) {
            r->ax = inb(PORT_CMT_DATA);         /* AH = 00h */
            return;
        }
    }
}

static void cmt_xmit(struct saved_regs __far *r)
{
    uint8_t byte = (uint8_t)(r->ax & 0xFF);
    /* The error flags are receive-side state; transmit
     * waits on TxRDY alone. */
    while ((inb(PORT_CMT_CMD) & CST_TXRDY) == 0)
        ;
    outb(PORT_CMT_DATA, byte);
    r->ax = (uint16_t)(r->ax & 0x00FF);         /* AH = 00h */
}

static void cmt_close(struct saved_regs __far *r)
{
    outb(PORT_CMT_CMD, 0x00);   /* transmit + receive off */
    r->ax = (uint16_t)(r->ax & 0x00FF);         /* AH = 00h */
}

void int1a_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    (void)seg;
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x00: cmt_open(r);  break;
    case 0x01: cmt_recv(r);  break;
    case 0x02: cmt_xmit(r);  break;
    case 0x04: cmt_close(r); break;
    case 0x03:
    case 0x05:
        /* Not provided (project assignment): the no-error
         * return the collapsed set gives these two values;
         * their original semantics stay UNVERIFIED. */
        r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    default:
        /* Other families of this vector are outside the
         * item: registers unchanged, as before. */
        break;
    }
}

__asm__(
    ".text\n"
    ".globl int1a_entry\n"
    "int1a_entry:\n"
    "  push %ax\n"
    "  push %bx\n"
    "  push %cx\n"
    "  push %dx\n"
    "  push %si\n"
    "  push %di\n"
    "  push %bp\n"
    "  push %ds\n"
    "  push %es\n"
    "  mov %sp, %bp\n"
    "  push %cs\n"        /* arg 2: image segment */
    "  push %ss\n"        /* arg 1: far pointer to the frame */
    "  push %bp\n"
    "  call int1a_dispatch\n"
    "  add $6, %sp\n"
    "  pop %es\n"
    "  pop %ds\n"
    "  pop %bp\n"
    "  pop %di\n"
    "  pop %si\n"
    "  pop %dx\n"
    "  pop %cx\n"
    "  pop %bx\n"
    "  pop %ax\n"
    "  iret\n"
);

/* ---- INT 1Ch: calendar clock (uPD4990A RTC) read,
 * and the dispatch for the interval-timer services
 * (AH=02h/03h live in timer.c and int08.S;
 * spec/bios/spec-1c-02.md and spec-1c-03.md) ---- */

static void rtc_cmd(uint8_t cmd)
{
    outb(0x20, cmd);
    outb(0x5F, 0);
    outb(0x20, (uint8_t)(cmd | 0x08));  /* STB high */
    outb(0x5F, 0);
    outb(0x20, cmd);                    /* STB low */
    outb(0x5F, 0);
}

static void cal_read(struct saved_regs __far *r)
{
    uint8_t __far *dst = (uint8_t __far *)(((uint32_t)r->es << 16) | r->bx);
    int i, b;
    rtc_cmd(0x03);  /* TIME READ */
    rtc_cmd(0x01);  /* REGISTER SHIFT */
    for (i = 0; i < 6; i++) {
        uint8_t v = 0;
        for (b = 0; b < 8; b++) {
            if (inb(0x33) & 0x01)
                v |= (uint8_t)(1u << b);
            outb(0x20, 0x11);   /* CLK high */
            outb(0x5F, 0);
            outb(0x20, 0x01);   /* CLK low */
            outb(0x5F, 0);
        }
        dst[5 - i] = v;
    }
    rtc_cmd(0x00);  /* REGISTER HOLD */
}

void int1c_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    (void)seg;
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x00: cal_read(r);         break;
    case 0x02: timer_set(r);        break;
    case 0x03: timer_continue_hw(); break;
    default:
        /* AH=01h and AH>=04h: the immediate, register-
         * preserving return the dispatch has always given
         * them.  The AH=01h calendar write is a separate
         * item, outside this one. */
        break;
    }
}

__asm__(
    ".text\n"
    ".globl int1c_entry\n"
    "int1c_entry:\n"
    "  push %ax\n"
    "  push %bx\n"
    "  push %cx\n"
    "  push %dx\n"
    "  push %si\n"
    "  push %di\n"
    "  push %bp\n"
    "  push %ds\n"
    "  push %es\n"
    "  mov %sp, %bp\n"
    "  push %cs\n"
    "  push %ss\n"
    "  push %bp\n"
    "  call int1c_dispatch\n"
    "  add $6, %sp\n"
    "  pop %es\n"
    "  pop %ds\n"
    "  pop %bp\n"
    "  pop %di\n"
    "  pop %si\n"
    "  pop %dx\n"
    "  pop %cx\n"
    "  pop %bx\n"
    "  pop %ax\n"
    "  iret\n"
);
