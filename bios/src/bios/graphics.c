/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * graphics.c -- INT 18h graphics (LIO) set AH=40h-4Ah
 * (spec/bios/spec-18-40.md .. spec-18-4a.md; the UCW layout
 * is tabulated in spec/bios/bios-functions.md).
 *
 * The drawing functions compute their pixel sets CPU-side
 * into the graphics plane windows (A8000h / B0000h /
 * B8000h), the guest-visible model the reference HLE
 * handler implements: the contract is the VRAM contents,
 * the work area and the registers, not the GDC command
 * stream (spec/bios/minimal-boot.md section 11).  AH=4Dh,
 * the PC-9821-generation PEGC 256-colour switch, IS
 * implemented in the dispatch below (spec-18-4d.md); the
 * codes outside the genuine provided set {40h-4Ah, 4Dh}
 * (4Bh / 4Ch / 4Eh and up) fall through unclaimed, matching
 * the genuine bare-return behaviour (spec-18-4a.md).
 *
 * Every handler preserves all registers (the documented
 * return convention for the set): handlers read the saved
 * frame and never write it.
 */

#include <stdint.h>
#include "bios.h"

/* ---- UCW field offsets (spec/bios/bios-functions.md) ---- */
#define U_GBON_PTN 0x00
#define U_GBBCC    0x01
#define U_GBDOTM   0x02
#define U_GBDSP    0x03
#define U_GBCPC    0x04
#define U_GBSX1    0x08
#define U_GBSY1    0x0A
#define U_GBLNG1   0x0C
#define U_GBWDPA   0x0E
#define U_GBRBUF1  0x10
#define U_GBSX2    0x16
#define U_GBSY2    0x18
#define U_GBMDOT   0x1A
#define U_GBCIR    0x1C
#define U_GBLNG2   0x1E
#define U_GBDOTI   0x20
#define U_GBDTYP   0x28

/* ---- ports ---- */
#define P_G_PARAM  0xA0   /* graphics GDC parameter */
#define P_G_CMD    0xA2   /* graphics GDC command */
#define P_G_BANK   0xA4   /* display VRAM bank */
#define P_MODE1    0x68   /* mode flip-flops (bit-addressed) */
#define P_MODE2    0x6A
#define P_BORDER   0x6C   /* border colour */

/* ---- caller-memory accessors (the frame's DS / ES) ---- */

static uint8_t ucw8(struct saved_regs __far *r, uint16_t off)
{
    uint8_t __far *p = (uint8_t __far *)
        (((uint32_t)r->ds << 16) | (uint16_t)(r->bx + off));
    return *p;
}

static uint16_t ucw16(struct saved_regs __far *r, uint16_t off)
{
    uint16_t __far *p = (uint16_t __far *)
        (((uint32_t)r->ds << 16) | (uint16_t)(r->bx + off));
    return *p;
}

static uint8_t ds_rd8(struct saved_regs __far *r, uint16_t off)
{
    uint8_t __far *p = (uint8_t __far *)
        (((uint32_t)r->ds << 16) | off);
    return *p;
}

static void es_wr8(struct saved_regs __far *r, uint16_t off, uint8_t v)
{
    uint8_t __far *p = (uint8_t __far *)
        (((uint32_t)r->es << 16) | off);
    *p = v;
}

/* ---- the pixel engine ---- */

/* One dot application, with the reference clip: y > 409 is
 * out, y == 409 draws only for x < 384, x >= 640 is out
 * (negative coordinates clip through the unsigned tests). */
