/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Memory-injected MDL for the Unicorn test harness. */
#include <stdint.h>
#include "mdl.h"

#define PAINT_TABLE_OFF 0x2d00
static uint8_t resident_available;
extern uint8_t __paint_workspace;

static volatile uint8_t __far *at(uint16_t seg, uint16_t off)
{
    return (volatile uint8_t __far *)(((uint32_t)seg << 16) | off);
}

static uint16_t current_cs(void)
{
    uint16_t cs;
    __asm__ volatile ("mov %%cs,%0" : "=r" (cs));
    return cs;
}

int __far __attribute__((used, noinline)) paint_read_callback(int x, int y)
{ return mdl_gfx_read_pixel(x, y); }
void __far __attribute__((used, noinline)) paint_write_callback(int x, int y, int colour)
{ mdl_gfx_write_pixel(x, y, colour); }

void mdl_init(void)
{
    volatile uint8_t __far *table = at(0xf000, PAINT_TABLE_OFF);
    *(volatile uint16_t __far *)at(0x3000, 0) = 0;
    *at(0x3000, 2) = 3;
    resident_available = table[0] == 'P' && table[1] == 'B' &&
        table[2] == 'I' && table[3] == 'O' && table[4] == 2 &&
        table[5] == 0 && (table[6] | (table[7] << 8)) >= 28;
}

int mdl_gfx_paint_fill(int sx, int sy, int fill, int border,
                       int left, int right, int top, int bottom)
{
    typedef int __far (*paint_service_fn)(struct mdl_paint_request __far *);
    struct mdl_paint_request request;
    uint16_t cs = current_cs();
    uint16_t read_off, write_off;
    paint_service_fn service = (paint_service_fn)0xf0002d08UL;
    __asm__ volatile ("mov $paint_read_callback,%0" : "=r" (read_off));
    __asm__ volatile ("mov $paint_write_callback,%0" : "=r" (write_off));
    if (!resident_available) return -2;
    request.sx = (int16_t)sx; request.sy = (int16_t)sy;
    request.fill = (uint16_t)fill; request.border = (uint16_t)border;
    request.left = (int16_t)left; request.right = (int16_t)right;
    request.top = (int16_t)top; request.bottom = (int16_t)bottom;
    request.workspace = (uint16_t __far *)(((uint32_t)0x0060 << 16) |
        (uint16_t)(unsigned long)&__paint_workspace);
    request.read_pixel = (mdl_paint_read_fn)(((uint32_t)cs << 16) | read_off);
    request.write_pixel = (mdl_paint_write_fn)(((uint32_t)cs << 16) | write_off);
    return service((struct mdl_paint_request __far *)(((uint32_t)0x0060 << 16) |
        (uint16_t)(unsigned long)&request));
}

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

int mdl_gfx_clear_rect(int x1, int y1, int x2, int y2, int inset_border)
{
    typedef int __far (*clear_service_fn)(struct mdl_clear_request __far *);
    struct mdl_clear_request request;
    clear_service_fn service = (clear_service_fn)0xf0002d17UL;
    if (!resident_available) return -2;
    request.x1 = (int16_t)x1; request.y1 = (int16_t)y1;
    request.x2 = (int16_t)x2; request.y2 = (int16_t)y2;
    request.inset_border = (uint16_t)inset_border;
    return service((struct mdl_clear_request __far *)
        (((uint32_t)0x0060 << 16) | (uint16_t)(unsigned long)&request));
}

void mdl_gfx_set_mode(int mode, int display_switch)
{
    (void)display_switch;
    *at(0x3000, 2) = (uint8_t)mode;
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

static int gfx_fill_call(uint32_t entry, int x1, int y1, int x2, int y2,
                         int colour, int clip_x1, int clip_y1,
                         int clip_x2, int clip_y2)
{
    typedef int __far (*fill_service_fn)(struct mdl_fill_request __far *);
    struct mdl_fill_request request;
    uint16_t cs = current_cs();
    uint16_t write_off;
    fill_service_fn service = (fill_service_fn)entry;
    __asm__ volatile ("mov $paint_write_callback,%0" : "=r" (write_off));
    if (!resident_available) return -2;
    request.x1 = (int16_t)x1; request.y1 = (int16_t)y1;
    request.x2 = (int16_t)x2; request.y2 = (int16_t)y2;
    request.colour = (uint16_t)colour;
    request.clip_left = (int16_t)clip_x1;
    request.clip_right = (int16_t)clip_x2;
    request.clip_top = (int16_t)clip_y1;
    request.clip_bottom = (int16_t)clip_y2;
    request.write_pixel = (mdl_paint_write_fn)(((uint32_t)cs << 16) |
                                               write_off);
    return service((struct mdl_fill_request __far *)
        (((uint32_t)0x0060 << 16) | (uint16_t)(unsigned long)&request));
}

int mdl_gfx_fill_rect(int x1, int y1, int x2, int y2, int colour,
                      int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    return gfx_fill_call(0xf0002d0dUL, x1, y1, x2, y2, colour,
                         clip_x1, clip_y1, clip_x2, clip_y2);
}

int mdl_gfx_fill_area(int x1, int y1, int x2, int y2, int colour)
{
    return gfx_fill_call(0xf0002d12UL, x1, y1, x2, y2, colour, 0, 0, 0, 0);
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
    *(volatile uint16_t __far *)at(0x3e00, 0) = 0;
    return 0;
}

void mdl_com_putc(int c)
{
    volatile uint8_t __far *mem = at(0x3c00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    mem[0x10 + n] = (uint8_t)c;
    *(volatile uint16_t __far *)mem = n + 1;
}

int mdl_com_getc(void)
{
    volatile uint8_t __far *mem = at(0x3e00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint16_t len = *(volatile uint16_t __far *)(mem + 2);
    if (n >= len) return -1;
    *(volatile uint16_t __far *)mem = n + 1;
    return mem[0x10 + n];
}

void mdl_com_close(void) { }

void mdl_halt(void)
{
    for (;;) { }
}
