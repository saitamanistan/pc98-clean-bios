/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC cold-path routines mapped at F800:4000..7FEF.
   Keep the BASIC data and stack segments across the far gate. */
#include "cold_using.h"
#include <stdint.h>
#include "basic_internal.h"

const char __attribute__((used)) basic_cold_sig[8] = "PC98CLD1";

static long using_pow10(unsigned int exponent)
{
    long result = 1;
    while (exponent--) result *= 10;
    return result;
}

static void using_putc(struct UsingRender *out, int c)
{
    out->bytes[out->length++] = c;
}

/* '%', the sign, the full integer digits with optional comma groups,
   the field's fraction digits and a trailing sign. */
static void using_render_overflow(const struct UsingNum *n, mbf32_t v, struct UsingRender *out)
{
    unsigned char neg = mbf32_is_neg(v);
    mbf32_t ipf = mbf32_abs(v);
    char rev[16];
    int nr = 0, i;
    long ipart;
    using_putc(out, '%');
    if (neg) using_putc(out, '-');
    else if (n->prefix == USING_PREFIX_PLUS) using_putc(out, '+');
    if (mbf32_cmp(ipf, 0xA0000000UL) < 0) {
        ipart = mbf32_to_i32(ipf);
        if (ipart == 0) rev[nr++] = '0';
        while (ipart > 0 && nr < 15) {
            rev[nr++] = (char)('0' + (int)(ipart % 10));
            ipart /= 10;
        }
    } else {
        /* Beyond the long range the digits come from the float value
           itself (unverified against the reference ROM). */
        while (mbf32_cmp(ipf, MBF32_TEN) >= 0 && nr < 15) {
            mbf32_t q = mbf32_mul(ipf, MBF32_TENTH);
            long qi = mbf32_to_i32(q);
            mbf32_t rem = mbf32_sub(ipf, mbf32_mul(mbf32_from_i32(qi), MBF32_TEN));
            rev[nr++] = (char)('0' + (int)mbf32_to_i32(rem));
            ipf = mbf32_from_i32(qi);
        }
        if (mbf32_cmp(ipf, MBF32_ZERO) > 0 && nr < 15) {
            rev[nr++] = (char)('0' + (int)mbf32_to_i32(ipf));
        }
    }
    for (i = nr - 1; i >= 0; i--) {
        using_putc(out, rev[i]);
        if (n->comma && i % 3 == 0 && i > 0) using_putc(out, ',');
    }
    if (n->frac_digits) {
        long fpart;
        mbf32_t p10 = mbf32_from_i32(using_pow10(n->frac_digits > 7 ? 7 : n->frac_digits));
        using_putc(out, '.');
        fpart = mbf32_to_i32(mbf32_mul(mbf32_abs(v), p10));
        if (fpart < 0) fpart = -fpart;
        fpart %= using_pow10(n->frac_digits > 7 ? 7 : n->frac_digits);
        for (i = (int)n->frac_digits - 1; i >= 0; i--) {
            int d = 0;
            if (i < 8) d = (int)((fpart / using_pow10(i)) % 10);
            using_putc(out, '0' + d);
        }
    }
    if (n->suffix == USING_SUFFIX_MINUS) using_putc(out, neg ? '-' : ' ');
    else if (n->suffix == USING_SUFFIX_PLUS) using_putc(out, neg ? '-' : '+');
}