static void gfx_pset(uint8_t plane, int x, int y, uint8_t ope, int bit)
{
    uint8_t __far *p;
    uint8_t mask;

    if ((unsigned)y > 409u)
        return;
    if (y == 409 && (unsigned)x >= 384u)
        return;
    if ((unsigned)x >= 640u)
        return;
    p = (uint8_t __far *)
        (((uint32_t)(0xA800u + (uint16_t)plane * 0x800u) << 16)
         | (uint16_t)(y * 80 + (x >> 3)));
    mask = (uint8_t)(0x80u >> (x & 7));
    switch (ope & 3) {
    case 0:     /* REPLACE: write the pattern bit */
        if (bit)
            *p = (uint8_t)(*p | mask);
        else
            *p = (uint8_t)(*p & (uint8_t)~mask);
        break;
    case 1:     /* COMPLEMENT */
        if (bit)
            *p = (uint8_t)(*p ^ mask);
        break;
    case 2:     /* CLEAR */
        if (bit)
            *p = (uint8_t)(*p & (uint8_t)~mask);
        break;
    default:    /* SET */
        if (bit)
            *p = (uint8_t)(*p | mask);
        break;
    }
}

/* Graph LIO drawing uses the BIOS pixel engine as its hardware backend. */
void graphics_lio_pixel(int x, int y, uint8_t colour)
{
    uint8_t plane;
    for (plane = 0; plane < 3; plane++)
        gfx_pset(plane, x, y, 0, (colour >> plane) & 1);
}

static int gfx_peek(uint8_t plane, int x, int y)
{
    uint8_t __far *p;

    if ((unsigned)y > 409u)
        return 0;
    if (y == 409 && (unsigned)x >= 384u)
        return 0;
    if ((unsigned)x >= 640u)
        return 0;
    p = (uint8_t __far *)
        (((uint32_t)(0xA800u + (uint16_t)plane * 0x800u) << 16)
         | (uint16_t)(y * 80 + (x >> 3)));
    return (*p >> (7 - (x & 7))) & 1;
}

/* The (plane, operation) targets of a drawing call, from CH
 * and the UCW: CH bits 5:4 == 3 selects the three planes
 * with per-plane SET/CLEAR from GBON_PTN; otherwise the
 * single plane of CH bits 5:4 with GBDOTM's operation. */
struct gfx_tgt {
    uint8_t plane;
    uint8_t ope;
};

static int gfx_targets(struct saved_regs __far *r, uint8_t ch,
                       struct gfx_tgt *tg)
{
    if ((ch & 0x30) == 0x30) {
        uint8_t on = ucw8(r, U_GBON_PTN);
        int i;
        for (i = 0; i < 3; i++) {
            tg[i].plane = (uint8_t)i;
            tg[i].ope = (uint8_t)(((on >> i) & 1) ? 3 : 2);
        }
        return 3;
    }
    tg[0].plane = (uint8_t)((ch >> 4) & 3);
    tg[0].ope = (uint8_t)(ucw8(r, U_GBDOTM) & 3);
    return 1;
}

static uint16_t gfx_yoff(uint8_t ch)
{
    return ((ch & 0xC0) == 0x40) ? 200 : 0;
}

/* PRXDUPD bits 1:0 record the last plane's operation. */
static void gfx_set_lastop(uint8_t ope)
{
    wa_wr8(WA_PRXDUPD,
           (uint8_t)((wa_rd8(WA_PRXDUPD) & 0xFC) | (ope & 3)));
}

/* The 16-bit line pattern as a rotate register: consumption
 * is GBDOTI[1] MSB-first, then GBDOTI[0] MSB-first, then
 * repeating - the reference stores the bit-reversed bytes
 * and consumes LSB-first, which is the same order. */
struct gfx_pat {
    uint16_t w;
};

static uint8_t gfx_rev8(uint8_t v)
{
    uint8_t r = 0;
    int i;
    for (i = 0; i < 8; i++) {
        r = (uint8_t)((r << 1) | (v & 1));
        v = (uint8_t)(v >> 1);
    }
    return r;
}

static void gfx_pat_init(struct gfx_pat *p, uint8_t b0, uint8_t b1)
{
    p->w = (uint16_t)(((uint16_t)gfx_rev8(b0) << 8) | gfx_rev8(b1));
}

