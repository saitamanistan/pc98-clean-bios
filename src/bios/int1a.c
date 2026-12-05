/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int1a.c -- INT 1Ah: the cassette group AH=00h-05h
 * (spec/bios/spec-1a-cmt.md), AH=30h print string
 * (spec-1a-30.md) and the banked low-nibble module
 * (spec-1a-bank.md: printer functions at nibbles 0/1/2,
 * spec-1a-10.md .. spec-1a-12.md, and the gated device
 * nibbles).
 *
 * On the original generation the cassette interface is the
 * C-bus board PC-9801-03: one muPD8251 USART, the FSK modem
 * board-side analogue - at the port, only bytes exist.  The
 * group provides the byte-stream primitives the BASIC
 * loader consumes: open at the CAS1:/CAS2: rate, receive
 * with error reporting, transmit, close.
 *
 * The cassette assignments, the port map and the USART
 * programming are this project's assignments, recorded in
 * the spec sheet's project-assignment section: the genuine
 * record fixes the group's shape (status in AH, 00h the
 * no-error value; the genuine BASIC calling AH=01h/02h/04h)
 * and leaves the rest UNVERIFIED.
 *
 * Cassette ports (project assignment): 91h USART data, 93h
 * USART command/status, 95h/97h the control latch
 * (low/high).  Latch bit 4 of the low byte is the
 * clock-divider select: set = 600 bit/s (CAS2:), clear =
 * 1200 bit/s (CAS1:); no motor bit is driven.
 *
 * The remaining families are the measured genuine
 * contracts (direct handler probes, 2026-12-05).  The
 * dispatch, by observable behaviour: AH=B4h delegates to
 * the banked Plug-and-Play module - a separate-bank item,
 * not served here (spec-1a-bank.md); AH=30h is the print
 * string; every other bit-4-set value enters the nibble
 * dispatch, which keys on the LOW NIBBLE of AH only; the
 * cassette group takes the remaining low values, and
 * every other bit-4-clear value returns AH=00h.  The
 * genuine set serves the nibbles from a
 * banked module; this image serves the same dispatch from
 * the resident bank (the contract is the dispatch
 * semantics, as with the INT 1Bh class drivers).  For the
 * device nibbles 7/8/B the gates and the measured returns
 * are implemented, but the port protocol of the
 * unidentified device at 140h-14Eh is NOT reproduced -
 * its semantics are UNVERIFIED (spec-1a-bank.md).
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

/* ---- the printer (bank nibbles 0/1/2) --------------------
 * Ports: 40h data, 42h status (bit 2 = can accept data),
 * 46h the printer 8255's control / port C; 37h the system
 * PPI control (BSR commands for its port C, whose bit 6
 * is the printer reset line). */

#define PORT_PRT_DATA   0x40
#define PORT_PRT_STAT   0x42
#define PORT_PRT_CTRL   0x46
#define PORT_SYS_CTRL   0x37
#define PORT_WAIT       0x5F

#define PRT_READY       0x04    /* status bit 2 */

/* The status sense nibbles 0 and 2 end with: AH = bit 2
 * of a fresh status read. */
static uint8_t prt_status_bit(void)
{
    return (uint8_t)((inb(PORT_PRT_STAT) & PRT_READY) ? 1 : 0);
}

/* Nibble 0, printer initialize (spec-1a-10.md): the
 * measured sequence - reset line up, 8255 mode, port C
 * low, a 65536-write settling delay on the wait port,
 * port C high, strobe inactive, reset line down, and the
 * closing status sense into AH.  AL is preserved. */
static void prt_init(struct saved_regs __far *r)
{
    uint16_t i = 0;
    outb(PORT_SYS_CTRL, 0x0D);          /* reset line active */
    outb(PORT_PRT_CTRL, 0x82);          /* 8255 mode set */
    outb(PORT_PRT_CTRL, 0x00);          /* port C = 00h */
    do {
        outb(PORT_WAIT, 0x00);
    } while (++i != 0);                 /* 65536 writes */
    outb(PORT_PRT_CTRL, 0x01);          /* port C = 01h */
    outb(PORT_PRT_CTRL, 0x0F);          /* PSTB inactive */
    outb(PORT_SYS_CTRL, 0x0C);          /* reset line released */
    r->ax = (uint16_t)((r->ax & 0x00FF) |
                       ((uint16_t)prt_status_bit() << 8));
}

/* The single-character write AH=30h loops over: poll the
 * status until the printer can accept data (a wait-port
 * write per failed poll), data out, strobe active then
 * inactive. */
static void prt_putc(uint8_t ch)
{
    while ((inb(PORT_PRT_STAT) & PRT_READY) == 0)
        outb(PORT_WAIT, 0x00);
    outb(PORT_PRT_DATA, ch);
    outb(PORT_PRT_CTRL, 0x0E);          /* PSTB active */
    outb(PORT_PRT_CTRL, 0x0F);          /* PSTB inactive */
}

