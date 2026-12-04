/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Memory-injected MDL for the Unicorn test harness. */
#include <stdint.h>
#include "mdl.h"

static volatile uint8_t __far *at(uint16_t seg, uint16_t off)
{
    return (volatile uint8_t __far *)(((uint32_t)seg << 16) | off);
}

void mdl_init(void) { *(volatile uint16_t __far *)at(0x3000, 0) = 0; }

void mdl_putc(int c)
{
    volatile uint8_t __far *mem = at(0x3000, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    mem[0x10 + n] = (uint8_t)c;
    *(volatile uint16_t __far *)mem = n + 1;
}

void mdl_cls(void) { *(volatile uint16_t __far *)at(0x3000, 0) = 0; }

int mdl_getkey(void)
{
    volatile uint8_t __far *mem = at(0x3800, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint8_t c = mem[0x10 + n];
    if (!c) return 0x0d;
    *(volatile uint16_t __far *)mem = n + 1;
    return c;
}

int mdl_cmt_open(int rate)
{
    (void)rate;
    *(volatile uint16_t __far *)at(0x3a00, 0) = 0;
    return 0;
}

int mdl_cmt_getc(void)
{
    volatile uint8_t __far *mem = at(0x3a00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint16_t len = *(volatile uint16_t __far *)(mem + 2);
    if (n >= len) return -1;
    *(volatile uint16_t __far *)mem = n + 1;
    return mem[0x10 + n];
}

void mdl_cmt_close(void) { }

int mdl_com_open(void)
{
    *(volatile uint16_t __far *)at(0x3c00, 0) = 0;
    return 0;
}

void mdl_com_putc(int c)
{
    volatile uint8_t __far *mem = at(0x3c00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    mem[0x10 + n] = (uint8_t)c;
    *(volatile uint16_t __far *)mem = n + 1;
}

void mdl_com_close(void) { }

void mdl_halt(void)
{
    for (;;) { }
}