static int gfx_pat_next(struct gfx_pat *p)
{
    int b = p->w & 1;
    p->w = (uint16_t)((p->w >> 1) | ((uint16_t)b << 15));
    return b;
}

/* ---- figures (AH=47h / 48h shared routine) ---- */

static void gfx_draw_line(uint8_t plane, uint8_t ope,
                          struct gfx_pat *pat,
                          int x1, int y1, int x2, int y2)
{
    int dx = x2 - x1, dy = y2 - y1;
    int adx = dx < 0 ? -dx : dx, ady = dy < 0 ? -dy : dy;
    int dir, dc, d1, i;

    if (dx == 0) {
        dir = (y1 <= y2) ? 7 : 3;
    } else {
        dir = 0;
        if (dx > 0) {
            if (y1 >= y2)
                dir += 2;
        } else {
            dir += 4;
            if (y1 <= y2)
                dir += 2;
        }
        if ((dir & 2) ? (adx <= ady) : (adx >= ady))
            dir += 1;
    }
    if (!((dir + 1) & 2)) {
        int t = adx;
        adx = ady;
        ady = t;
    }
    dc = adx;
    d1 = 2 * ady;
    if (dc == 0) {
        gfx_pset(plane, x1, y1, ope, gfx_pat_next(pat));
        return;
    }
    for (i = 0; i <= dc; i++) {
        int step = (int)(((uint32_t)d1 * (uint32_t)i
                          / (uint32_t)dc + 1) >> 1);
        int x = x1, y = y1;
        switch (dir) {
        case 0:  x += step; y += i;    break;
        case 1:  x += i;    y += step; break;
        case 2:  x += i;    y -= step; break;
        case 3:  x += step; y -= i;    break;
        case 4:  x -= step; y -= i;    break;
        case 5:  x -= i;    y -= step; break;
        case 6:  x -= i;    y += step; break;
        default: x -= step; y += i;    break;
        }
        gfx_pset(plane, x, y, ope, gfx_pat_next(pat));
    }
}

/* Direction pairs (first step, second step) by GBDSP,
 * computed rather than tabulated: the ROM is not reached
 * through DS at handler time, so module tables need the
 * image segment (the gfx_area tables below) or code. */
static void gfx_dir_step(int dir, int *s1x, int *s1y, int *s2x, int *s2y)
{
    switch (dir & 7) {
    case 0:  *s1x = 0;  *s1y = 1;  *s2x = 1;  *s2y = 0;  break;
    case 1:  *s1x = 1;  *s1y = 1;  *s2x = 1;  *s2y = -1; break;
    case 2:  *s1x = 1;  *s1y = 0;  *s2x = 0;  *s2y = -1; break;
    case 3:  *s1x = 1;  *s1y = -1; *s2x = -1; *s2y = -1; break;
    case 4:  *s1x = 0;  *s1y = -1; *s2x = -1; *s2y = 0;  break;
    case 5:  *s1x = -1; *s1y = -1; *s2x = -1; *s2y = 1;  break;
    case 6:  *s1x = -1; *s1y = 0;  *s2x = 0;  *s2y = 1;  break;
    default: *s1x = -1; *s1y = 1;  *s2x = 1;  *s2y = 1;  break;
    }
}

