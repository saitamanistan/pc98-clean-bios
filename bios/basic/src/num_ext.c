/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC numeric extension module (ROM bank 2).
 *
 * The MBF numeric library (mbf32.c/mbf64.c) and its four cold
 * services -- PRINT USING render, the double decode/encode
 * marshals and the single-precision print format -- used to sit
 * in the bank-7 cold image behind the F800:4000/4004/4008/400Ch
 * gates.  The screen editor outgrew that image's pack limit
 * (the INT 1Fh section at bank-7 offset 7700h), so the numeric
 * complex moved here, into the bank-2 extension bank, under the
 * project's relocation rule (BASIC cold code may live in a
 * banked module; the tokenizer relocation used the same shape).
 *
 * The resident side reaches the module through mdl_bank_call
 * (port 043Fh, interrupts masked), which enters the gate at
 * F800:0000 with a service number (BASIC_NUM_SVC_*, cold_using.h)
 * and a far pointer to the service's request struct.  The
 * request structs keep their original layouts; the two near
 * pointers inside them (UsingRender.number, BasicColdMbf.bytes)
 * are offsets in the caller's work segment, which is also the
 * segment of the request struct itself, so the gate recovers it
 * from the request's far pointer.  Everything else travels by
 * far pointer already.
 *
 * Like the module it is modelled on, this one is stateless and
 * literal-free: it carries no .data/.bss/.rodata (the linker
 * script asserts it), never calls back into the resident image
 * or the BIOS, and its services are short pure computations --
 * while bank 2 is paged in, the F8000h window does not show
 * bank 7. The raw ROM has no writable .bss image. The arithmetic
 * service saves and restores the byte used for mbf_overflow_flag
 * in the caller's data segment and returns overflow in the request.
 */
#include "cold_using.h"
#include <stdint.h>

#define FAR_AT(seg, off, type) \
    ((type __far *)(((uint32_t)(seg) << 16) | (uint16_t)(off)))
#define REQUEST_SEG(request) \
    ((uint16_t)(((uint32_t)(const void __far *)(request)) >> 16))

static long using_pow10(unsigned int exponent)
{
    long result = 1;
    while (exponent--) result *= 10;
    return result;
}

static void using_putc(struct UsingRender __far *out, int c)
{
    out->bytes[out->length++] = c;
}

/* '%', the sign, the full integer digits with optional comma groups,
   the field's fraction digits and a trailing sign. */
static void using_render_overflow(const struct UsingNum __far *n, mbf32_t v, struct UsingRender __far *out)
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

static void using_render_fixed(const struct UsingNum __far *n, mbf32_t v, struct UsingRender __far *out)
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

static void using_render_exponent(const struct UsingNum __far *n, mbf32_t v, struct UsingRender __far *out)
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

static void num_using_render(struct UsingRender __far *out, uint16_t seg)
{
    const struct UsingNum __far *number =
        FAR_AT(seg, (uint16_t)(uintptr_t)out->number, const struct UsingNum);
    out->length = 0;
    if (number->exponent) using_render_exponent(number, out->value, out);
    else using_render_fixed(number, out->value, out);
}

static void num_mbf_decode(struct BasicColdMbf __far *request, uint16_t seg)
{
    const unsigned char __far *p =
        FAR_AT(seg, (uint16_t)(uintptr_t)request->bytes, const unsigned char);
    uint64_t val = 0;
    int i;
    if (!p[7]) { request->value = 0ULL; return; }
    for (i = 7; i >= 0; i--) val = (val << 8) | p[i];
    request->value = val;
}

