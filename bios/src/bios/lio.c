/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Clean graph-LIO services.  This first slice implements GCIRCLE (INT A8h)
 * using the parameter contract in spec/basic/graphics-lio.md.
 */
#include <stdint.h>
#include "bios.h"

static uint16_t lio_w16(struct saved_regs __far *r, uint16_t off)
{
    uint16_t __far *p = (uint16_t __far *)
        (((uint32_t)r->ds << 16) | (uint16_t)(r->bx + off));
    return *p;
}

static uint8_t lio_b8(struct saved_regs __far *r, uint16_t off)
{
    uint8_t __far *p = (uint8_t __far *)
        (((uint32_t)r->ds << 16) | (uint16_t)(r->bx + off));
    return *p;
}

static int lio_s16(struct saved_regs __far *r, uint16_t off)
{
    return (int)(int16_t)lio_w16(r, off);
}

static int lio_arc_contains(int cx, int cy, int x, int y,
                            int sx, int sy, int ex, int ey,
                            uint8_t flags)
{
    long ax, ay, bx, by, px, py, c1, c2;
    if (!(flags & 1)) return 1;
    if ((flags & 0x10) && sx == ex && sy == ey)
        return x == sx && y == sy;
    ax = sx - cx; ay = cy - sy;
    bx = ex - cx; by = cy - ey;
    px = x - cx; py = cy - y;
    c1 = ax * py - ay * px;
    c2 = px * by - py * bx;
    if (ax * by - ay * bx < 0)
        return c1 >= 0 || c2 >= 0;
    return c1 >= 0 && c2 >= 0;
}

static void lio_plot(int cx, int cy, int rx, int ry, int x, int y,
                     uint8_t colour)
{
    int px, py;
    if (rx >= ry) {
        px = cx + x;
        py = cy + (rx ? y * ry / rx : 0);
    } else {
        px = cx + (ry ? x * rx / ry : 0);
        py = cy + y;
    }
    graphics_lio_pixel(px, py, colour);
}

static uint32_t lio_sqrt(uint32_t n)
{
    uint32_t bit = 1UL << 30, root = 0;
    while (bit > n) bit >>= 2;
    while (bit) {
        if (n >= root + bit) {
            n -= root + bit;
            root = (root >> 1) + bit;
        } else root >>= 1;
        bit >>= 2;
    }
    return root;
}

static void lio_line(int x1, int y1, int x2, int y2, uint8_t colour)
{
    int dx = x2 - x1, dy = y2 - y1;
    int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    int sx = dx < 0 ? -1 : 1, sy = dy < 0 ? -1 : 1;
    int err = ax - ay;
    for (;;) {
        graphics_lio_pixel(x1, y1, colour);
        if (x1 == x2 && y1 == y2) break;
        if (2 * err > -ay) { err -= ay; x1 += sx; }
        if (2 * err < ax) { err += ax; y1 += sy; }
    }
}

void lio_circle_dispatch(struct saved_regs __far *r)
{
    int cx = lio_s16(r, 0), cy = lio_s16(r, 2);
    int rx = lio_s16(r, 4), ry = lio_s16(r, 6);
    uint8_t colour = lio_b8(r, 8), flags = lio_b8(r, 9);
    int sx = lio_s16(r, 10), sy = lio_s16(r, 12);
    int ex = lio_s16(r, 14), ey = lio_s16(r, 16);
    int fill = lio_b8(r, 18), radius, x, y, d;

    if (colour == 0xff) colour = 7;
    if (rx < 0 || ry < 0) {
        r->ax = (uint16_t)((r->ax & 0x00ff) | 0x0600);
        return;
    }

    if (flags & 0x20) {
        int lo = -ry, hi = ry, row;
        if (cy + lo < 0) lo = -cy;
        if (cy + hi > 399) hi = 399 - cy;
        for (row = lo; row <= hi; row++) {
            uint32_t q, yy, rad;
            int extent, col, left, right;
            if (!ry || !rx) continue;
            yy = (uint32_t)(((long)row * 32767L) / ry);
            q = 32767UL * 32767UL - yy * yy;
            rad = lio_sqrt(q);
            extent = (int)(((long)rx * rad) / 32767L);
            left = cx - extent; right = cx + extent;
            if (left < 0) left = 0;
            if (right > 639) right = 639;
            for (col = left; col <= right; col++) {
                if (lio_arc_contains(cx, cy, col, cy + row,
                                     sx, sy, ex, ey, flags))
                    graphics_lio_pixel(col, cy + row, (uint8_t)fill);
            }
        }
    }

    radius = rx > ry ? rx : ry;
    x = radius; y = 0; d = 1 - radius;
    while (x >= y) {
        int px[8], py[8], i;
        px[0]= x; py[0]= y; px[1]= y; py[1]= x;
        px[2]=-y; py[2]= x; px[3]=-x; py[3]= y;
        px[4]=-x; py[4]=-y; px[5]=-y; py[5]=-x;
        px[6]= y; py[6]=-x; px[7]= x; py[7]=-y;
        for (i = 0; i < 8; i++) {
            int wx, wy;
            if (lio_arc_contains(cx, cy, cx + px[i], cy + py[i],
                                 sx, sy, ex, ey, flags)) {
                if (rx == 0 && ry == 0) { wx = cx; wy = cy; }
                else if (rx >= ry) {
                    wx = cx + px[i]; wy = cy + (rx ? py[i] * ry / rx : 0);
                }
                else { wx = cx + px[i] * rx / ry; wy = cy + py[i]; }
                graphics_lio_pixel(wx, wy, colour);
            }
        }
        y++;
        if (d <= 0) d += 2 * y + 1;
        else { x--; d += 2 * (y - x) + 1; }
    }
    if (flags & 2) lio_line(cx, cy, sx, sy, colour);
    if (flags & 8) lio_line(cx, cy, ex, ey, colour);
    r->ax &= 0x00ff;
}

#ifndef __WATCOMC__
__asm__(
    ".text\n"
    ".globl lio_circle_entry\n"
    "lio_circle_entry:\n"
    "  push %ax\n  push %bx\n  push %cx\n  push %dx\n"
    "  push %si\n  push %di\n  push %bp\n  push %ds\n  push %es\n"
    "  mov %sp, %bp\n"
    "  push %ss\n  push %bp\n"
    "  call lio_circle_dispatch\n"
    "  add $4, %sp\n"
    "  pop %es\n  pop %ds\n  pop %bp\n  pop %di\n  pop %si\n"
    "  pop %dx\n  pop %cx\n  pop %bx\n  pop %ax\n"
    "  iret\n"
);
#endif