static void gfx_draw_rect(uint8_t plane, uint8_t ope,
                          struct gfx_pat *pat, int x, int y,
                          uint16_t d, uint16_t d2, uint8_t dsp)
{
    int s1x, s1y, s2x, s2y;
    uint16_t i;

    gfx_dir_step(dsp, &s1x, &s1y, &s2x, &s2y);
    d = (uint16_t)(d & 0x3FFF);
    d2 = (uint16_t)(d2 & 0x3FFF);
    for (i = 0; i < d; i++) {
        gfx_pset(plane, x, y, ope, gfx_pat_next(pat));
        x += s1x;
        y += s1y;
    }
    for (i = 0; i < d2; i++) {
        gfx_pset(plane, x, y, ope, gfx_pat_next(pat));
        x += s2x;
        y += s2y;
    }
    for (i = 0; i < d; i++) {
        gfx_pset(plane, x, y, ope, gfx_pat_next(pat));
        x -= s1x;
        y -= s1y;
    }
    for (i = 0; i < d2; i++) {
        gfx_pset(plane, x, y, ope, gfx_pat_next(pat));
        x -= s2x;
        y -= s2y;
    }
}

/* The arc table entry rt[k] = 32768 * (1 - sqrt(1 -
 * (k / (4096 * sqrt(2)))^2)), evaluated in integers as
 * 32768 - ceil(sqrt(2^30 - 32 k^2)) (spec-18-48.md). */
static uint32_t gfx_isqrt(uint32_t n)
{
    uint32_t r = 0, bit = (uint32_t)1 << 30;

    while (bit) {
        if (n >= r + bit) {
            n -= r + bit;
            r = (r >> 1) + bit;
        } else {
            r >>= 1;
        }
        bit >>= 2;
    }
    return r;
}

static uint16_t gfx_rt(uint16_t k)
{
    uint32_t n = ((uint32_t)1 << 30) - 32u * (uint32_t)k * (uint32_t)k;
    uint32_t s = gfx_isqrt(n);

    if (s * s < n)
        s++;
    return (uint16_t)(32768u - s);
}

static void gfx_draw_arc(uint8_t plane, uint8_t ope,
                         struct gfx_pat *pat, int x, int y,
                         uint16_t lng1, uint16_t cir,
                         uint16_t mdot, uint8_t dsp)
{
    uint32_t r = (uint16_t)(cir - 1) & 0x3FFF;
    uint32_t m = (r * 10000u + 14141u) / 14142u;
    uint32_t i, t;

    if (m == 0) {
        gfx_pset(plane, x, y, ope, gfx_pat_next(pat));
        return;
    }
    i = mdot & 0x3FFF;
    t = lng1 & 0x3FFF;
    if (t > m)
        t = m;
    for (; i <= t; i++) {
        uint32_t s = ((uint32_t)gfx_rt((uint16_t)((i << 12) / m)) * r
                      + (1u << 14)) >> 15;
        int px = x, py = y;
        switch (dsp & 7) {
        case 0:  px += (int)s; py += (int)i; break;
        case 1:  px += (int)i; py += (int)s; break;
        case 2:  px += (int)i; py -= (int)s; break;
        case 3:  px += (int)s; py -= (int)i; break;
        case 4:  px -= (int)s; py -= (int)i; break;
        case 5:  px -= (int)i; py -= (int)s; break;
        case 6:  px -= (int)i; py += (int)s; break;
        default: px -= (int)s; py += (int)i; break;
        }
        gfx_pset(plane, px, py, ope, gfx_pat_next(pat));
    }
}

