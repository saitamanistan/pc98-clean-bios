/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Hardware MDL. BIOS service calls remain small inline interrupt gates. */
#include <stdint.h>
#include "mdl.h"

#define FAR_AT(seg, off, type) ((type __far *)(((uint32_t)(seg) << 16) | (off)))

static volatile uint16_t __far *cursor_row(void)
{ return FAR_AT(0x0060, 0x1f00, volatile uint16_t); }

static volatile uint16_t __far *cursor_col(void)
{ return FAR_AT(0x0060, 0x1f02, volatile uint16_t); }

void mdl_init(void)
{
    *cursor_row() = 0;
    *cursor_col() = 0;
}

void mdl_putc(int c)
{
    uint16_t row = *cursor_row(), col = *cursor_col();
    volatile uint16_t __far *chars = FAR_AT(0xa000, 0, volatile uint16_t);
    volatile uint8_t __far *attrs = FAR_AT(0xa000, 0x2000, volatile uint8_t);
    if ((uint8_t)c == '\n') goto newline;
    if ((uint8_t)c == '\r') { *cursor_col() = 0; return; }
    if ((uint8_t)c == '\b') {
        if (col) *cursor_col() = col - 1;
        return;
    }
    {
        uint16_t cell = row * 80 + col;
        chars[cell] = (uint8_t)c;
        attrs[cell * 2] = 0xe1;
        col++;
        *cursor_col() = col;
    }
    if (col < 80) return;
newline:
    *cursor_col() = 0;
    if (row < 24) *cursor_row() = row + 1;
    else *cursor_row() = 24;
}

void mdl_cls(void)
{
    volatile uint16_t __far *chars = FAR_AT(0xa000, 0, volatile uint16_t);
    volatile uint8_t __far *attrs = FAR_AT(0xa000, 0x2000, volatile uint8_t);
    uint16_t i;
    for (i = 0; i < 2000; i++) {
        chars[i] = 0x0020;
        attrs[i * 2] = 0xe1;
    }
    mdl_init();
}

int mdl_getkey(void)
{
    uint16_t ax = 0;
    __asm__ volatile ("int $0x18" : "+a" (ax) : : "cc", "memory");
    return ax & 0xff;
}

int mdl_cmt_open(int rate)
{
    uint16_t ax = (uint8_t)rate;
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
    return (ax >> 8) & 0xff;
}

int mdl_cmt_getc(void)
{
    uint16_t ax = 0x0100;
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
    return (ax & 0xff00) ? -1 : ax & 0xff;
}

void mdl_cmt_close(void)
{
    uint16_t ax = 0x0400;
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
}

int mdl_com_open(void)
{
    uint16_t ax = 0;
    __asm__ volatile ("int $0x19" : "+a" (ax) : : "cc", "memory");
    return ax & 0xff;
}

void mdl_com_putc(int c)
{
    uint16_t ax = ((uint8_t)c) | 0x0200;
    __asm__ volatile ("int $0x19" : "+a" (ax) : : "cc", "memory");
}

void mdl_com_close(void)
{
    uint16_t ax = 0x0100;
    __asm__ volatile ("int $0x19" : "+a" (ax) : : "cc", "memory");
}

void mdl_halt(void)
{
    __asm__ volatile ("cli");
    for (;;) __asm__ volatile ("hlt");
}
