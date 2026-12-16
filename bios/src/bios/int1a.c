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
 * semantics, as with the INT 1Bh class drivers).  The
 * device at 140h-14Eh is the printer interface's IEEE STD
 * 1284 block (spec-parallel-1284.md); its present-state
 * protocol -- the adapter test, the mode-set sequences,
 * the status transform, the mode bookkeeping -- was
 * measured against the genuine handler on 2026-12-06 and
 * is implemented below (spec-1a-bank.md).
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

/* The IEEE STD 1284 printer block probe
 * (spec-parallel-1284.md): the mode register's bit 4
 * must follow writes both ways (the published canonical
 * presence test).  A present block publishes [0458h]
 * bit 1 (full Centronics available) and [05B3h] bit 7
 * (1284 equipped) -- the two flags the INT 1Ah banked
 * module's device functions gate on.  The genuine POST's
 * own probe sequence is not observable in the current
 * rig; this is the published test, and the publication
 * itself is the measured flag contract. */
void pp1284_probe(void)
{
    uint8_t v = inb(0x149);
    uint8_t hi, lo;
    outb(0x149, (uint8_t)(v | 0x10));
    hi = inb(0x149);
    outb(0x149, (uint8_t)(v & ~0x10));
    lo = inb(0x149);
    outb(0x149, v);
    if ((hi & 0x10) && !(lo & 0x10)) {
        wa_wr8(WA_DEV_FLAG1,
               (uint8_t)(wa_rd8(WA_DEV_FLAG1) | 0x02));
        wa_wr8(WA_DEV_FLAG2,
               (uint8_t)(wa_rd8(WA_DEV_FLAG2) | 0x80));
    }
}

/* ---- the banked low-nibble module (spec-1a-bank.md) ----- */

/* ---- the IEEE STD 1284 block (ports 140h-14Eh) ---------
 * The device model is spec-parallel-1284.md; the contracts
 * below are spec-1a-bank.md, measured against the genuine
 * handler on 2026-12-06 with the harness stub present.
 * (The gate-only returns this code replaces were the
 * open-bus special case of these sequences: every status
 * read is FFh there, and the transform of FFh is 044Dh.) */

/* The return the device functions build from a status
 * read: AH the end status, AL the port status in the
 * legacy layout.  The boolean form was verified against
 * the genuine handler at all 256 status bytes. */
static uint16_t prt1284_xform(uint8_t s)
{
    uint8_t ah = 0;
    uint8_t al;
    if (!(s & 0x02) || (s & 0x20))
        ah |= 0x04;
    if ((s & 0x02) && !(s & 0x20) && !(s & 0x08))
        ah |= 0x02;
    if (!((s & 0x02) && ((s & 0x20) || ((s & 0x08) && (s & 0x80)))))
        ah |= 0x01;
    al = (uint8_t)((!(s & 0x10) ? 0x80 : 0) | ((s & 0x08) ? 0x40 : 0) |
                   (!(s & 0x20) ? 0x20 : 0) | (!(s & 0x02) ? 0x10 : 0) |
                   ((s & 0x80) ? 0x0C : 0) | ((s & 0x40) ? 0x01 : 0));
    return (uint16_t)(((uint16_t)ah << 8) | al);
}

/* The conversion-adapter test on the data path: data
 * bit 7 is driven low (7Fh), then high (FFh); if status
 * bit 1 (the +5V line) is low for the first read and
 * high for the second, the line followed the data
 * through the loopback of the simple-Centronics
 * conversion adapter and the call fails with the mode
 * error.  A first read with bit 1 already high skips
 * the second write/read.  Returns 1 on the signature. */
static int prt1284_adapter_test(void)
{
    uint8_t s;
    outb(0x140, 0x7F);
    s = inb(0x141);
    if (s & 0x02)
        return 0;
    outb(0x140, 0xFF);
    s = inb(0x141);
    return (s & 0x02) != 0;
}

/* The adapter test in the mode-switch wrapper the mode
 * functions share while the recorded current mode
 * ([0458h] bit 2) is simple: enter the extended mode,
 * test, and drop back to simple before returning. */
static int prt1284_mode_test(void)
{
    int err;
    outb(0x149, 0x10);
    outb(0x14E, 0x00);
    outb(0x142, 0x04);
    err = prt1284_adapter_test();
    outb(0x142, 0x04);
    outb(0x149, 0x00);
    return err;
}

static void prt1284_mode_error(struct saved_regs __far *r)
{
    r->ax = (uint16_t)((r->ax & 0x00FF) | 0x0600);
}

/* Nibbles 7 and B: set a device mode.  The two sets
 * share the measured sequence end to end -- the adapter
 * test in the recorded mode's form, the INIT pulse and
 * the closing status read -- and differ only in the ECR
 * value written (00h full Centronics / 20h I/O) and in
 * the recorded I/O state, which is that same value's
 * bit 5: [05B3h] bit 5 ends up equal to the ECR bit. */
/* The two mode/status services sit in the bank-7 tail
 * section (.text.prt1284, after the INT 1Ch timer section):
 * the main image is full, and the tail is this tree's
 * established home for a runtime service that does not
 * fit -- the same placement timer.o uses.  Same segment,
 * near calls, no bank switch: the dispatch stays resident
 * as spec-1a-bank.md's implementation note requires. */
