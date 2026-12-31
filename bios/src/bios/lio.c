/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Clean graph-LIO services (INT A0h-A8h) using the parameter
 * contracts in spec/basic/graphics-lio.md.
 */
#include <stdint.h>
#include "bios.h"

/* The whole graph-LIO module lives in its own section,
 * placed by build_ow_bios.py in the bank-7 slack between the
 * BASIC cold image and the FD section (the CODE_INT1F /
 * CODE_TAIL placement pattern); the main image is full. */
#ifdef __WATCOMC__
#pragma code_seg("CODE_LIO", "CODE_LIO")
#endif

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

static void lio_pixel(int x, int y, uint8_t colour);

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
    lio_pixel(px, py, colour);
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
        lio_pixel(x1, y1, colour);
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

    if (colour == 0xff) colour = wa_rd8(WA_LIO_FG);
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
                    lio_pixel(col, cy + row, (uint8_t)fill);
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
                lio_pixel(wx, wy, colour);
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

/* ---- graph-LIO session services (INT A0h-A7h) ----
 *
 * Parameter contracts are from spec/basic/graphics-lio.md as
 * evidenced by PC-9800 Technical Data Book BIOS (1992) ch. 6
 * and PC-Techknow 9800 (1983) 4-6: DS names the graph-LIO work
 * area, SS:SP the LIO stack, BX the parameter list at DS:BX.
 * Session state lives in the WA_LIO_* cells; only DS, SS and
 * SP are guaranteed preserved by the genuine services, and the
 * entry stubs preserve the rest except AH (the result code).
 */

void lio_init_state(void)
{
    wa_wr8(WA_LIO_FG, 7);
    wa_wr8(WA_LIO_BG, 0);
    wa_wr8(WA_LIO_BORDER, 0);
    wa_wr8(WA_LIO_PALMODE, 0);
    wa_wr8(WA_LIO_MODE, 0);
    wa_wr8(WA_LIO_SWITCH, 0);
    wa_wr8(WA_LIO_ACTIVE, 0);
    wa_wr8(WA_LIO_DISPLAY, 1);
    wa_wr16(WA_LIO_VX1, 0);
    wa_wr16(WA_LIO_VY1, 0);
    wa_wr16(WA_LIO_VX2, 639);
    wa_wr16(WA_LIO_VY2, 399);
}

static void lio_pixel(int x, int y, uint8_t colour)
{
    if (x < (int)wa_rd16(WA_LIO_VX1) || x > (int)wa_rd16(WA_LIO_VX2) ||
        y < (int)wa_rd16(WA_LIO_VY1) || y > (int)wa_rd16(WA_LIO_VY2))
        return;
    graphics_lio_pixel(x, y, colour);
}

/* Fill a rectangle straight into the three colour planes.
 * Callers guarantee 0 <= x1 <= x2 <= 639, 0 <= y1 <= y2 <= 399. */
static void lio_fill_rect(int x1, int y1, int x2, int y2, uint8_t colour)
{
    int y, plane;
    for (y = y1; y <= y2; y++) {
        for (plane = 0; plane < 3; plane++) {
            uint8_t __far *row = (uint8_t __far *)
                (((uint32_t)(0xA800u + (uint16_t)plane * 0x800u) << 16)
                 | (uint16_t)(y * 80));
            uint8_t v = (uint8_t)(((colour >> plane) & 1) ? 0xFF : 0x00);
            int b1 = x1 >> 3, b2 = x2 >> 3, b;
            uint8_t m1 = (uint8_t)(0xFFu >> (x1 & 7));
            uint8_t m2 = (uint8_t)(0xFFu << (7 - (x2 & 7)));
            if (b1 == b2) {
                uint8_t m = (uint8_t)(m1 & m2);
                row[b1] = (uint8_t)((row[b1] & (uint8_t)~m) | (v & m));
            } else {
                row[b1] = (uint8_t)((row[b1] & (uint8_t)~m1) | (v & m1));
                for (b = b1 + 1; b < b2; b++) row[b] = v;
                row[b2] = (uint8_t)((row[b2] & (uint8_t)~m2) | (v & m2));
            }
        }
    }
}