static void using_render_fixed(const struct UsingNum *n, mbf32_t v, struct UsingRender *out)
{
    unsigned char fr = n->frac_digits;
    unsigned char sc = fr > 7 ? 7 : fr;
    mbf32_t scaled = mbf32_mul(v, mbf32_from_i32(using_pow10(sc)));
    long rounded, scale, ipart, fpart;
    unsigned char neg, star, over = 0;
    char pad, digits[16], region[USING_MAX_REGION + 1];
    char lead = 0, trail = 0, prefix_lead = 0;
    int nd = 0, i, first = -1, slots, di = 0;
    int extra = (n->prefix == USING_PREFIX_PLUS ||
                 n->prefix == USING_PREFIX_DOLLAR) ? 1 : 0;

    if (mbf32_cmp(scaled, 0xA0000000UL) >= 0 || mbf32_cmp(scaled, 0xA0800000UL) <= 0) {
        using_render_overflow(n, v, out);
        return;
    }
    rounded = mbf32_to_i32(mbf32_is_neg(scaled) ? mbf32_sub(scaled, MBF32_HALF)
                                                : mbf32_add(scaled, MBF32_HALF));
    neg = rounded < 0 || (rounded == 0 && mbf32_is_neg(v));
    scale = using_pow10(sc);
    ipart = rounded / scale;
    fpart = rounded % scale;
    if (ipart < 0) ipart = -ipart;
    if (fpart < 0) fpart = -fpart;
    if (ipart == 0) digits[nd++] = '0';
    while (ipart > 0 && nd < 15) {
        digits[nd++] = (char)('0' + (int)(ipart % 10));
        ipart /= 10;
    }
    if (ipart > 0 || nd > n->int_digits) over = 1;
    star = n->prefix == USING_PREFIX_STAR;
    pad = star ? '*' : ' ';
    if (n->suffix == USING_SUFFIX_MINUS) trail = neg ? '-' : ' ';
    else if (n->suffix == USING_SUFFIX_PLUS) trail = neg ? '-' : '+';
    if (!n->suffix && neg) lead = '-';
    else if (n->prefix == USING_PREFIX_PLUS) lead = neg ? '-' : '+';
    else if (n->prefix == USING_PREFIX_DOLLAR && !neg) lead = '$';
    if (over) {
        using_render_overflow(n, v, out);
        return;
    }
    slots = (n->layout_len ? n->layout_len : (int)n->int_digits) + extra;
    if (slots > USING_MAX_REGION + 1) slots = USING_MAX_REGION + 1;
    for (i = 0; i < slots; i++) region[i] = pad;
    for (i = slots - 1; i >= extra; i--) {
        char c = n->layout_len ? n->layout[i - extra] : '#';
        if (c == ',') {
            region[i] = (di > 0 && di < nd) ? ',' : pad;
        } else if (di < nd) {
            region[i] = digits[di++];
        } else {
            region[i] = pad;
        }
    }
    for (i = 0; i < slots; i++) {
        if (region[i] >= '0' && region[i] <= '9') { first = i; break; }
    }
    if (lead) {
        if (first > 0) region[first - 1] = lead;
        else if (n->prefix == USING_PREFIX_PLUS ||
                 n->prefix == USING_PREFIX_DOLLAR) prefix_lead = lead;
        else over = 1;
    }
    if (over) {
        using_render_overflow(n, v, out);
        return;
    }
    if (n->prefix == USING_PREFIX_DOLLAR) using_putc(out, '$');
    else if (star) { using_putc(out, '*'); using_putc(out, '*'); }
    if (prefix_lead) using_putc(out, prefix_lead);
    if (n->prefix == USING_PREFIX_BACKSLASH) using_putc(out, '\\');
    for (i = 0; i < slots; i++) using_putc(out, region[i]);
    if (n->frac_digits) {
        using_putc(out, '.');
        for (i = (int)fr - 1; i >= 0; i--) {
            int d = 0;
            if (i < 8) d = (int)((fpart / using_pow10(i)) % 10);
            using_putc(out, '0' + d);
        }
    }
    if (trail) using_putc(out, trail);
}

