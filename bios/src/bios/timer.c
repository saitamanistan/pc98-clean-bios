/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * timer.c -- the INT 1Ch AH=02h interval-timer set
 * service of spec/bios/spec-1c-02.md, called from the
 * INT 1Ch dispatch in int1a.c.  The AH=03h continue
 * sequence and the IRQ0 handler that delivers the
 * timer are int08.S.
 *
 * The contracts are the measured genuine ones (direct
 * handler probes, 2026-12-05; the sheets carry the
 * evidence).  The genuine design has no timer-active
 * work-area flag: the cell [058Eh], which the fork free
 * BIOS uses for that purpose, is never written here;
 * state lives in CA_TIM_CNT and the PIC mask.  AH=02h
 * preserves every register (the fork free BIOS clears
 * AH; the genuine handler does not), and AH=03h is the
 * genuine continue (divisor reload + unmask refresh),
 * not the later generation event-timer cancel.
 *
 * Placement: the BIOS main image is full, so these
 * functions live in the bank-7 tail section
 * (.text.timer, bios.ld), like the INT 1Fh service.
 */

#include <stdint.h>
#include "bios.h"

#define PORT_PIT_CTRL   0x77    /* 8253 control */
#define PORT_PIT_CNT0   0x71    /* 8253 channel 0 data */

/* INT 1Ch AH=02h: arm the single-shot interval timer.
 * The count lives in CA_TIM_CNT and the callback in
 * the INT 07h vector slot (spec-1c-02.md). */
/* POST's timer arm: program channel 0 to mode 3 with
 * the 10 ms divisor (24576 at the 2.4576 MHz PIT clock)
 * and leave it free-running.  This is the state the
 * genuine POST hands over: its own AH=02h arm for the
 * boot hold expires into exactly this -- mode 3 running
 * at 24576, CA_TIM_CNT wrapped to FFFFh on the first
 * tick at count 0 (int08.S), IRQ0 still masked for the
 * guest to unmask on demand, no timer source active.
 * POST writes the three bytes directly rather than
 * through the AH=02h service, which would also unmask
 * IRQ0 and plant a callback in the INT 07h vector --
 * neither belongs to the hand-off state.  Measured on
 * the fork (2026-12-09): the bundle shows INT 08h at
 * ~99.6/s at the DOS prompt, the unarmed set 0/s. */
#ifndef __WATCOMC__
__attribute__((section(".text.timer")))
#endif
void timer_arm_freerun(void)
{
    outb(PORT_PIT_CTRL, 0x36);  /* ch 0, LSB+MSB, mode 3 */
    outb(PORT_PIT_CNT0, 0x00);  /* divisor 24576, LSB */
    outb(PORT_PIT_CNT0, 0x60);  /* divisor 24576, MSB */
}

#ifndef __WATCOMC__
__attribute__((section(".text.timer")))
#endif
void timer_set(struct saved_regs __far *r)
{
    wa_wr16(WA_CA_TIM_CNT, r->cx);
    wa_wr16(0x001C, r->bx);     /* the INT 07h vector slot */
    wa_wr16(0x001E, r->es);
    outb(PORT_PIT_CTRL, 0x36);  /* ch 0, LSB+MSB, mode 3 */
    timer_continue_hw();
}