static void lio_set_ah(struct saved_regs __far *r, uint8_t v)
{
    r->ax = (uint16_t)((r->ax & 0x00FFu) | ((uint16_t)v << 8));
}

/* GINIT (INT A0h): no parameter list.  Reset the session to
 * the documented defaults: colour graphics, active page 0,
 * display page 1, palette mode 0 with the identity palette
 * map, foreground 7, background 0, border 0, the active
 * screen cleared to the background palette. */
void lio_init_dispatch(struct saved_regs __far *r)
{
    lio_init_state();
    outb(0x6A, 0x00);   /* digital palette (palette mode 0) */
    outb(0xA8, 0x37);   /* identity palette map: the register */
    outb(0xAA, 0x15);   /* values the identity state publishes */
    outb(0xAC, 0x26);
    outb(0xAE, 0x04);
    outb(0x6C, 0x00);   /* border colour code 0 */
    lio_fill_rect(0, 0, 639, 399, 0);
    lio_set_ah(r, 0);
}

/* GVIEW (INT A2h): +0 X1, +2 Y1, +4 X2, +6 Y2 (signed words),
 * +8 viewport fill palette (FFh: none), +9 frame palette
 * (FFh: none).  X1 < X2 and Y1 < Y2 must hold inside the
 * active screen; an invalid call returns AH=05h and changes
 * nothing. */
void lio_view_dispatch(struct saved_regs __far *r)
{
    int x1 = lio_s16(r, 0), y1 = lio_s16(r, 2);
    int x2 = lio_s16(r, 4), y2 = lio_s16(r, 6);
    uint8_t fill = lio_b8(r, 8), frame = lio_b8(r, 9);
    int x, y;

    if (x1 < 0 || y1 < 0 || x2 > 639 || y2 > 399 ||
        x1 >= x2 || y1 >= y2) {
        lio_set_ah(r, 0x05);
        return;
    }
    wa_wr16(WA_LIO_VX1, (uint16_t)x1);
    wa_wr16(WA_LIO_VY1, (uint16_t)y1);
    wa_wr16(WA_LIO_VX2, (uint16_t)x2);
    wa_wr16(WA_LIO_VY2, (uint16_t)y2);
    if (fill != 0xFF)
        lio_fill_rect(x1, y1, x2, y2, fill);
    if (frame != 0xFF) {
        for (x = x1; x <= x2; x++) {
            graphics_lio_pixel(x, y1, frame);
            graphics_lio_pixel(x, y2, frame);
        }
        for (y = y1 + 1; y < y2; y++) {
            graphics_lio_pixel(x1, y, frame);
            graphics_lio_pixel(x2, y, frame);
        }
    }
    lio_set_ah(r, 0);
}

/* GCOLOR1 (INT A3h): +0 unused (the COLOR function-code slot),
 * +1 background palette, +2 border colour code, +3 foreground
 * palette, +5 palette mode (TDB ch. 6 offset); FFh leaves a
 * field unchanged. */
void lio_color1_dispatch(struct saved_regs __far *r)
{
    uint8_t bg = lio_b8(r, 1), border = lio_b8(r, 2);
    uint8_t fg = lio_b8(r, 3), pm = lio_b8(r, 5);

    if (bg != 0xFF) wa_wr8(WA_LIO_BG, (uint8_t)(bg & 0x0F));
    if (fg != 0xFF) wa_wr8(WA_LIO_FG, (uint8_t)(fg & 0x0F));
    if (border != 0xFF) {
        wa_wr8(WA_LIO_BORDER, (uint8_t)(border & 0x0F));
        outb(0x6C, (uint8_t)((border & 0x0F) << 4));
    }
    if (pm <= 2) {
        wa_wr8(WA_LIO_PALMODE, pm);
        outb(0x6A, pm ? 0x01 : 0x00);  /* analog palette for modes 1/2 */
    }
    lio_set_ah(r, 0);
}

