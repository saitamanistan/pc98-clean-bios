/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * int1c.c -- INT 1Ch, the calendar and interval timer
 * (spec/bios/spec-1c-00.md .. spec-1c-03.md), and the
 * IRQ0 handler that delivers the timer.
 *
 * The contracts are the measured genuine ones (direct
 * handler probes, 2026-12-05; the sheets carry the
 * evidence).  Two divergences of the fork's free BIOS are
 * deliberately NOT followed: AH=02h preserves AH (the
 * free BIOS clears it), and AH=03h is the genuine
 * "continue" (divisor reload + unmask refresh), not the
 * later generation's event-timer cancel.  The genuine
 * design has no "timer active" work-area flag: [058Eh],
 * which the free BIOS uses for that purpose, is never
 * written here; state lives in CA_TIM_CNT and the PIC
 * mask.
 *
 * The calendar clock is a muPD4990A: a command/data/
 * clock/strobe composite byte on port 20h (bit 3 STB,
 * bit 4 CLK, bit 5 DATA, standing 07h in the low bits)
 * and serial data in on port 33h bit 0.  A command phase
 * clocks the 4 command bits LSB-first, then pulses STB.
 * Commands: 1 = SHIFT, 2 = TIMESET, 3 = TIMEREAD.
 */

#include <stdint.h>
#include "bios.h"

#define PORT_CLK_CTRL   0x20    /* muPD4990A control byte */
#define PORT_CLK_DATA   0x33    /* muPD4990A data in, bit 0 */
#define PORT_PIT_DATA   0x71    /* 8253 channel 0 data */
#define PORT_PIT_CTRL   0x77    /* 8253 control */
#define PORT_PIC1_CMD   0x00    /* 8259 master command (EOI) */
#define PORT_PIC1_DATA  0x02    /* 8259 master mask */
#define PORT_WAIT       0x5F    /* wait-state port */

/* PIT divisor 24576: a 10 ms tick at the 2.4576 MHz clock. */
#define PIT_DIV_LO      0x00
#define PIT_DIV_HI      0x60

/* ---- the clock chip ------------------------------------ */

/* One command phase: 4 bits LSB-first, each clocked by a
 * CLK 0->1 write pair, then the STB pulse. */
static void clk_command(uint8_t cmd)
{
    uint8_t i;
    for (i = 0; i < 4; i++) {
        uint8_t bit = (uint8_t)(((cmd >> i) & 1) << 5);
        outb(PORT_CLK_CTRL, (uint8_t)(0x07 | bit));
        outb(PORT_CLK_CTRL, (uint8_t)(0x17 | bit));
    }
    outb(PORT_CLK_CTRL, 0x0F);          /* STB */
    outb(PORT_CLK_CTRL, 0x07);
}

static void cal_read(struct saved_regs __far *r)
{
    uint8_t __far *buf = (uint8_t __far *)
        (((uint32_t)r->es << 16) | r->bx);
    uint8_t rx[6];
    uint8_t i, j;
    clk_command(3);                     /* TIMEREAD */
    clk_command(1);                     /* SHIFT */
    for (i = 0; i < 36; i++)            /* settling wait */
        outb(PORT_WAIT, 0x00);
    /* 48 bits, LSB first per byte; the chip sends the
     * second first and the year last. */
    for (j = 0; j < 6; j++) {
        uint8_t byte = 0;
        for (i = 0; i < 8; i++) {
            byte |= (uint8_t)((inb(PORT_CLK_DATA) & 1) << i);
            outb(PORT_CLK_CTRL, 0x17);  /* clock pulse */
            outb(PORT_CLK_CTRL, 0x07);
        }
        rx[j] = byte;
    }
    for (j = 0; j < 6; j++)
        buf[j] = rx[5 - j];
}