static void gfx_vect(struct saved_regs __far *r, uint8_t ch)
{
    uint8_t typ = ucw8(r, U_GBDTYP);
    uint8_t dsp = ucw8(r, U_GBDSP);
    uint16_t yoff = gfx_yoff(ch);
    int x1 = ucw16(r, U_GBSX1);
    int y1 = ucw16(r, U_GBSY1) + yoff;
    struct gfx_tgt tg[3];
    int n = gfx_targets(r, ch, tg), t;

    /* PRXGLS takes the pattern word, UCW order. */
    wa_wr8(WA_PRXGLS, ucw8(r, U_GBDOTI));
    wa_wr8(WA_PRXGLS + 1, ucw8(r, U_GBDOTI + 1));

    for (t = 0; t < n; t++) {
        struct gfx_pat pat;
        gfx_pat_init(&pat, ucw8(r, U_GBDOTI), ucw8(r, U_GBDOTI + 1));
        if (typ == 0x01) {
            gfx_draw_line(tg[t].plane, tg[t].ope, &pat, x1, y1,
                          ucw16(r, U_GBSX2), ucw16(r, U_GBSY2) + yoff);
        } else if (typ <= 0x02) {
            int dx = (int)ucw16(r, U_GBSX2) - (int)ucw16(r, U_GBSX1);
            int dy = (int)ucw16(r, U_GBSY2) - (int)ucw16(r, U_GBSY1);
            uint16_t adx = (uint16_t)(dx < 0 ? -dx : dx);
            uint16_t ady = (uint16_t)(dy < 0 ? -dy : dy);
            uint16_t d, d2;
            switch (dsp & 3) {
            case 0:
                d = ady;
                d2 = adx;
                break;
            case 1:
                d2 = (uint16_t)((uint16_t)(adx + ady) >> 1);
                d = (uint16_t)(((uint16_t)(adx - ady) >> 1) & 0x3FFF);
                break;
            case 2:
                d = adx;
                d2 = ady;
                break;
            default:
                d2 = (uint16_t)((uint16_t)(adx + ady) >> 1);
                d = (uint16_t)(((uint16_t)(ady - adx) >> 1) & 0x3FFF);
                break;
            }
            gfx_draw_rect(tg[t].plane, tg[t].ope, &pat, x1, y1,
                          d, d2, dsp);
        } else {
            uint16_t mdot = (typ == 0x04) ? ucw16(r, U_GBMDOT) : 0;
            gfx_draw_arc(tg[t].plane, tg[t].ope, &pat, x1, y1,
                         ucw16(r, U_GBLNG1), ucw16(r, U_GBCIR),
                         mdot, dsp);
        }
    }
    gfx_set_lastop(tg[n - 1].ope);
}

/* ---- AH=49h graphic character ---- */

static void gfx_text(struct saved_regs __far *r, uint8_t ch)
{
    uint8_t dsp = ucw8(r, U_GBDSP);
    int dir = dsp & 7;
    int x = ucw16(r, U_GBSX1);
    int y = ucw16(r, U_GBSY1) + gfx_yoff(ch);
    uint16_t lng1 = ucw16(r, U_GBLNG1);
    uint16_t lng2 = ucw16(r, U_GBLNG2);
    uint32_t sx, sy;
    uint8_t pat[8];
    struct gfx_tgt tg[3];
    int n = gfx_targets(r, ch, tg), t, i;

    for (i = 0; i < 8; i++) {
        pat[i] = ucw8(r, U_GBDOTI + i);
        wa_wr8(WA_PRXGLS + i, pat[i]);
    }
    if (lng1) {
        sy = (uint32_t)((uint16_t)(lng2 - 1) & 0x3FFF) + 1;
        sx = (uint32_t)((uint16_t)(lng1 - 1) & 0x3FFF) + 1;
    } else {
        /* The plain form: 8 rows by 7 dots in the reference
         * handler (spec-18-49.md). */
        sy = 8;
        sx = 7;
    }
    if (sx >= 768)
        sx = 768;
    if (sy >= 768)
        sy = 768;

    for (t = 0; t < n; t++) {
        int s1x, s1y, s2x, s2y;
        int ox = x, oy = y;
        uint32_t row;
        gfx_dir_step(dir, &s1x, &s1y, &s2x, &s2y);
        for (row = 0; row < sy; row++) {
            uint8_t pb = pat[7 - (row & 7)];
            int cx = ox, cy = oy;
            uint32_t j;
            for (j = 0; j < sx; j++) {
                if ((pb >> (7 - (j & 7))) & 1)
                    gfx_pset(tg[t].plane, cx, cy, tg[t].ope, 1);
                cx += s1x;
                cy += s1y;
            }
            ox += s2x;
            oy += s2y;
        }
    }
    gfx_set_lastop(tg[n - 1].ope);
}