/* GCOLOR2 (INT A4h): define the display colour of one palette
 * number.  Palette mode 0 uses the original layout (+0 number,
 * +1 colour code byte) and updates the digital palette
 * register nibble (AE: 0/4, AA: 1/5, AC: 2/6, A8: 3/7; the
 * lower palette of a pair takes the high nibble).  Modes 1/2
 * use the TDB layout (+0 number, +2 colour code word,
 * 0x0GRB) and program the analog palette registers. */
void lio_color2_dispatch(struct saved_regs __far *r)
{
    static const uint8_t reg_port[4] = { 0xAE, 0xAA, 0xAC, 0xA8 };
    uint8_t num = lio_b8(r, 0);
    uint8_t pm = wa_rd8(WA_LIO_PALMODE);

    if (pm == 0) {
        uint8_t port, v;
        if (num > 7) { lio_set_ah(r, 0); return; }
        port = reg_port[num & 3];
        v = inb(port);
        if (num & 4)
            v = (uint8_t)((v & 0xF0) | (lio_b8(r, 1) & 0x07));
        else
            v = (uint8_t)((v & 0x0F) | ((lio_b8(r, 1) & 0x07) << 4));
        outb(port, v);
    } else {
        uint16_t code;
        if (num > (pm == 2 ? 15 : 7)) { lio_set_ah(r, 0); return; }
        code = lio_w16(r, 2);
        outb(0xA8, num);
        outb(0xAC, (uint8_t)((code >> 4) & 0x0F));  /* R */
        outb(0xAA, (uint8_t)((code >> 8) & 0x0F));  /* G */
        outb(0xAE, (uint8_t)(code & 0x0F));         /* B */
    }
    lio_set_ah(r, 0);
}

/* GCLS (INT A5h): no parameter list.  Fill the viewport with
 * the background palette (the CLS 2 equivalent). */
void lio_cls_dispatch(struct saved_regs __far *r)
{
    lio_fill_rect((int)wa_rd16(WA_LIO_VX1), (int)wa_rd16(WA_LIO_VY1),
                  (int)wa_rd16(WA_LIO_VX2), (int)wa_rd16(WA_LIO_VY2),
                  wa_rd8(WA_LIO_BG));
    lio_set_ah(r, 0);
}

/* GPSET (INT A6h): AH on entry selects the omitted-colour
 * default (1: foreground, PSET; 2: background, PRESET).
 * +0 X, +2 Y (signed words), +4 palette (FFh: the AH default). */
void lio_pset_dispatch(struct saved_regs __far *r)
{
    uint8_t mode = (uint8_t)(r->ax >> 8);
    uint8_t colour = lio_b8(r, 4);

    if (colour == 0xFF)
        colour = (mode == 2) ? wa_rd8(WA_LIO_BG) : wa_rd8(WA_LIO_FG);
    lio_pixel(lio_s16(r, 0), lio_s16(r, 2), colour);
    lio_set_ah(r, 0);
}

/* GLINE (INT A7h): +0 X1, +2 Y1, +4 X2, +6 Y2 (signed words),
 * +8 palette (FFh: foreground), +9 draw code (0 line, 1 box
 * outline, 2 box fill), +0A line-style switch (0: solid),
 * +0B/+0C line style Lo/Hi (the pattern's first dot is its
 * most significant bit). */
static void lio_line_styled(int x1, int y1, int x2, int y2,
                            uint8_t colour, uint16_t pattern)
{
    int dx = x2 - x1, dy = y2 - y1;
    int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    int sx = dx < 0 ? -1 : 1, sy = dy < 0 ? -1 : 1;
    int err = ax - ay, i = 0;
    for (;;) {
        if ((pattern >> (15 - (i & 15))) & 1)
            lio_pixel(x1, y1, colour);
        i++;
        if (x1 == x2 && y1 == y2) break;
        if (2 * err > -ay) { err -= ay; x1 += sx; }
        if (2 * err < ax) { err += ax; y1 += sy; }
    }
}