static void using_render_exponent(const struct UsingNum *n, mbf32_t v, struct UsingRender *out)
{
    unsigned char fr = n->frac_digits > 7 ? 7 : n->frac_digits;
    mbf32_t m = v;
    int neg = 0, exp = 0, i;
    long r, base;
    if (mbf32_is_neg(v)) { neg = 1; m = mbf32_neg(v); }
    if (!mbf32_is_zero(m)) {
        while (mbf32_cmp(m, MBF32_TEN) >= 0) { m = mbf32_mul(m, MBF32_TENTH); exp++; }
        while (mbf32_cmp(m, MBF32_ONE) < 0) { m = mbf32_mul(m, MBF32_TEN); exp--; }
        r = mbf32_to_i32(mbf32_add(mbf32_mul(m, mbf32_from_i32(using_pow10(fr))), MBF32_HALF));
        base = using_pow10(fr) * 10;
        if (r >= base) { r /= 10; exp++; }
    } else {
        r = 0;
    }
    for (i = (int)n->int_digits - 1; i > 0; i--) using_putc(out, ' ');
    if (neg) using_putc(out, '-');
    using_putc(out, '0' + (int)((r / using_pow10(fr)) % 10));
    if (fr) {
        using_putc(out, '.');
        for (i = (int)fr - 1; i >= 0; i--) {
            using_putc(out, '0' + (int)((r / using_pow10(i)) % 10));
        }
    }
    using_putc(out, 'E');
    using_putc(out, exp < 0 ? '-' : '+');
    if (exp < 0) exp = -exp;
    using_putc(out, '0' + (exp / 10) % 10);
    using_putc(out, '0' + exp % 10);
}


void __attribute__((used, noinline)) basic_cold_using_render(struct UsingRender *out)
{
    const struct UsingNum *number = out->number;
    out->length = 0;
    if (number->exponent) using_render_exponent(number, out->value, out);
    else using_render_fixed(number, out->value, out);
}

void __attribute__((used, noinline)) basic_cold_mbf_decode(struct BasicColdMbf *request)
{
    const unsigned char *p = request->bytes;
    uint64_t val = 0;
    int i;
    if (!p[7]) { request->value = 0ULL; return; }
    for (i = 7; i >= 0; i--) val = (val << 8) | p[i];
    request->value = val;
}

int __attribute__((used, noinline)) basic_cold_mbf_encode(struct BasicColdMbf *request)
{
    unsigned char *p = request->bytes;
    uint64_t val = request->value;
    int i;
    if (mbf64_is_zero(val)) val = 0ULL;
    for (i = 0; i < 8; i++) {
        p[i] = (unsigned char)val;
        val >>= 8;
    }
    return 0;
}

static unsigned int cold_format_put(unsigned char __far *buffer,
                                   unsigned int length, int c)
{
    buffer[length] = (unsigned char)c;
    return length + 1;
}