/* ---- AH=45h / 46h dot runs ---- */

static void gfx_dot_write(struct saved_regs __far *r, uint8_t ch)
{
    uint16_t x = ucw16(r, U_GBSX1);
    uint16_t y = (uint16_t)(ucw16(r, U_GBSY1) + gfx_yoff(ch));
    uint16_t lng = ucw16(r, U_GBLNG1);
    uint16_t wdpa = ucw16(r, U_GBWDPA);
    struct gfx_tgt tg[3];
    int n = gfx_targets(r, ch, tg), t;

    for (t = 0; t < n; t++) {
        uint16_t done = 0;
        while (done < lng) {
            uint16_t rem = (uint16_t)(lng - done);
            uint8_t p = ds_rd8(r, (uint16_t)(wdpa + (done >> 3)));
            uint8_t dots = rem > 8 ? 8 : (uint8_t)rem;
            uint8_t j;
            for (j = 0; j < dots; j++)
                gfx_pset(tg[t].plane, x + done + j, y, tg[t].ope,
                         (p >> (7 - j)) & 1);
            done = (uint16_t)(done + dots);
        }
    }
    gfx_set_lastop(tg[n - 1].ope);
}

static void gfx_read_run(struct saved_regs __far *r, uint8_t plane,
                         uint16_t x, uint16_t y, uint16_t lng,
                         uint16_t buf)
{
    uint16_t done = 0;

    while (done < lng) {
        uint16_t rem = (uint16_t)(lng - done);
        uint8_t dots = rem > 8 ? 8 : (uint8_t)rem;
        uint8_t v = 0, j;
        for (j = 0; j < dots; j++)
            v = (uint8_t)(v | (gfx_peek(plane, x + done + j, y)
                               << (7 - j)));
        es_wr8(r, (uint16_t)(buf + (done >> 3)), v);
        done = (uint16_t)(done + dots);
    }
}

static void gfx_dot_read(struct saved_regs __far *r, uint8_t ch)
{
    uint16_t x = ucw16(r, U_GBSX1);
    uint16_t y = (uint16_t)(ucw16(r, U_GBSY1) + gfx_yoff(ch));
    uint16_t lng = ucw16(r, U_GBLNG1);

    if ((ch & 0x30) == 0x30) {
        int p;
        for (p = 0; p < 3; p++)
            gfx_read_run(r, (uint8_t)p, x, y, lng,
                         ucw16(r, U_GBRBUF1 + 2 * p));
    } else {
        gfx_read_run(r, (uint8_t)((ch >> 4) & 3), x, y, lng,
                     ucw16(r, U_GBRBUF1));
    }
}

/* ---- AH=42h display mode / area ---- */

static const uint8_t gfx_sync400[8] = {
    0x02, 0x4E, 0x07, 0x25, 0x87, 0x07, 0x90, 0x65
};
static const uint8_t gfx_scroll_up[4] = { 0x40, 0x1F, 0x80, 0x0C };
static const uint8_t gfx_scroll_lo[4] = { 0x00, 0x00, 0x80, 0x0C };
/* Old 2.5 MHz 8-color machine: 400 lines with word-unit PITCH 40
 * (IM clear, 80 bytes per row in the renderer's doubled-word unit). */
static const uint8_t gfx_scroll_old_all[4] = { 0x00, 0x00, 0x00, 0x19 };

