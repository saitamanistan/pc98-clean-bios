/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC cold-path routines mapped at F800:4000..7FEF.
   Keep the BASIC data and stack segments across the far gate. */
#include "cold_using.h"
#include <stdint.h>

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
static void using_render_overflow(const struct UsingNum *n, float v, struct UsingRender *out)
{
    unsigned char neg = v < 0.0f;
    float ipf = neg ? -v : v;
    char rev[16];
    int nr = 0, i;
    long ipart;
    using_putc(out, '%');
    if (neg) using_putc(out, '-');
    else if (n->prefix == USING_PREFIX_PLUS) using_putc(out, '+');
    if (ipf < 2.1474836e9f) {
        ipart = (long)ipf;
        if (ipart == 0) rev[nr++] = '0';
        while (ipart > 0 && nr < 15) {
            rev[nr++] = (char)('0' + (int)(ipart % 10));
            ipart /= 10;
        }
    } else {
        /* Beyond the long range the digits come from the float value
           itself (unverified against the reference ROM). */
        while (ipf >= 10.0f && nr < 15) {
            float q = ipf * 0.1f;
            long qi = (long)q;
            rev[nr++] = (char)('0' + (int)(ipf - (float)qi * 10.0f));
            ipf = (float)qi;
        }
        if (ipf > 0.0f && nr < 15) rev[nr++] = (char)('0' + (int)ipf);
    }
    for (i = nr - 1; i >= 0; i--) {
        using_putc(out, rev[i]);
        if (n->comma && i % 3 == 0 && i > 0) using_putc(out, ',');
    }
    if (n->frac_digits) {
        long fpart;
        using_putc(out, '.');
        fpart = (long)((neg ? -v : v) * (float)using_pow10(n->frac_digits > 7 ? 7 : n->frac_digits));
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

static void using_render_fixed(const struct UsingNum *n, float v, struct UsingRender *out)
{
    unsigned char fr = n->frac_digits;
    unsigned char sc = fr > 7 ? 7 : fr;
    float scaled = v * (float)using_pow10(sc);
    long rounded, scale, ipart, fpart;
    unsigned char neg, star, over = 0;
    char pad, digits[16], region[USING_MAX_REGION + 1];
    char lead = 0, trail = 0, prefix_lead = 0;
    int nd = 0, i, first = -1, slots, di = 0;
    int extra = (n->prefix == USING_PREFIX_PLUS ||
                 n->prefix == USING_PREFIX_DOLLAR) ? 1 : 0;

    if (scaled >= 2147483648.0f || scaled <= -2147483648.0f) {
        using_render_overflow(n, v, out);
        return;
    }
    rounded = (long)(scaled < 0 ? scaled - 0.5f : scaled + 0.5f);
    neg = rounded < 0 || (rounded == 0 && v < 0.0f);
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

static void using_render_exponent(const struct UsingNum *n, float v, struct UsingRender *out)
{
    unsigned char fr = n->frac_digits > 7 ? 7 : n->frac_digits;
    float m = v;
    int neg = 0, exp = 0, i;
    long r, base;
    if (v < 0.0f) { neg = 1; m = -v; }
    if (m != 0.0f) {
        while (m >= 10.0f) { m *= 0.1f; exp++; }
        while (m < 1.0f) { m *= 10.0f; exp--; }
        r = (long)(m * (float)using_pow10(fr) + 0.5f);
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
    union { uint64_t bits; double value; } result;
    uint64_t fraction = p[6] & 0x7f;
    unsigned int exponent = (unsigned int)p[7] + 894;
    int i;
    if (!p[7]) { request->value = 0.0; return; }
    for (i = 5; i >= 0; i--) fraction = (fraction << 8) | p[i];
    fraction = (fraction + 3 + ((fraction >> 3) & 1)) >> 3;
    result.bits = ((uint64_t)(p[6] & 0x80) << 56) |
                  (((uint64_t)exponent << 52) + fraction);
    request->value = result.value;
}

int __attribute__((used, noinline)) basic_cold_mbf_encode(struct BasicColdMbf *request)
{
    unsigned char *p = request->bytes;
    union { double value; uint64_t bits; } source;
    uint64_t fraction;
    unsigned int exponent;
    int i;
    source.value = request->value;
    exponent = (unsigned int)((source.bits >> 52) & 0x7ff);
    if (exponent <= 894 || exponent > 1149) {
        for (i = 0; i < 8; i++) p[i] = 0;
        return exponent > 1149;
    }
    fraction = (source.bits & (((uint64_t)1 << 52) - 1)) << 3;
    for (i = 0; i < 7; i++) {
        p[i] = (unsigned char)fraction;
        fraction >>= 8;
    }
    p[6] |= (unsigned char)((source.bits >> 56) & 0x80);
    p[7] = (unsigned char)(exponent - 894);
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
    double x = *request->value;
    int neg = x < 0.0f, exp10 = 0, i, n = 6, point;
    if (neg) x = -x;
    if (x == 0.0f) {
        length = cold_format_put(buffer, length, neg ? '-' : ' ');
        length = cold_format_put(buffer, length, '0');
        length = cold_format_put(buffer, length, ' ');
        return length;
    }
    while (x >= 10.0) { x /= 10.0; exp10++; }
    while (x < 1.0) { x *= 10.0; exp10--; }
    /* Keep single-precision rounding out of the decimal scaling step. */
    sig = (unsigned long)(x * 100000.0 + 0.5);
    if (sig >= 1000000UL) { sig /= 10UL; exp10++; }
    scale = 100000UL;
    for (i = 0; i < 6; i++) {
        digs[i] = (char)(sig / scale);
        sig %= scale;
        scale /= 10UL;
    }
    length = cold_format_put(buffer, length, neg ? '-' : ' ');
    point = exp10 + 1;
    if (exp10 >= -7 && exp10 < 6) {
        if (point <= 0) {
            length = cold_format_put(buffer, length, '.');
            for (i = 0; i < -point; i++) length = cold_format_put(buffer, length, '0');
            while (n > 1 && digs[n - 1] == 0) n--;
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
