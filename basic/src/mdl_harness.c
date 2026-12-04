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

void mdl_gfx_write_pixel(int x, int y, int colour)
{
    int plane;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return;
    for (plane = 0; plane < 3; plane++) {
        uint16_t off = (uint16_t)(y * 80 + (x >> 3));
        volatile uint8_t __far *p = at((uint16_t)(0xa800 + plane * 0x800), off);
        uint8_t mask = (uint8_t)(0x80U >> (x & 7));
        if (colour & (1 << plane)) *p |= mask;
        else *p &= (uint8_t)~mask;
    }
}

int mdl_gfx_read_pixel(int x, int y)
{
    int plane, colour = 0;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return -1;
    for (plane = 0; plane < 3; plane++) {
        uint16_t off = (uint16_t)(y * 80 + (x >> 3));
        volatile uint8_t __far *p = at((uint16_t)(0xa800 + plane * 0x800), off);
        if (*p & (0x80U >> (x & 7))) colour |= 1 << plane;
    }
    return colour;
}

void mdl_gfx_clear_rect(int x1, int y1, int x2, int y2, int inset_border)
{
    int plane, y, b, first, last;
    if (inset_border) { x1++; y1++; x2--; y2--; }
    if (x1 < 0) x1 = 0;
    if (y1 < 0) y1 = 0;
    if (x2 > 639) x2 = 639;
    if (y2 > 399) y2 = 399;
    if (x1 > x2 || y1 > y2) return;
    first = x1 >> 3; last = x2 >> 3;
    for (plane = 0; plane < 3; plane++) {
        for (y = y1; y <= y2; y++)
            for (b = first; b <= last; b++) {
                uint8_t mask = 0xff;
                volatile uint8_t __far *p = at((uint16_t)(0xa800 + plane * 0x800),
                                                (uint16_t)(y * 80 + b));
                if (b == first) mask &= (uint8_t)(0xffU >> (x1 & 7));
                if (b == last) mask &= (uint8_t)(0xffU << (7 - (x2 & 7)));
                *p &= (uint8_t)~mask;
            }
    }
}

void mdl_gfx_set_mode(int mode, int display_switch)
{
    (void)mode;
    (void)display_switch;
}

void mdl_gfx_set_border(int colour)
{
    (void)colour;
}

void mdl_gfx_draw(int x1, int y1, int x2, int y2, int colour,
                  int rectangle, unsigned int pattern,
                  int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    typedef void __far (*draw_fn)(int, int, int, int, int, int,
                                  unsigned int, int, int, int, int);
    draw_fn draw = (draw_fn)0xf0001000UL;
    draw(x1, y1, x2, y2, colour, rectangle, pattern,
         clip_x1, clip_y1, clip_x2, clip_y2);
}

void mdl_gfx_fill_rect(int x1, int y1, int x2, int y2, int colour,
                       int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    int x, y, left = x1 < x2 ? x1 : x2, right = x1 > x2 ? x1 : x2;
    int top = y1 < y2 ? y1 : y2, bottom = y1 > y2 ? y1 : y2;
    left++; right--; top++; bottom--;
    if (left < clip_x1) left = clip_x1;
    if (right > clip_x2) right = clip_x2;
    if (top < clip_y1) top = clip_y1;
    if (bottom > clip_y2) bottom = clip_y2;
    for (y = top; y <= bottom; y++)
        for (x = left; x <= right; x++)
            mdl_gfx_write_pixel(x, y, colour);
}

void mdl_gfx_fill_area(int x1, int y1, int x2, int y2, int colour)
{
    int x, y, left = x1 < x2 ? x1 : x2, right = x1 > x2 ? x1 : x2;
    int top = y1 < y2 ? y1 : y2, bottom = y1 > y2 ? y1 : y2;
    for (y = top; y <= bottom; y++)
        for (x = left; x <= right; x++)
            mdl_gfx_write_pixel(x, y, colour);
}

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
