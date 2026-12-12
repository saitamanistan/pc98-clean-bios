/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * INT 19h RS-232C subset for BASIC text I/O. The service mapping and
 * 8251 mode are project assignments in spec/basic/statements/serial-output.md;
 * genuine function-level contracts remain UNVERIFIED.
 */
#include <stdint.h>
#include "bios.h"

#define COM_DATA 0x30
#define COM_STAT 0x32

void int19_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    (void)seg;
    switch (ah) {
    case 0x00:
        outb(0x77, 0xB6);
        outb(0x75, 0x10); outb(0x75, 0x00);
        outb(COM_STAT, 0x00); outb(COM_STAT, 0x00);
        outb(COM_STAT, 0x00); outb(COM_STAT, 0x40);
        outb(COM_STAT, 0x4E); outb(COM_STAT, 0x15);
        wa_wr16(0x0556, 1); wa_wr16(0x0558, 0);
        r->ax &= 0x00FF;
        break;
    case 0x01:
        outb(COM_STAT, 0x00);
        wa_wr16(0x0556, 0); wa_wr16(0x0558, 0);
        r->ax &= 0x00FF;
        break;
    case 0x02:
        if (wa_rd16(0x0556) == 0 && wa_rd16(0x0558) == 0) {
            r->ax = (uint16_t)((r->ax & 0x00FF) | 0x0100);
            break;
        }
        while ((inb(COM_STAT) & 0x01) == 0) { }
        outb(COM_DATA, (uint8_t)r->ax);
        r->ax &= 0x00FF;
        break;
    case 0x03:
    case 0x05:
    case 0x06:
        /* Genuine gated set (spec/bios/spec-19-03.md, spec-19-05.md,
         * spec-19-06.md): while the channel is closed each returns
         * AH=01h at once, like AH=02h/04h above.  The open-channel
         * bodies are UNVERIFIED in those sheets, so an open channel
         * leaves the registers unchanged instead of inventing one. */
        if (wa_rd16(0x0556) == 0 && wa_rd16(0x0558) == 0)
            r->ax = (uint16_t)((r->ax & 0x00FF) | 0x0100);
        break;
    case 0x04:
        if (wa_rd16(0x0556) == 0 && wa_rd16(0x0558) == 0) {
            r->ax = (uint16_t)((r->ax & 0x00FF) | 0x0100);
            break;
        }
        while ((inb(COM_STAT) & 0x02) == 0) { }
        r->ax = (uint16_t)(inb(COM_DATA));
        break;
    default:
        if (ah >= 7) r->ax &= 0x00FF;
        break;
    }
}

#ifndef __WATCOMC__
__asm__(
    ".text\n"
    ".globl int19_entry\n"
    "int19_entry:\n"
    "  push %ax\n  push %bx\n  push %cx\n  push %dx\n"
    "  push %si\n  push %di\n  push %bp\n  push %ds\n  push %es\n"
    "  mov %sp, %bp\n  push %cs\n  push %ss\n  push %bp\n"
    "  call int19_dispatch\n  add $6, %sp\n"
    "  pop %es\n  pop %ds\n  pop %bp\n  pop %di\n  pop %si\n"
    "  pop %dx\n  pop %cx\n  pop %bx\n  pop %ax\n  iret\n"
);
#endif