void lio_line_dispatch(struct saved_regs __far *r)
{
    int x1 = lio_s16(r, 0), y1 = lio_s16(r, 2);
    int x2 = lio_s16(r, 4), y2 = lio_s16(r, 6);
    uint8_t colour = lio_b8(r, 8), code = lio_b8(r, 9);
    uint16_t pattern = 0xFFFF;

    if (colour == 0xFF) colour = wa_rd8(WA_LIO_FG);
    if (code > 2) {
        lio_set_ah(r, 0x05);
        return;
    }
    if (lio_b8(r, 10))
        pattern = (uint16_t)(lio_b8(r, 11) | ((uint16_t)lio_b8(r, 12) << 8));
    if (code == 0) {
        lio_line_styled(x1, y1, x2, y2, colour, pattern);
    } else {
        int t;
        if (x1 > x2) { t = x1; x1 = x2; x2 = t; }
        if (y1 > y2) { t = y1; y1 = y2; y2 = t; }
        if (code == 2) {
            int vx1 = (int)wa_rd16(WA_LIO_VX1), vy1 = (int)wa_rd16(WA_LIO_VY1);
            int vx2 = (int)wa_rd16(WA_LIO_VX2), vy2 = (int)wa_rd16(WA_LIO_VY2);
            if (x1 < vx1) x1 = vx1;
            if (y1 < vy1) y1 = vy1;
            if (x2 > vx2) x2 = vx2;
            if (y2 > vy2) y2 = vy2;
            if (x1 <= x2 && y1 <= y2)
                lio_fill_rect(x1, y1, x2, y2, colour);
        } else {
            lio_line_styled(x1, y1, x2, y1, colour, pattern);
            lio_line_styled(x2, y1, x2, y2, colour, pattern);
            lio_line_styled(x2, y2, x1, y2, colour, pattern);
            lio_line_styled(x1, y2, x1, y1, colour, pattern);
        }
    }
    lio_set_ah(r, 0);
}

/* GPUT2 (INT ADh): draw an ANK or kanji glyph onto the graphics
 * screen through the CGROM port window (A1h/A3h/A5h/A9h).
 * Parameter block (DS:BX):
 *   +0 word X, +2 word Y, +4 word char code (00xx=ANK 8x16,
 *   01xx=ANK 8x8, >=2121=JIS 16x16), +6 byte mode (0=PSET,
 *   1=PRESET, 2=OR), +7 byte color switch (nonzero uses +8 bg,
 *   +9 fg), +8 byte bg, +9 byte fg. */
static uint8_t lio_cg_read(uint8_t hi, uint8_t lo, uint8_t line, int right)
{
    outb(0xA1, hi);
    outb(0xA3, lo);
    outb(0xA5, (uint8_t)((line & 0x1Fu) | (right ? 0x00u : 0x20u)));
    return inb(0xA9);
}

static void lio_plot_row(int x, int y, uint8_t pat, uint8_t mode,
                         uint8_t fg, uint8_t bg)
{
    int bit;
    for (bit = 0; bit < 8; bit++) {
        int on = (pat >> (7 - bit)) & 1;
        if (mode == 2) {
            if (on) lio_pixel(x + bit, y, fg);
        } else {
            lio_pixel(x + bit, y, (on ^ (mode == 1)) ? fg : bg);
        }
    }
}