unsigned int __attribute__((used, noinline))
basic_cold_single_print(const struct BasicColdSinglePrint *request)
{
    unsigned char __far *buffer = request->buffer;
    unsigned long sig, scale = 100000UL;
    unsigned int length = 0;
    char digs[6];
    mbf64_t x = mbf64_from_mbf32(*request->value);
    int neg = mbf64_is_neg(x), exp10 = 0, i, n = 6, point;
    if (neg) x = mbf64_neg(x);
    if (mbf64_is_zero(x)) {
        length = cold_format_put(buffer, length, neg ? '-' : ' ');
        length = cold_format_put(buffer, length, '0');
        length = cold_format_put(buffer, length, ' ');
        return length;
    }
    while (mbf64_cmp(x, MBF64_TEN) >= 0) { x = mbf64_div(x, MBF64_TEN); exp10++; }
    while (mbf64_cmp(x, MBF64_ONE) < 0) { x = mbf64_mul(x, MBF64_TEN); exp10--; }
    /* Keep single-precision rounding out of the decimal scaling step. */
    sig = mbf64_to_u32(mbf64_add(mbf64_mul(x, mbf64_from_u32(100000UL)), MBF64_HALF));
    if (sig >= 1000000UL) { sig /= 10UL; exp10++; }
    scale = 100000UL;
    for (i = 0; i < 6; i++) {
        digs[i] = (char)(sig / scale);
        sig %= scale;
        scale /= 10UL;
    }
    length = cold_format_put(buffer, length, neg ? '-' : ' ');
    point = exp10 + 1;
    while (n > 1 && digs[n - 1] == 0) n--;
    if (exp10 >= -7 && (exp10 - (n - 1)) >= -7 && exp10 < 6) {
        if (point <= 0) {
            length = cold_format_put(buffer, length, '.');
            for (i = 0; i < -point; i++) length = cold_format_put(buffer, length, '0');
            for (i = 0; i < n; i++) length = cold_format_put(buffer, length, '0' + digs[i]);
        } else {
            for (i = 0; i < point && i < 6; i++) length = cold_format_put(buffer, length, '0' + digs[i]);
            for (i = 6; i < point; i++) length = cold_format_put(buffer, length, '0');
            n = 6 - point;
            while (n > 0 && digs[point + n - 1] == 0) n--;
            if (n > 0) {
                length = cold_format_put(buffer, length, '.');
                for (i = 0; i < n; i++) length = cold_format_put(buffer, length, '0' + digs[point + i]);
            }
        }
    } else {
        length = cold_format_put(buffer, length, '0' + digs[0]);
        while (n > 1 && digs[n - 1] == 0) n--;
        if (n > 1) {
            length = cold_format_put(buffer, length, '.');
            for (i = 1; i < n; i++) length = cold_format_put(buffer, length, '0' + digs[i]);
        }
        length = cold_format_put(buffer, length, 'E');
        length = cold_format_put(buffer, length, exp10 < 0 ? '-' : '+');
        if (exp10 < 0) exp10 = -exp10;
        length = cold_format_put(buffer, length, '0' + exp10 / 10);
        length = cold_format_put(buffer, length, '0' + exp10 % 10);
    }
    length = cold_format_put(buffer, length, ' ');
    return length;
}

void __attribute__((used, noinline))
basic_cold_statement_end(unsigned char __far **cursor)
{
    unsigned char __far *p = *cursor;
    while (*p && *p != ':' && *p != 0x99) {
        unsigned char token = *p++;
        if (token >= 'A' && token <= 'Z') {
            unsigned int count = *p++;
            p += count;
        } else if (token == 0x1d) p += 4;
        else if (token == 0x1f) p += 8;
        else if (token == 0x0f) p++;
        else if (token == 0x0b || token == 0x0c || token == 0x0e ||
                 token == 0x1c) p += 2;
        else if (token == 0xff && *p >= 0x80 && *p <= 0xcf) p++;
        else if (token == 0xff || token == 0x91) {
            while (*p) p++;
        } else if (token == '"') {
            while (*p && *p != '"') p++;
            if (*p) p++;
        }
    }
    *cursor = p;
}

/* Return an offset in the current ROM segment. The caller reads it with
   an explicit far pointer; BASIC data remains in its own segment. */
const char * __attribute__((used, noinline))
basic_cold_error_text(unsigned int code)
{
    switch (code) {
    case 1: return "NEXT without FOR";
    case 2: return "Syntax error";
    case 3: return "RETURN without GOSUB";
    case 4: return "Out of DATA";
    case 5: return "Illegal function call";
    case 6: return "Overflow";
    case 7: return "Out of memory";
    case 8: return "Undefined line number";
    case 9: return "Subscript out of range";
    case 10: return "Duplicate Definition";
    case 11: return "Division by Zero";
    case 12: return "Illegal direct";
    case 13: return "Type mismatch";
    case 14: return "Out of string space";
    case 15: return "String too long";
    case 16: return "String formula too complex";
    case 17: return "Can't Continue";
    case 18: return "Undefined user function";
    case 19: return "No RESUME";
    case 20: return "RESUME without error";
    case 22: return "Missing operand";
    case 23: return "Line buffer overflow";
    case 26: return "FOR without NEXT";
    case 27: return "Tape read error";
    case 29: return "WHILE without WEND";
    case 30: return "WEND without WHILE";
    case 31: return "Duplicate label";
    case 32: return "Undefined label";
    case 33: return "Feature not available";
    case 50: return "FIELD overflow";
    case 51: return "Internal error";
    case 52: return "Bad file number";
    case 53: return "File not found";
    case 54: return "File already open";
    case 55: return "Input past end";
    case 56: return "Bad file name";
    case 57: return "Direct statement in file";
    case 58: return "Sequential after PUT";
    case 59: return "Sequential I/O only";
    case 60: return "File not open";
    case 61: return "File write protected";
    case 62: return "Disk offline";
    case 64: return "Disk I/O error";
    case 65: return "File already exists";
    case 68: return "Disk full";
    case 69: return "Bad allocation table";
    case 70: return "Bad drive number";
    case 71: return "Bad track/sector";
    case 72: return "Deleted record";
    case 73: return "Rename across disks";
    case 74: return "Illegal operation";
    default: return "Unprintable error";
    }
}