static void gfx_area(struct saved_regs __far *r, uint16_t seg, uint8_t ch)
{
    uint8_t area = (uint8_t)(ch & 0xC0);
    uint8_t amap = ((ch & 0xC0) == 0xC0) ? 2
                 : ((ch & 0xC0) == 0x40) ? 1 : 0;
    uint8_t u = wa_rd8(WA_PRXDUPD);
    int is_400 = (area == 0xC0) && ((u & 0x24u) != 0);
    int i;

    outb(P_G_BANK, (uint8_t)((ch >> 4) & 1));
    if (ch & 0x20) {
        outb(P_MODE1, 0x03);
        outb(P_MODE2, 0x05);
    } else {
        outb(P_MODE1, 0x02);
        outb(P_MODE2, 0x04);
    }
    if (is_400) {
        /* The 400-line (ALL) transition. */
        outb(P_G_CMD, 0x05);
        outb(P_G_CMD, 0x0E);
        for (i = 0; i < 8; i++)
            outb(P_G_PARAM, IMG_PTR(seg, gfx_sync400, uint8_t)[i]);
        outb(P_MODE2, 0x83);
        outb(P_MODE2, 0x85);
        outb(P_G_CMD, 0x6E);
        outb(P_G_CMD, 0x0E);
        for (i = 0; i < 8; i++)
            outb(P_G_PARAM, IMG_PTR(seg, gfx_sync400, uint8_t)[i]);
        outb(P_G_CMD, 0x47);
        outb(P_G_PARAM, 80);
        outb(P_G_CMD, 0x46);
        outb(P_G_PARAM, 0x00);
        outb(P_MODE1, 0x08);
        outb(P_G_CMD, 0x4B);
        outb(P_G_PARAM, 0x00);
        if ((u & 0x24u) == 0x20u)
            u = (uint8_t)(u ^ 0x04u);
        wa_wr8(WA_PRXDUPD, (uint8_t)(u | 0x08u));
        outb(P_G_CMD, 0x70);
        outb(P_G_PARAM, 0x00);
        outb(P_G_PARAM, 0x00);
        outb(P_G_PARAM, 0x00);
        outb(P_G_PARAM, 0x59);
        outb(P_G_CMD, 0x20);
        outb(P_G_CMD, 0x78);
        outb(P_G_PARAM, 0x00);
        outb(P_G_PARAM, 0x00);
        outb(P_G_CMD, 0x0D);
        outb(P_G_CMD, 0x05);
        outb(P_G_CMD, 0x0F);
        outb(P_G_PARAM, 0x02);
        outb(P_MODE2, 0x01);
    } else {
        const uint8_t __far *sc = (area == 0xC0)
            ? IMG_PTR(seg, gfx_scroll_old_all, uint8_t)
            : (area == 0x40)
            ? IMG_PTR(seg, gfx_scroll_up, uint8_t)
            : IMG_PTR(seg, gfx_scroll_lo, uint8_t);
        /* Non-5 MHz display areas: select the 2.5 MHz clock (82h/84h
         * clear both clock flip-flops) and PITCH 40 (word units, 80
         * bytes per row with IM clear).  The old code left the
         * clock/pitch from a previous 400-line ALL call in place,
         * which made the display address stride twice as large as
         * intended for games that switch to 200-line areas.  The old
         * 8-color machine (PRXDUPD bit 5 clear) takes this branch for
         * ALL as a 400-line screen with PITCH 40 (word units), not a
         * doubled 200-line screen. */
        if ((u & 0x24u) == 0x24u) {
            u = (uint8_t)(u ^ 0x04u);
            u = (uint8_t)(u | 0x08u);
            wa_wr8(WA_PRXDUPD, u);
        }
        outb(P_MODE2, 0x82);
        outb(P_MODE2, 0x84);
        outb(P_G_CMD, 0x47);
        outb(P_G_PARAM, 40);
        if (area == 0xC0) {
            /* Clear the 200LINE flip-flop for the old 400-line ALL mode
             * (same effect as the 400-line branch's 08h to port 68h). */
            outb(P_MODE1, 0x08);
            outb(P_G_CMD, 0x46);
            outb(P_G_PARAM, 0x00);
        }
        outb(P_G_CMD, 0x70);
        for (i = 0; i < 4; i++)
            outb(P_G_PARAM, sc[i]);
    }
    /* CRT_BIOS [0597h] bits 1:0 publish the area class. */
    wa_wr8(0x0597, (uint8_t)((wa_rd8(0x0597) & 0xFC) | amap));
    if (!is_400) {
        outb(P_G_CMD, 0x4B);
        outb(P_G_PARAM, 0x00);
        outb(P_G_PARAM, 0x00);
        outb(P_G_PARAM, 0x00);
    }
}