void lio_gput2_dispatch(struct saved_regs __far *r)
{
    int x = (int)(int16_t)lio_w16(r, 0);
    int y = (int)(int16_t)lio_w16(r, 2);
    uint16_t code = lio_w16(r, 4);
    uint8_t mode = lio_b8(r, 6);
    uint8_t csw = lio_b8(r, 7);
    uint8_t bg = csw ? lio_b8(r, 8) : wa_rd8(WA_LIO_BG);
    uint8_t fg = csw ? lio_b8(r, 9) : wa_rd8(WA_LIO_FG);
    uint8_t hi = (uint8_t)(code >> 8);
    uint8_t lo = (uint8_t)(code & 0xFFu);
    int row;

    if (hi <= 0x01u) {
        int h = hi ? 8 : 16;
        outb(0x68, 0x0B);
        for (row = 0; row < h; row++) {
            uint8_t pat = hi
                ? (uint8_t)(lio_cg_read(0, lo, (uint8_t)(row * 2), 0) |
                            lio_cg_read(0, lo, (uint8_t)(row * 2 + 1), 0))
                : lio_cg_read(0, lo, (uint8_t)row, 0);
            lio_plot_row(x, y + row, pat, mode, fg, bg);
        }
        outb(0x68, 0x0A);
    } else if (code >= 0x2121u) {
        uint8_t chi = (uint8_t)(hi - 0x20u);
        for (row = 0; row < 16; row++) {
            lio_plot_row(x, y + row,
                         lio_cg_read(lo, chi, (uint8_t)row, 0), mode, fg, bg);
            lio_plot_row(x + 8, y + row,
                         lio_cg_read(lo, chi, (uint8_t)row, 1), mode, fg, bg);
        }
    }
    lio_set_ah(r, 0);
}

static uint8_t lio_get_pixel(int x, int y)
{
    uint8_t c = 0, mask = (uint8_t)(0x80u >> (x & 7));
    uint16_t off = (uint16_t)(y * 80 + (x >> 3));
    uint8_t p;
    for (p = 0; p < 3; p++) {
        uint8_t __far *q = (uint8_t __far *)
            (((uint32_t)(0xA800u + (uint16_t)p * 0x800u) << 16) | off);
        if (*q & mask) c |= (uint8_t)(1u << p);
    }
    return c;
}

static int lio_in_vp(int x, int y)
{
    return x >= (int)wa_rd16(WA_LIO_VX1) && x <= (int)wa_rd16(WA_LIO_VX2) &&
           y >= (int)wa_rd16(WA_LIO_VY1) && y <= (int)wa_rd16(WA_LIO_VY2);
}

#ifdef __WATCOMC__
#pragma code_seg("CODE_HI", "CODE_HI")
#endif

/* GPOINT2 (INT AFh): +0 X, +2 Y -> AL=palette 0..7 (FFh if clipped), AH=0. */
void lio_gpoint2_dispatch(struct saved_regs __far *r)
{
    int x = lio_s16(r, 0), y = lio_s16(r, 2);
    r->ax = lio_in_vp(x, y) ? lio_get_pixel(x, y) : 0xFFu;
}

/* GPAINT1 (INT A9h): +0 X, +2 Y, +4 fill (FFh=fg), +5 border (FFh=fg).
 * Bounded iterative fill inside viewport. */
void lio_paint1_dispatch(struct saved_regs __far *r)
{
    int sx = lio_s16(r, 0), sy = lio_s16(r, 2);
    uint8_t fill = lio_b8(r, 4), border = lio_b8(r, 5);
    int qx[32], qy[32], sp = 1;
    if (fill == 0xFFu) fill = wa_rd8(WA_LIO_FG);
    if (border == 0xFFu) border = wa_rd8(WA_LIO_FG);
    if (!lio_in_vp(sx, sy)) { lio_set_ah(r, 0); return; }
    qx[0] = sx; qy[0] = sy;
    while (sp > 0) {
        int x = qx[--sp], y = qy[sp], c, d;
        c = lio_get_pixel(x, y);
        if (c == border || c == fill) continue;
        graphics_lio_pixel(x, y, fill);
        for (d = -1; d <= 1; d += 2) {
            if (sp < 32 && lio_in_vp(x + d, y)) { qx[sp] = x + d; qy[sp++] = y; }
            if (sp < 32 && lio_in_vp(x, y + d)) { qx[sp] = x; qy[sp++] = y + d; }
        }
    }
    lio_set_ah(r, 0);
}

/* GPAINT2 (INT AAh): tile-pointer layout is UNVERIFIED; return AH=00h. */
void lio_paint2_dispatch(struct saved_regs __far *r)
{
    lio_set_ah(r, 0);
}