static inline void cold_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}

static inline void cold_grcg_begin(uint8_t mode, uint8_t colour)
{
    cold_outb(0x7c, mode);
    cold_outb(0x7e, (colour & 1) ? 0xff : 0x00);
    cold_outb(0x7e, (colour & 2) ? 0xff : 0x00);
    cold_outb(0x7e, (colour & 4) ? 0xff : 0x00);
    cold_outb(0x7e, 0x00);
}

static void cold_pixel_write(int x, int y, int colour)
{
    volatile uint8_t __far *p;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return;
    cold_grcg_begin(0xc8, (uint8_t)colour);
    p = (volatile uint8_t __far *)(((uint32_t)0xa800U << 16) |
                                   (uint16_t)(y * 80 + (x >> 3)));
    *p = (uint8_t)(0x80U >> (x & 7));
    cold_outb(0x7c, 0x00);
}

static uint16_t cold_rev16_pat(unsigned int pat)
{
    uint16_t r = 0;
    int i;
    for (i = 0; i < 16; i++)
        if (pat & (0x8000U >> i))
            r |= (uint16_t)(1U << i);
    return r;
}

static void cold_gdc_segment(int x1, int y1, int x2, int y2, int colour,
                             unsigned int pattern)
{
    int dx = x2 - x1, dy = y2 - y1;
    int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    int maj = ax >= ay ? ax : ay, min = ax >= ay ? ay : ax;
    uint8_t dir;
    uint16_t ead = (uint16_t)(0x4000U + (uint16_t)y1 * 40U + (uint16_t)(x1 >> 4));
    uint16_t dc = (uint16_t)maj;
    uint16_t d1 = (uint16_t)(2 * min);
    int16_t d = (int16_t)(d1 - maj);
    int16_t d2 = (int16_t)(d - maj);
    uint16_t gdc_pat = pattern == 0xffffU ? 0xffffU : cold_rev16_pat(pattern);

    if (dx >= 0)
        dir = (dy >= 0) ? (ax >= ay ? 1 : 0) : (ax >= ay ? 2 : 3);
    else
        dir = (dy < 0) ? (ax >= ay ? 5 : 4) : (ax >= ay ? 6 : 7);

    cold_outb(0xa2, 0x78);
    cold_outb(0xa0, (uint8_t)gdc_pat);
    cold_outb(0xa0, (uint8_t)(gdc_pat >> 8));
    cold_outb(0xa2, 0x23);
    cold_grcg_begin(0xc8, (uint8_t)colour);
    cold_outb(0xa2, 0x49);
    cold_outb(0xa0, (uint8_t)ead);
    cold_outb(0xa0, (uint8_t)(ead >> 8));
    cold_outb(0xa0, (uint8_t)((x1 & 15) << 4));
    cold_outb(0xa2, 0x4c);
    cold_outb(0xa0, (uint8_t)(0x08U | dir));
    cold_outb(0xa0, (uint8_t)dc);
    cold_outb(0xa0, (uint8_t)(dc >> 8));
    cold_outb(0xa0, (uint8_t)(d & 0xff));
    cold_outb(0xa0, (uint8_t)((d >> 8) & 0x3f));
    cold_outb(0xa0, (uint8_t)(d2 & 0xff));
    cold_outb(0xa0, (uint8_t)((d2 >> 8) & 0x3f));
    cold_outb(0xa0, (uint8_t)(d1 & 0xff));
    cold_outb(0xa0, (uint8_t)((d1 >> 8) & 0x3f));
    cold_outb(0xa2, 0x6c);
    cold_outb(0x7c, 0x00);
}