/* Nibble 1 (spec-1a-11.md): returns AH=01h, AL=0Fh (the
 * last control value written).  The character is read
 * from the frame at the point of use (the cmt_xmit
 * pattern): passed through a register into prt_putc, the
 * byte was lost to this toolchain's allocation across the
 * inlined dispatch (observed: the data port received
 * 00h), so prt_putc serves the memory-sourced string
 * path only. */
static void prt_write(struct saved_regs __far *r)
{
    while ((inb(PORT_PRT_STAT) & PRT_READY) == 0)
        outb(PORT_WAIT, 0x00);
    outb(PORT_PRT_DATA, (uint8_t)(r->ax & 0xFF));
    outb(PORT_PRT_CTRL, 0x0E);           /* PSTB active */
    outb(PORT_PRT_CTRL, 0x0F);          /* PSTB inactive */
    r->ax = 0x010F;
}

/* Nibble 2 (spec-1a-12.md): one status read, AH = bit 2,
 * AL preserved. */
static void prt_status(struct saved_regs __far *r)
{
    r->ax = (uint16_t)((r->ax & 0x00FF) |
                       ((uint16_t)prt_status_bit() << 8));
}

/* AH=30h print string (spec-1a-30.md): exactly CX bytes
 * through prt_putc (a NUL inside the count is printed);
 * BX advances by CX, CX ends at 0, AH=00h, and AL keeps
 * the character path's 0Fh residue when anything was
 * printed. */
static void prt_string(struct saved_regs __far *r)
{
    uint8_t __far *buf = (uint8_t __far *)
        (((uint32_t)r->es << 16) | r->bx);
    uint16_t i, n = r->cx;
    for (i = 0; i < n; i++)
        prt_putc(buf[i]);
    if (n != 0)
        r->ax = (uint16_t)((r->ax & 0xFF00) | 0x000F);
    r->bx = (uint16_t)(r->bx + n);
    r->cx = 0;
    r->ax = (uint16_t)(r->ax & 0x00FF);         /* AH = 00h */
}

/* ---- the banked low-nibble module (spec-1a-bank.md) ----- */

static void bank_dispatch(struct saved_regs __far *r)
{
    uint8_t ah;
    switch ((uint8_t)(r->ax >> 8) & 0x0F) {
    case 0x0: prt_init(r);   break;
    case 0x1: prt_write(r);  break;
    case 0x2: prt_status(r); break;
    case 0x7:
    case 0x8:
        /* Device functions gated on [0458h] bit 1: the
         * measured present-state return, without the
         * unidentified device's port protocol. */
        if (wa_rd8(WA_DEV_FLAG1) & 0x02)
            r->ax = 0x044D;
        else
            r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    case 0x9:
        /* The flag sense over both gate cells, no I/O. */
        ah = 0;
        if (wa_rd8(WA_DEV_FLAG1) & 0x02) {
            ah = 0x01;
            if (wa_rd8(WA_DEV_FLAG2) & 0x80)
                ah = (uint8_t)(ah | 0x80);
        }
        r->ax = (uint16_t)((r->ax & 0x00FF) | ((uint16_t)ah << 8));
        break;
    case 0xA:
        /* Two fixed device writes, then the printer
         * initialize (whose return this call shares). */
        if (wa_rd8(WA_DEV_FLAG1) & 0x02) {
            outb(0x142, 0x04);
            outb(0x149, 0x00);
            prt_init(r);
        } else {
            r->ax = (uint16_t)(r->ax & 0x00FF);
        }
        break;
    case 0xB:
        /* Gated on [05B3h] bit 7; as nibbles 7/8. */
        if (wa_rd8(WA_DEV_FLAG2) & 0x80)
            r->ax = 0x044D;
        else
            r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    case 0xD:
        /* Gated on [05B3h] bit 7: the AH=06h return, no
         * I/O in the measured state. */
        ah = (uint8_t)((wa_rd8(WA_DEV_FLAG2) & 0x80) ? 0x06 : 0x00);
        r->ax = (uint16_t)((r->ax & 0x00FF) | ((uint16_t)ah << 8));
        break;
    default:
        /* Nibbles 3, 4, C are stubs; 5, 6, E, F return
         * AH=00h with no effect in the measured reference
         * state (5/6's activating condition is
         * UNVERIFIED, spec-1a-bank.md). */
        r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    }
}

void int1a_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    (void)seg;
    if (ah == 0xB4) {
        /* Delegated to the banked Plug-and-Play module:
         * a separate-bank item, not served here; the
         * registers keep the caller's values until that
         * module exists (spec-1a-bank.md). */
        return;
    }
    if (ah == 0x30) {
        /* Print string sits in the legacy family although
         * its AH has bit 4 set: it is checked before the
         * bank routing (the measured dispatch order). */
        prt_string(r);
        return;
    }
    if (ah & 0x10) {
        bank_dispatch(r);
        return;
    }
    switch (ah) {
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
        /* The measured legacy default: AH=00h, no other
         * effect (spec-1a-bank.md). */
        r->ax = (uint16_t)(r->ax & 0x00FF);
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