#ifdef __WATCOMC__
#pragma code_seg("CODE_TAIL", "CODE_TL")
#else
__attribute__((section(".text.prt1284")))
#endif
static void prt1284_mode_set(struct saved_regs __far *r,
                             uint8_t ecr)
{
    uint8_t s;
    if (wa_rd8(WA_DEV_FLAG1) & 0x04) {
        outb(0x142, 0x04);
        if (prt1284_adapter_test()) {
            prt1284_mode_error(r);
            return;
        }
    } else {
        if (prt1284_mode_test()) {
            prt1284_mode_error(r);
            return;
        }
        outb(0x149, 0x10);
    }
    outb(0x14E, ecr);
    outb(0x142, 0x04);
    outb(0x142, 0x00);
    outb(0x142, 0x04);
    s = inb(0x141);
    wa_wr8(WA_DEV_FLAG1, (uint8_t)(wa_rd8(WA_DEV_FLAG1) | 0x04));
    wa_wr8(WA_DEV_FLAG2,
           (uint8_t)((wa_rd8(WA_DEV_FLAG2) & ~0x20) |
                     (ecr & 0x20)));
    r->ax = prt1284_xform(s);
}

/* Nibble 8: acquire the full Centronics status.  In the
 * full mode already, the status port reads directly;
 * otherwise the call switches, reads and restores, and
 * leaves the recorded mode untouched. */
#ifndef __WATCOMC__
__attribute__((section(".text.prt1284"), noinline))
#endif
static void prt1284_status_get(struct saved_regs __far *r)
{
    uint8_t s;
    if (wa_rd8(WA_DEV_FLAG1) & 0x04) {
        r->ax = prt1284_xform(inb(0x141));
        return;
    }
    if (prt1284_mode_test()) {
        prt1284_mode_error(r);
        return;
    }
    outb(0x149, 0x10);
    outb(0x142, 0x04);
    s = inb(0x141);
    outb(0x142, 0x04);
    outb(0x149, 0x00);
    r->ax = prt1284_xform(s);
}

static void bank_dispatch(struct saved_regs __far *r)
{
    uint8_t ah;
    switch ((uint8_t)(r->ax >> 8) & 0x0F) {
    case 0x0: prt_init(r);   break;
    case 0x1: prt_write(r);  break;
    case 0x2: prt_status(r); break;
    case 0x7:
        /* Full Centronics mode set (spec-1a-17.md). */
        if (wa_rd8(WA_DEV_FLAG1) & 0x02)
            prt1284_mode_set(r, 0x00);
        else
            r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    case 0x8:
        /* Full Centronics status acquisition. */
        if (wa_rd8(WA_DEV_FLAG1) & 0x02)
            prt1284_status_get(r);
        else
            r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    case 0x9:
        /* The printer-mode readout over both cells, no
         * I/O (spec-1a-19.md): bit 0 = full Centronics
         * available, bit 1 = the recorded current mode,
         * bits 7:5 = [05B3h] bits 7:5 as recorded. */
        ah = 0;
        if (wa_rd8(WA_DEV_FLAG1) & 0x02) {
            ah = (uint8_t)(0x01 |
                 ((wa_rd8(WA_DEV_FLAG1) & 0x04) ? 0x02 : 0) |
                 (wa_rd8(WA_DEV_FLAG2) & 0xE0));
        }
        r->ax = (uint16_t)((r->ax & 0x00FF) | ((uint16_t)ah << 8));
        break;
    case 0xA:
        /* Two fixed device writes, then the printer
         * initialize (whose return this call shares);
         * selecting the simple mode clears the recorded
         * full mode and the I/O state. */
        if (wa_rd8(WA_DEV_FLAG1) & 0x02) {
            outb(0x142, 0x04);
            outb(0x149, 0x00);
            prt_init(r);
            wa_wr8(WA_DEV_FLAG1,
                   (uint8_t)(wa_rd8(WA_DEV_FLAG1) & ~0x04));
            wa_wr8(WA_DEV_FLAG2,
                   (uint8_t)(wa_rd8(WA_DEV_FLAG2) & ~0x20));
        } else {
            r->ax = (uint16_t)(r->ax & 0x00FF);
        }
        break;
    case 0xB:
        /* I/O mode set, gated on [05B3h] bit 7. */
        if (wa_rd8(WA_DEV_FLAG2) & 0x80)
            prt1284_mode_set(r, 0x20);
        else
            r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    case 0xC:
        /* Transfer-function check: with the block
         * equipped the genuine handler answers the
         * AH=06h mode error, no I/O (measured
         * 2026-12-06); without it, the AH=00h stub. */
    case 0xD:
        /* Data input: the same measured contract -- the
         * AH=06h mode error with the block equipped, no
         * I/O in every measured state, including I/O mode
         * armed by nibble B; this ROM provides no input
         * handshake (spec-1a-bank.md). */
        ah = (uint8_t)((wa_rd8(WA_DEV_FLAG2) & 0x80) ? 0x06 : 0x00);
        r->ax = (uint16_t)((r->ax & 0x00FF) | ((uint16_t)ah << 8));
        break;
    default:
        /* Nibbles 3, 4 are stubs; 5, 6, E, F return
         * AH=00h with no effect in the measured reference
         * state (5/6's activating condition is
         * UNVERIFIED, spec-1a-bank.md). */
        r->ax = (uint16_t)(r->ax & 0x00FF);
        break;
    }
}

#ifdef __WATCOMC__
#pragma code_seg()
#endif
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

#ifndef __WATCOMC__
__asm__(
    ".text\n"
    ".globl int1a_entry\n"
    "int1a_entry:\n"
    "  sti\n"
    "  push %ds\n"
    "  push %dx\n"
    "  jmp 1f\n"
    "  .fill 20, 1, 0x90\n"
    "1:\n"
    "  pop %dx\n"
    "  pop %ds\n"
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
#endif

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

#ifndef __WATCOMC__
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
#endif