static int cold_outcode(int x, int y, int x1, int y1, int x2, int y2)
{
    int c = 0;
    if (x < x1) c |= 1; else if (x > x2) c |= 2;
    if (y < y1) c |= 4; else if (y > y2) c |= 8;
    return c;
}

static int cold_clip_line(int *px1, int *py1, int *px2, int *py2,
                          int cx1, int cy1, int cx2, int cy2)
{
    int x1 = *px1, y1 = *py1, x2 = *px2, y2 = *py2;
    int c1 = cold_outcode(x1, y1, cx1, cy1, cx2, cy2);
    int c2 = cold_outcode(x2, y2, cx1, cy1, cx2, cy2);
    for (;;) {
        int c, x = 0, y = 0;
        if (!(c1 | c2)) { *px1 = x1; *py1 = y1; *px2 = x2; *py2 = y2; return 1; }
        if (c1 & c2) return 0;
        c = c1 ? c1 : c2;
        if (c & 8) { x = x1 + (int)((long)(x2 - x1) * (cy2 - y1) / (y2 - y1)); y = cy2; }
        else if (c & 4) { x = x1 + (int)((long)(x2 - x1) * (cy1 - y1) / (y2 - y1)); y = cy1; }
        else if (c & 2) { y = y1 + (int)((long)(y2 - y1) * (cx2 - x1) / (x2 - x1)); x = cx2; }
        else { y = y1 + (int)((long)(y2 - y1) * (cx1 - x1) / (x2 - x1)); x = cx1; }
        if (c == c1) { x1 = x; y1 = y; c1 = cold_outcode(x1, y1, cx1, cy1, cx2, cy2); }
        else { x2 = x; y2 = y; c2 = cold_outcode(x2, y2, cx1, cy1, cx2, cy2); }
    }
}

static void cold_rect_edge(int x1, int y1, int x2, int y2, int colour,
                           int cx1, int cy1, int cx2, int cy2)
{
    if (cold_clip_line(&x1, &y1, &x2, &y2, cx1, cy1, cx2, cy2))
        cold_gdc_segment(x1, y1, x2, y2, colour, 0xffffU);
}

void __attribute__((used)) basic_cold_gfx_draw(struct BasicDrawRequest *req)
{
    int x1 = req->x1, y1 = req->y1, x2 = req->x2, y2 = req->y2;
    int colour = req->colour, cx1 = req->clip_x1, cy1 = req->clip_y1;
    int cx2 = req->clip_x2, cy2 = req->clip_y2;
    unsigned int pat = req->pattern;
    if (!req->rectangle) {
        if (pat == 0xffffU) {
            if (cold_clip_line(&x1, &y1, &x2, &y2, cx1, cy1, cx2, cy2))
                cold_gdc_segment(x1, y1, x2, y2, colour, 0xffffU);
            return;
        }
        if (x1 >= cx1 && x1 <= cx2 && x2 >= cx1 && x2 <= cx2 &&
            y1 >= cy1 && y1 <= cy2 && y2 >= cy1 && y2 <= cy2) {
            cold_gdc_segment(x1, y1, x2, y2, colour, pat);
            return;
        }
        {
            int dx = x2 - x1, dy = y2 - y1;
            int axd = dx < 0 ? -dx : dx, ayd = dy < 0 ? -dy : dy;
            int count = axd > ayd ? axd : ayd, j;
            for (j = 0; j <= count; j++) {
                int x = count ? x1 + (dx < 0 ? -1 : 1) *
                        (axd >= ayd ? j : (axd * j + count / 2) / count) : x1;
                int y = count ? y1 + (dy < 0 ? -1 : 1) *
                        (ayd >= axd ? j : (ayd * j + count / 2) / count) : y1;
                if ((pat & (0x8000U >> (j & 15))) &&
                    x >= cx1 && x <= cx2 && y >= cy1 && y <= cy2)
                    cold_pixel_write(x, y, colour);
            }
        }
        return;
    }
    cold_rect_edge(x1, y1, x2, y1, colour, cx1, cy1, cx2, cy2);
    cold_rect_edge(x2, y1, x2, y2, colour, cx1, cy1, cx2, cy2);
    cold_rect_edge(x2, y2, x1, y2, colour, cx1, cy1, cx2, cy2);
    cold_rect_edge(x1, y2, x1, y1, colour, cx1, cy1, cx2, cy2);
}