static int num_mbf_encode(struct BasicColdMbf __far *request, uint16_t seg)
{
    unsigned char __far *p =
        FAR_AT(seg, (uint16_t)(uintptr_t)request->bytes, unsigned char);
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

static unsigned int
num_single_print(const struct BasicColdSinglePrint __far *request)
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

static void num_radix_str(struct BasicRadixReq __far *req)
{
    unsigned int u = (unsigned int)(int)mbf32_to_i32(req->x) & 0xffffU;
    unsigned char rev[6];
    int len = 0, i;
    int shift = req->is_hex ? 4 : 3;
    unsigned int mask = req->is_hex ? 15U : 7U;
    int maxd = req->is_hex ? 4 : 6;
    do {
        unsigned int d = u & mask;
        rev[len++] = (unsigned char)(d < 10 ? '0' + d : 'A' + d - 10);
        u >>= shift;
    } while (u && len < maxd);
    if (mbf32_is_neg(req->x)) while (len < maxd) rev[len++] = '0';
    for (i = 0; i < len; i++) req->out[i] = rev[len - i - 1];
    req->result = (unsigned int)len;
}

static void num_input_parse(struct BasicInputParseReq __far *req)
{
    unsigned int pos = 0, item;
    for (item = 0; item < req->count; item++) {
        unsigned int start, end, n = 0;
        int sign = 1, digits = 0;
        while (pos < req->length &&
               (req->input_text[pos] == ' ' || req->input_text[pos] == '\t')) pos++;
        start = pos;
        while (pos < req->length && req->input_text[pos] != ',') pos++;
        end = pos;
        while (end > start &&
               (req->input_text[end - 1] == ' ' || req->input_text[end - 1] == '\t')) end--;
        if (start == end) req->values[item] = MBF32_ZERO;
        else {
            if (req->input_text[start] == '+' || req->input_text[start] == '-') {
                if (req->input_text[start++] == '-') sign = -1;
            }
            while (start < end && req->input_text[start] >= '0' &&
                   req->input_text[start] <= '9') {
                n = n * 10U + (unsigned int)(req->input_text[start++] - '0');
                digits++;
            }
            if (!digits || start != end) { req->result = -1; return; }
            req->values[item] = mbf32_from_i32(sign * (int)n);
        }
        if (item + 1 < req->count) {
            if (pos >= req->length || req->input_text[pos] != ',') {
                req->result = -1; return;
            }
            pos++;
        } else if (pos < req->length) { req->result = -1; return; }
    }
    req->result = 0;
}

static unsigned char __far * __attribute__((section(".control_wend"), noinline))
num_find_loop_end(
    const unsigned char __far *start_rec, unsigned char __far *start_txt,
    const unsigned char __far **end_rec, int for_loop)
{
    const unsigned char __far *rec = start_rec;
    unsigned int nested = 0;
    unsigned char open = for_loop ? 0x9e : 0xe0;
    unsigned char close = for_loop ? 0xb7 : 0xe1;
    for (;;) {
        unsigned int link = (unsigned int)rec[0] | ((unsigned int)rec[1] << 8);
        unsigned char __far *p;
        unsigned char __far *end;
        if (!link || ((link & 0xff) == 0x1a && rec[2] == 0 && rec[3] == 0))
            return 0;
        p = (unsigned char __far *)(rec == start_rec ? start_txt : rec + 4);
        end = (unsigned char __far *)(rec + link - 1);
        while (p < end) {
            unsigned char c = *p;
            if (!c) break;
            if (c == '"') {
                int span = 0;
                p++;
                while (p < end) {
                    c = *p++;
                    if (c == '"' && !span) break;
                    if (c == 0x1b && p < end) {
                        if (*p == 'K') span = 1;
                        else if (*p == 'H') span = 0;
                        p++;
                    }
                }
                continue;
            }
            if (c == 0xff) {
                if (p + 1 < end && p[1] >= 0x80 && p[1] <= 0xcf) p += 2;
                else break;
                continue;
            }
            if (c == 0x91) break;
            if (c == open) { nested++; p++; continue; }
            if (c == close) {
                p++;
                do {
                    if (for_loop) {
                        while (p < end && *p >= 1 && *p <= 9) p++;
                        if (p + 1 < end && *p >= 'A' && *p <= 'Z') {
                            p += 2 + p[1];
                            if (p < end && (*p == '%' || *p == '!')) p++;
                        }
                        while (p < end && *p >= 1 && *p <= 9) p++;
                    }
                    if (!nested) { *end_rec = rec; return p; }
                    nested--;
                    if (!for_loop || p >= end || *p != ',') break;
                    p++;
                } while (p < end);
                continue;
            }
            if (c == 0x0e || c == 0x0b || c == 0x0c || c == 0x1c) { p += 3; continue; }
            if (c == 0x0f) { p += 2; continue; }
            if (c == 0x1d) { p += 5; continue; }
            if (c == 0x1f) { p += 9; continue; }
            if (c >= 0x10 && c <= 0x1a) { p++; continue; }
            if (c >= 'A' && c <= 'Z' && p + 1 < end) {
                unsigned int n = p[1];
                p += 2 + n;
                if (p < end && (*p == '$' || *p == '%' || *p == '!' || *p == '#')) p++;
                continue;
            }
            p++;
        }
        rec += link;
    }
}

/* Find the ELSE belonging to the current IF. Token operands and quoted/raw
   tails are skipped so payload bytes cannot masquerade as control tokens. */
static unsigned char __far * __attribute__((section(".control_else"), noinline))
num_find_if_else(
    const unsigned char __far *cur_rec, unsigned char __far *from)
{
    unsigned int link = (unsigned int)cur_rec[0] | ((unsigned int)cur_rec[1] << 8);
    unsigned int end = link - 5;        /* body length excluding record header and NUL */
    unsigned int i = (unsigned int)(from - (unsigned char __far *)(cur_rec + 4));
    int nested = 0;
    while (i < end) {
        unsigned char c = cur_rec[4 + i];
        if (c == 0) break;
        if (c == '"') {
            int span = 0;
            i++;
            while (i < end) {
                c = cur_rec[4 + i++];
                if (c == 0 && !span) break;
                if (c == '"' && !span) break;
                if (c == 0x1B && i < end) {
                    c = cur_rec[4 + i];
                    if (c == 'K') span = 1;
                    else if (c == 'H') span = 0;
                }
            }
            continue;
        }
        if (c == 0xFF) {
            if (i + 1 < end && cur_rec[5 + i] >= 0x80 && cur_rec[5 + i] <= 0xCF) i += 2;
            else break;                 /* REM owns the rest of the line */
            continue;
        }
        if (c == 0x91) break;           /* DATA owns the rest of the line */
        if (c == 0x0E || c == 0x0B || c == 0x0C || c == 0x1C) { i += 3; continue; }
        if (c == 0x0F) { i += 2; continue; }
        if (c == 0x1D) { i += 5; continue; }
        if (c == 0x1F) { i += 9; continue; }
        if (c >= 0x10 && c <= 0x1A) { i++; continue; }
        if (c >= 'A' && c <= 'Z' && i + 1 < end) {
            unsigned int n = cur_rec[5 + i];
            i += 2 + n;
            if (i < end && (cur_rec[4 + i] == '$' || cur_rec[4 + i] == '%' ||
                            cur_rec[4 + i] == '!' || cur_rec[4 + i] == '#')) i++;
            continue;
        }
        if (c == 0xA8) nested++;
        else if (c == 0x99) {
            if (nested == 0) return (unsigned char __far *)(cur_rec + 5 + i);
            nested--;
        }
        i++;
    }
    return 0;
}


/* These scans do not execute statements. The main bank calls this
   gate to skip an IF branch or locate the WEND for a new frame. */
static unsigned char __far *num_control_scan(
    struct BasicControlScanReq __far *req)
{
    if (req->end_rec)
        return num_find_loop_end(req->rec, req->from, req->end_rec,
                                 req->for_loop);
    return num_find_if_else(req->rec, req->from);
}

static int num_mbf_arithmetic(int service, struct BasicMbfRequest *req)
{
    uint8_t saved = mbf_overflow_flag;
    mbf_overflow_flag = 0;
    switch (service) {
    case BASIC_NUM_SVC_MBF32_ADD:
        req->left.narrow = mbf32_add(req->left.narrow, req->right.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_SUB:
        req->left.narrow = mbf32_sub(req->left.narrow, req->right.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_MUL:
        req->left.narrow = mbf32_mul(req->left.narrow, req->right.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_DIV:
        req->left.narrow = mbf32_div(req->left.narrow, req->right.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_CMP:
        req->left.comparison = mbf32_cmp(req->left.narrow, req->right.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_FROM_I32:
        req->left.narrow = mbf32_from_i32(req->left.signed32);
        break;
    case BASIC_NUM_SVC_MBF32_FROM_U32:
        req->left.narrow = mbf32_from_u32(req->left.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_TO_I32:
        req->left.signed32 = mbf32_to_i32(req->left.narrow);
        break;
    case BASIC_NUM_SVC_MBF32_TO_U32:
        req->left.narrow = mbf32_to_u32(req->left.narrow);
        break;
    case BASIC_NUM_SVC_MBF64_ADD:
        req->left.wide = mbf64_add(req->left.wide, req->right.wide);
        break;
    case BASIC_NUM_SVC_MBF64_SUB:
        req->left.wide = mbf64_sub(req->left.wide, req->right.wide);
        break;
    case BASIC_NUM_SVC_MBF64_MUL:
        req->left.wide = mbf64_mul(req->left.wide, req->right.wide);
        break;
    case BASIC_NUM_SVC_MBF64_DIV:
        req->left.wide = mbf64_div(req->left.wide, req->right.wide);
        break;
    case BASIC_NUM_SVC_MBF64_CMP:
        req->left.comparison = mbf64_cmp(req->left.wide, req->right.wide);
        break;
    case BASIC_NUM_SVC_MBF64_FROM_MBF32:
        req->left.wide = mbf64_from_mbf32(req->left.narrow);
        break;
    case BASIC_NUM_SVC_MBF64_TO_MBF32:
        req->left.narrow = mbf64_to_mbf32(req->left.wide);
        break;
    case BASIC_NUM_SVC_MBF64_FROM_I32:
        req->left.wide = mbf64_from_i32(req->left.signed32);
        break;
    case BASIC_NUM_SVC_MBF64_FROM_U32:
        req->left.wide = mbf64_from_u32(req->left.narrow);
        break;
    case BASIC_NUM_SVC_MBF64_TO_I32:
        req->left.signed32 = mbf64_to_i32(req->left.wide);
        break;
    case BASIC_NUM_SVC_MBF64_TO_U32:
        req->left.narrow = mbf64_to_u32(req->left.wide);
        break;
    default:
        mbf_overflow_flag = saved;
        return -1;
    }
    req->overflow = mbf_overflow_flag;
    mbf_overflow_flag = saved;
    return 0;
}

/* Called by the far entry at F800:0000 with DS set to the caller's SS. */
int basic_num_gate(int service, void __far *request)
{
    uint16_t seg = REQUEST_SEG(request);
    switch (service) {
    case BASIC_NUM_SVC_USING:
        num_using_render((struct UsingRender __far *)request, seg);
        return 0;
    case BASIC_NUM_SVC_DECODE:
        num_mbf_decode((struct BasicColdMbf __far *)request, seg);
        return 0;
    case BASIC_NUM_SVC_ENCODE:
        return num_mbf_encode((struct BasicColdMbf __far *)request, seg);
    case BASIC_NUM_SVC_SINGLE_PRINT:
        return (int)num_single_print(
            (const struct BasicColdSinglePrint __far *)request);
    case BASIC_NUM_SVC_RADIX:
        num_radix_str((struct BasicRadixReq __far *)request);
        return 0;
    case BASIC_NUM_SVC_INPUT_PARSE:
        num_input_parse((struct BasicInputParseReq __far *)request);
        return 0;
    case BASIC_NUM_SVC_CONTROL_SCAN:
        {
            struct BasicControlScanReq __far *req =
                (struct BasicControlScanReq __far *)request;
            req->result = num_control_scan(req);
        }
        return 0;
    default:
        if (seg != REQUEST_SEG((void __far *)&service))
            return -1;
        return num_mbf_arithmetic(service,
                                  (struct BasicMbfRequest *)(uint16_t)(uint32_t)request);
    }
}
