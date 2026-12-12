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
 * bank 7.  The one apparent exception is mbf_overflow_flag:
 * the MBF sources write it, nothing in this image (or in the
 * cold image before it) reads it, and the cold link always
 * discarded its .bss cell; the module link discards it the
 * same way, so the writes land exactly where they did before.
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

/* Module gate at F800:0000 (see the file header).  A far
   function; everything it calls is module-local and near. */
int __far __attribute__((section(".text.gate"), used))
basic_num_gate(int service, void __far *request)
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
    }
    return -1;
}