/* The screen editor's cold half (spec/basic/editor.md): the text
 * plane is the edit buffer.  A logical line is a row plus the
 * following rows as long as each preceding row is completely full
 * (its last cell non-blank).  Kanji cells hold the JIS pair as
 * (first byte - 0x20) in the low byte and the second byte in the
 * high byte, with the twin cell repeating the same word. */
static uint16_t editor_text_cell(int x, int y)
{
    volatile uint16_t __far *p =
        (volatile uint16_t __far *)(((uint32_t)0xa000U << 16) |
                                    (uint16_t)((y * 80 + x) * 2));
    return *p;
}

static int editor_cell_blank(uint16_t w)
{
    if (w >> 8) return 0;                       /* a kanji cell */
    return (w & 0xff) == 0x20 || (w & 0xff) == 0x00;
}

static int editor_line_home(int row)
{
    while (row > 0 && !editor_cell_blank(editor_text_cell(79, row - 1)))
        row--;
    return row;
}

/* Gather the logical line containing the cursor into the buffer
 * when the cursor has roamed onto a line other than the read's
 * own, and it is not the line the buffer already holds; place
 * the cursor's offset within it.  The read's own line is never
 * gathered: its buffer starts empty and holds what was typed
 * into it during this read, whatever the screen shows there. */
static void editor_adopt(struct BasicColdEditorEdit *req)
{
    int field_row = req->field / 80;
    int home = editor_line_home(req->cy);
    int sx, sy, x, y, skip_first = 0;
    unsigned int n = 0, trimmed = 0;
    if (home == editor_line_home(field_row)) return;  /* the read's own line */
    sx = 0; sy = home;                          /* a roamed line */
    if (req->home_row == home) return;
    y = sy;
    x = sx;
    for (;;) {
        while (x < 80) {
            uint16_t w = editor_text_cell(x, y);
            if (skip_first) { skip_first = 0; x++; continue; }
            if (w >> 8) {                       /* kanji: emit the pair */
                if (n + 2 <= req->max) {
                    req->buf[n++] = (unsigned char)((w & 0xff) + 0x20);
                    req->buf[n++] = (unsigned char)(w >> 8);
                }
                trimmed = n;
                x++;
                if (x < 80 && editor_text_cell(x, y) == w) x++;
                else if (x == 80 && y < 23 &&
                         editor_text_cell(0, y + 1) == w) skip_first = 1;
            } else {
                unsigned char ch = (unsigned char)(w & 0xff);
                if (ch == 0) ch = 0x20;
                if (n < req->max) req->buf[n++] = ch;
                if (ch != 0x20) trimmed = n;
                x++;
            }
            if (n >= req->max) break;
        }
        if (n >= req->max || y == 23 ||
            editor_cell_blank(editor_text_cell(79, y))) break;
        y++;
        x = 0;
    }
    req->buf[trimmed] = 0;
    req->len = trimmed;
    req->home_row = home;
    req->ox = sx;
    req->oy = sy;
    {
        int off = (req->cy - sy) * 80 + (req->cx - sx);
        if (off < 0) off = 0;
        if (off > (int)trimmed) off = (int)trimmed;
        req->cur = (unsigned int)off;
    }
}