/* ---- dispatch ---- */

int graphics_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    uint8_t ch = (uint8_t)(r->cx >> 8);

    switch (ah) {
    case 0x30:  /* PC-9821 extended display / PEGC sense/set */
        if ((uint8_t)r->ax == 0x00)
            r->bx = (uint16_t)((r->bx & 0x00FFu) | 0x0100u);
        r->ax = 0x0000u;
        return 1;
    case 0x31:  /* PC-9821 extended display mode get */
        r->ax = 0x0000u;
        r->bx = (uint16_t)((r->bx & 0x00FFu) | 0x0100u);
        return 1;
    case 0x4D:  /* PC-9821 256-color PEGC mode set (CH=1 on, CH=0 off) */
        /* Only PEGC-capable machines (port 9A0h selector 0Ah) have
         * the 256-color extension; 16-color/old models ignore it. */
        outb(0x9A0, 0x0A);
        if (!(inb(0x9A0) & 0x01u)) {
            r->ax = (uint16_t)(r->ax & 0x00FFu);
            return 1;
        }
        outb(P_MODE2, 0x07);
        outb(P_MODE2, (ch & 1u) ? 0x21 : 0x20);
        r->ax = (uint16_t)(r->ax & 0x00FFu);
        return 1;
    case 0x40:  /* display start */
        outb(P_G_CMD, 0x6B);
        wa_wr8(WA_PRXCRT, (uint8_t)(wa_rd8(WA_PRXCRT) | 0x80));
        return 1;
    case 0x41:  /* display stop */
        outb(P_G_CMD, 0x0C);
        wa_wr8(WA_PRXCRT, (uint8_t)(wa_rd8(WA_PRXCRT) & 0x7F));
        return 1;
    case 0x42:  /* mode / area set */
        gfx_area(r, seg, ch);
        return 1;
    case 0x43:  /* palette set */
        {
            uint8_t b4 = ucw8(r, U_GBCPC), b5 = ucw8(r, U_GBCPC + 1);
            uint8_t b6 = ucw8(r, U_GBCPC + 2), b7 = ucw8(r, U_GBCPC + 3);
            outb(0xA8, (uint8_t)(((b6 & 0x0F) << 4) | (b4 & 0x0F)));
            outb(0xAA, (uint8_t)(((b7 & 0x0F) << 4) | (b5 & 0x0F)));
            outb(0xAC, (uint8_t)((b6 & 0xF0) | (b4 >> 4)));
            outb(0xAE, (uint8_t)((b7 & 0xF0) | (b5 >> 4)));
        }
        return 1;
    case 0x44:  /* border colour */
        outb(P_BORDER, ucw8(r, U_GBBCC));
        return 1;
    case 0x45:
        gfx_dot_write(r, ch);
        return 1;
    case 0x46:
        gfx_dot_read(r, ch);
        return 1;
    case 0x47:
    case 0x48:
        gfx_vect(r, ch);
        return 1;
    case 0x49:
        gfx_text(r, ch);
        return 1;
    case 0x4A:  /* drawing mode set */
        if (!(wa_rd8(WA_PRXCRT) & 0x01)) {
            uint8_t u = wa_rd8(WA_PRXDUPD);
            if (ch & 0x10)
                u = (uint8_t)(u & 0xF7);
            else
                u = (uint8_t)(u | 0x08);
            wa_wr8(WA_PRXDUPD, u);
        }
        return 1;
    default:
        return 0;
    }
}