static void cal_write(struct saved_regs __far *r)
{
    uint8_t __far *buf = (uint8_t __far *)
        (((uint32_t)r->es << 16) | r->bx);
    uint8_t i, j;
    clk_command(1);                     /* SHIFT */
    for (j = 0; j < 6; j++) {
        uint8_t byte = buf[5 - j];      /* second first */
        for (i = 0; i < 8; i++) {
            uint8_t bit = (uint8_t)(((byte >> i) & 1) << 5);
            outb(PORT_CLK_CTRL, (uint8_t)(0x07 | bit));
            outb(PORT_CLK_CTRL, (uint8_t)(0x17 | bit));
        }
    }
    clk_command(2);                     /* TIMESET */
}

/* ---- the interval timer -------------------------------- */

/* The continue sequence (AH=03h), shared with the IRQ0
 * handler's non-final tick: divisor reload and the IRQ0
 * unmask refresh.  No PIT control write. */
static void timer_continue_hw(void)
{
    uint8_t mask;
    outb(PORT_PIT_DATA, PIT_DIV_LO);
    outb(PORT_PIT_DATA, PIT_DIV_HI);
    mask = (uint8_t)(inb(PORT_PIC1_DATA) & 0xFE);
    outb(PORT_PIC1_DATA, mask);
    outb(PORT_WAIT, mask);
}

static void timer_set(struct saved_regs __far *r)
{
    wa_wr16(WA_CA_TIM_CNT, r->cx);
    /* The callback lives in the INT 07h vector slot. */
    wa_wr16(0x001C, r->bx);
    wa_wr16(0x001E, r->es);
    outb(PORT_PIT_CTRL, 0x36);  /* ch 0, LSB+MSB, mode 3 */
    timer_continue_hw();
}

void int1c_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    (void)seg;
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x00: cal_read(r);       break;
    case 0x01: cal_write(r);      break;
    case 0x02: timer_set(r);      break;
    case 0x03: timer_continue_hw(); break;
    default:
        /* AH >= 04h: immediate return, registers preserved
         * (the census class S). */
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
    "  push %cs\n"        /* arg 2: image segment */
    "  push %ss\n"        /* arg 1: far pointer to the frame */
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

/* ---- IRQ0 delivery ---------------------------------------
 * The measured delivery contract (spec-1c-02.md): count
 * down CA_TIM_CNT; a non-final tick EOIs and runs the
 * continue sequence; the final tick masks IRQ0 (the 5Fh
 * write precedes the PIC write on this path only), EOIs,
 * reloads nothing, and invokes the callback through the
 * INT 07h vector.  The handler runs with DS = 0, as the
 * genuine one does. */
void timer_isr_c(void)
{
    uint16_t cnt = (uint16_t)(wa_rd16(WA_CA_TIM_CNT) - 1);
    wa_wr16(WA_CA_TIM_CNT, cnt);
    if (cnt != 0) {
        outb(PORT_PIC1_CMD, 0x20);      /* EOI */
        outb(PORT_WAIT, 0x20);
        timer_continue_hw();
        return;
    }
    {
        uint8_t mask = (uint8_t)(inb(PORT_PIC1_DATA) | 0x01);
        outb(PORT_WAIT, mask);
        outb(PORT_PIC1_DATA, mask);     /* mask IRQ0 */
    }
    outb(PORT_PIC1_CMD, 0x20);          /* EOI */
    outb(PORT_WAIT, 0x20);
    __asm__ volatile ("int $0x07");     /* the callback */
}

__asm__(
    ".text\n"
    ".globl timer_isr_entry\n"
    "timer_isr_entry:\n"
    "  sti\n"
    "  push %ax\n"
    "  push %bx\n"
    "  push %cx\n"
    "  push %dx\n"
    "  push %si\n"
    "  push %di\n"
    "  push %bp\n"
    "  push %ds\n"
    "  push %es\n"
    "  xor %ax, %ax\n"
    "  mov %ax, %ds\n"
    "  call timer_isr_c\n"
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