/* GGET (INT ABh) / GPUT1 (INT ACh): far-buffer layout is UNVERIFIED. */
void lio_gget_dispatch(struct saved_regs __far *r)
{
    int x1 = lio_s16(r, 0), y1 = lio_s16(r, 2);
    int x2 = lio_s16(r, 4), y2 = lio_s16(r, 6);
    lio_set_ah(r, (x1 < 0 || y1 < 0 || x2 > 639 || y2 > 399 ||
                   x1 > x2 || y1 > y2) ? 0x05 : 0);
}

void lio_gput1_dispatch(struct saved_regs __far *r)
{
    int x = lio_s16(r, 0), y = lio_s16(r, 2);
    lio_set_ah(r, (x < 0 || y < 0 || x > 639 || y > 399) ? 0x05 : 0);
}

#ifdef __WATCOMC__
#pragma code_seg("CODE_LIO", "CODE_LIO")
#endif

/* GROLL (INT AEh): +0 signed dy (vertical scroll in pixels). */
void lio_groll_dispatch(struct saved_regs __far *r)
{
    int dy = lio_s16(r, 0);
    int y, b, step, start, end;
    int vy1 = (int)wa_rd16(WA_LIO_VY1), vy2 = (int)wa_rd16(WA_LIO_VY2);
    int b1 = (int)wa_rd16(WA_LIO_VX1) >> 3;
    int b2 = (int)wa_rd16(WA_LIO_VX2) >> 3;
    uint8_t bg = wa_rd8(WA_LIO_BG), p;
    if (!dy) { lio_set_ah(r, 0); return; }
    if (dy > 0) { start = vy1; end = vy2 + 1; step = 1; }
    else { start = vy2; end = vy1 - 1; step = -1; }
    for (y = start; y != end; y += step) {
        int sy = y + dy;
        for (p = 0; p < 3; p++) {
            uint32_t seg = (uint32_t)(0xA800u + (uint16_t)p * 0x800u) << 16;
            uint8_t __far *dst = (uint8_t __far *)(seg | (uint16_t)(y * 80));
            uint8_t __far *src = (uint8_t __far *)(seg | (uint16_t)(sy * 80));
            uint8_t fill = (uint8_t)(((bg >> p) & 1) ? 0xFFu : 0);
            for (b = b1; b <= b2; b++)
                dst[b] = (sy >= vy1 && sy <= vy2) ? src[b] : fill;
        }
    }
    lio_set_ah(r, 0);
}

#ifdef __WATCOMC__
#pragma code_seg()
#endif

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
__asm__(
    ".text\n"
    ".globl lio_init_entry\n"
    "lio_init_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_init_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

__asm__(
    ".text\n"
    ".globl lio_view_entry\n"
    "lio_view_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_view_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

__asm__(
    ".text\n"
    ".globl lio_color1_entry\n"
    "lio_color1_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_color1_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

__asm__(
    ".text\n"
    ".globl lio_color2_entry\n"
    "lio_color2_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_color2_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

__asm__(
    ".text\n"
    ".globl lio_cls_entry\n"
    "lio_cls_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_cls_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

__asm__(
    ".text\n"
    ".globl lio_pset_entry\n"
    "lio_pset_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_pset_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

__asm__(
    ".text\n"
    ".globl lio_line_entry\n"
    "lio_line_entry:\n"
    "push %ax\n\tpush %bx\n\tpush %cx\n\tpush %dx\n"
    "\tpush %si\n\tpush %di\n\tpush %bp\n\tpush %ds\n\tpush %es\n"
    "\tmov %sp, %bp\n"
    "\tpush %ss\n\tpush %bp\n"
    "\tcall lio_line_dispatch\n"
    "\tadd $4, %sp\n"
    "\tpop %es\n\tpop %ds\n\tpop %bp\n\tpop %di\n"
    "\tpop %si\n\tpop %dx\n\tpop %cx\n\tpop %bx\n\tpop %ax\n"
    "\tiret\n"
);

#endif