static void editor_shift(unsigned char *buf, unsigned int i, unsigned int len)
{
    for (; i < len; i++) buf[i - 1] = buf[i];
}

void __attribute__((used, noinline))
basic_cold_editor_edit(struct BasicColdEditorEdit *req)
{
    int c = req->key;
    req->echo_char = 0;
    req->echo_triples = 0;
    req->cursor_set = 0;
    req->done = 0;
    if (c == '\r' || (req->lf_submits && c == '\n')) {
        editor_adopt(req);
        req->done = 1;
        return;
    }
    if (c >= 0x1C && c <= 0x1F) {               /* arrow keys */
        int delta = 0;
        if (c == 0x1C) {                        /* right */
            if (req->cx < 79) { req->cx++; delta = 1; }
            else if (req->cy < 23) { req->cx = 0; req->cy++; delta = 1; }
        } else if (c == 0x1D) {                 /* left */
            if (req->cx > 0) { req->cx--; delta = -1; }
            else if (req->cy > 0) { req->cx = 79; req->cy--; delta = -1; }
        } else if (c == 0x1E) {                 /* up */
            if (req->cy > 0) { req->cy--; delta = -80; }
        } else {                                /* down */
            if (req->cy < 23) { req->cy++; delta = 80; }
        }
        req->cur = (unsigned int)((int)req->cur + delta);
        req->cursor_set = 1;
        return;
    }
    if (c == 0x0B) {                            /* CTRL+K: screen home */
        req->cx = 0;
        req->cy = 0;
        req->cursor_set = 1;
        return;
    }
    if (!(c == 0x18 || c == 0x08 || c == 0x7F || c == 0x05 ||
          c == 0x15 || (c >= 0x20 && c != 0x7F) || c == 0x09))
        return;                                 /* ESC etc.: ignored */
    req->edited = 1;
    editor_adopt(req);
    if (c == 0x18) {                            /* CTRL+X: end of text */
        int t = req->oy * 80 + req->ox + (int)req->len;
        req->cur = req->len;
        req->cx = t % 80;
        req->cy = t / 80;
        req->cursor_set = 1;
        return;
    }
    if (c == 0x08) {                            /* BS */
        if (req->cur) {
            editor_shift(req->buf, req->cur, req->len);
            req->cur--;
            req->len--;
            req->echo_triples = 1;
            if (req->cx > 0) req->cx--;
            else if (req->cy > 0) { req->cx = 79; req->cy--; }
            req->cursor_set = 1;
        }
        return;
    }
    if (c == 0x7F) {                            /* DEL */
        if (req->cur < req->len) {
            editor_shift(req->buf, req->cur + 1, req->len);
            req->len--;
        }
        return;
    }
    if (c == 0x15) {                            /* CTRL+U: delete the line */
        req->echo_triples = (unsigned char)req->cur;
        req->cur = 0;
        req->len = 0;
        req->cx = req->ox;
        req->cy = req->oy;
        req->cursor_set = 1;
        return;
    }
    if (c == 0x05) {                            /* CTRL+E */
        req->len = req->cur;
        return;
    }
    /* A typed character (or TAB). */
    if (req->cy < req->oy || (req->cy == req->oy && req->cx < req->ox)) {
        /* In the prompt area left of the field start: the
         * character shows but is not part of the value. */
        req->echo_char = (unsigned char)c;
    } else {
        if (req->cur < req->len) req->buf[req->cur] = (unsigned char)c;
        else if (req->len < req->max) req->buf[req->len++] = (unsigned char)c;
        else return;
        req->cur++;
        req->echo_char = (unsigned char)c;
    }
    if (req->cx < 79) req->cx++;
    else if (req->cy < 23) { req->cx = 0; req->cy++; }
}
