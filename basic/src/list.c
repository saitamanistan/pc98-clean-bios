/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Tokenized program listing and numeric literal formatting. */
#include <stdint.h>
#include "mdl.h"
#include "basic_internal.h"

/* Keep these BIOS-bank-6 far ROM addresses in sync with gfx_ext.ld. */
#define kwtab ((const unsigned char __far *)0xf0001a00UL)
#define functab ((const unsigned char __far *)0xf0001d00UL)

static const char __far *tab_name(const unsigned char __far *tab, unsigned char tok, int *len) {
    const unsigned char __far *k = tab;
    for (;;) {
        unsigned char t = *k++; unsigned char n = *k++;
        if (n == 0) return 0;          /* terminator entry */
        if (t == tok) { *len = n; return (const char __far *)k; }
        k += n;
    }
}
static void out_tab(const unsigned char __far *tab, unsigned char tok) {
    int nlen = 0; const char __far *nm = tab_name(tab, tok, &nlen);
    if (nm) { int i; for (i = 0; i < nlen; i++) mdl_putc(nm[i]); }
    else { mdl_putc('<'); mdl_putc('?'); mdl_putc('>'); }
}

/* MBF float printing with integer arithmetic only.
   value = N * 2^k with N the mantissa incl. the implicit bit; the exact
   decimal digits come from scaling N by 5^-k (k<0) or 2^k (k>=0).
   Printed with P significant digits (7 single / 15 double), rounding
   half up at the first dropped digit, %g-style notation. */
static unsigned char fdig[280];       /* decimal digits, LSD first */
static int d_from_uint(unsigned int v) {
    int len = 0;
    if (!v) { fdig[0] = 0; return 1; }
    while (v) { fdig[len++] = (unsigned char)(v % 10); v /= 10; }
    return len;
}
static int d_mul_add(int len, unsigned int mul, unsigned int add) {
    unsigned int carry = add;
    int i;
    for (i = 0; i < len; i++) {
        unsigned int cur = (unsigned int)fdig[i] * mul + carry;
        fdig[i] = (unsigned char)(cur % 10);
        carry = cur / 10;
    }
    while (carry) { fdig[len++] = (unsigned char)(carry % 10); carry /= 10; }
    return len;
}
static void list_float(const unsigned char __far *b, int dbl) {
    int P = dbl ? 15 : 7;
    int sign, k, len, pt, eff, exp10, i;
    if (dbl) {
        if (b[7] == 0) { mdl_putc('0'); return; }
        sign = (b[6] & 0x80) != 0;
        len = d_from_uint((b[6] & 0x7F) | 0x80);
        for (i = 5; i >= 0; i--) len = d_mul_add(len, 256, b[i]);
        k = b[7] - 184;
    } else {
        if (b[3] == 0) { mdl_putc('0'); return; }
        sign = (b[2] & 0x80) != 0;
        len = d_from_uint((b[2] & 0x7F) | 0x80);
        len = d_mul_add(len, 256, b[1]);
        len = d_mul_add(len, 256, b[0]);
        k = b[3] - 152;
    }
    if (k >= 0) {
        for (i = 0; i < k; i++) len = d_mul_add(len, 2, 0);
        pt = len;
    } else {
        for (i = 0; i < -k; i++) len = d_mul_add(len, 5, 0);
        pt = len + k;
    }
    /* round to P significant digits; the significant digits stay at
       the top of fdig (indices orig-1 down), eff counts them */
    {
        int orig = len;
        eff = orig > P ? P : orig;
        if (orig > P && fdig[orig - P - 1] >= 5) {
            int carry = 1;
            i = orig - P;
            while (carry && i < orig) {
                int cur = fdig[i] + carry;
                fdig[i] = (unsigned char)(cur % 10);
                carry = cur / 10;
                i++;
            }
            if (carry) {           /* 999..9 -> 1 followed by zeros */
                for (i = 0; i < orig; i++) fdig[i] = 0;
                fdig[orig - 1] = 1;
                pt++;
            }
        }
        while (eff > 1 && fdig[orig - eff] == 0) eff--;  /* trailing zeros */
        exp10 = pt - 1;
        if (sign) mdl_putc('-');
        if (exp10 >= -4 && exp10 < P) {
            if (pt >= eff) {
                for (i = 0; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
                for (i = 0; i < pt - eff; i++) mdl_putc('0');
            } else if (pt > 0) {
                for (i = 0; i < pt; i++) mdl_putc('0' + fdig[orig - 1 - i]);
                mdl_putc('.');
                for (i = pt; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
            } else {
                out_str("0.");
                for (i = 0; i < -pt; i++) mdl_putc('0');
                for (i = 0; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
            }
        } else {
            mdl_putc('0' + fdig[orig - 1]);
            if (eff > 1) {
                mdl_putc('.');
                for (i = 1; i < eff; i++) mdl_putc('0' + fdig[orig - 1 - i]);
            }
        }
        /* fall through to the exponent printing below */
        if (exp10 >= -4 && exp10 < P) return;
    }
    mdl_putc('e');
    mdl_putc(exp10 < 0 ? '-' : '+');
    if (exp10 < 0) exp10 = -exp10;
    if (exp10 < 10) mdl_putc('0');
    out_unum((unsigned int)exp10);
}

static void list_body(const unsigned char __far *p, unsigned int len) {
    unsigned int i = 0;
    int raw = 0;                   /* 1 = REM tail, 2 = DATA tail */
    while (i < len) {
        unsigned char c = p[i];
        if (raw) {
            if (i == len - 1) { mdl_putc('\n'); return; }
            if (raw == 2 && c == 0 && p[i + 1] == '\'') {
                /* apostrophe comment after DATA: 00h + stored ' */
                mdl_putc('\'');
                for (i++; i < len - 1; i++) mdl_putc(p[i]);
                mdl_putc('\n');
                return;
            }
            mdl_putc(c); i++; continue;
        }
        if (c == 0) {              /* terminator, or apostrophe + raw tail */
            if (i == len - 1) { mdl_putc('\n'); return; }
            mdl_putc('\'');
            for (i++; i < len - 1; i++) mdl_putc(p[i]);
            mdl_putc('\n');
            return;
        }
        if (c >= 0x01 && c <= 0x08) { int k; for (k = 0; k < c; k++) mdl_putc(' '); i++; continue; }
        if (c == 0x09) { mdl_putc('\t'); i++; continue; }
        if (c == 0x0A) { int k; for (k = 0; k < 10; k++) mdl_putc(' '); i++; continue; }
        if (c == 0x0C) { out_str("&H"); out_hex((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0E) { out_unum((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0F) { out_unum(p[i + 1]); i += 2; continue; }
        if (c >= 0x10 && c <= 0x1A) { out_unum(c - 0x10); i++; continue; }
        if (c == 0x1C) { out_num((int)(short)((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8))); i += 3; continue; }
        if (c == 0x1D) { list_float(p + i + 1, 0); i += 5; continue; }
        if (c == 0x1F) { list_float(p + i + 1, 1); i += 9; continue; }
        if (c == '"') {
            int span = 0;
            mdl_putc('"'); i++;
            while (i < len) {
                unsigned char s = p[i];
                if (s == 0 && !span) break;   /* 00h inside an ESC K
                                                   span is graphic content */
                if (s == '"' && !span) { mdl_putc('"'); i++; break; }
                mdl_putc(s);
                if (s == 0x1B && i + 1 < len && p[i + 1] == 'K') span = 1;
                else if (s == 0x1B && i + 1 < len && p[i + 1] == 'H') span = 0;
                i++;
            }
            continue;
        }
        if (c == 0xFF) {
            unsigned char nx = (i + 1 < len) ? p[i + 1] : 0;
            if (nx >= 0x80 && nx <= 0xCF) { out_tab(functab, nx - 0x80); i += 2; continue; }
            out_str("REM"); raw = 1; i++; continue;   /* REM tail */
        }
        if (c >= 0x80) {
            out_tab(kwtab, c);
            if (c == 0x91) raw = 2;              /* DATA tail */
            i++; continue;
        }
        if (c >= 'A' && c <= 'Z') {
            unsigned char cnt = p[i + 1];
            unsigned int j;
            mdl_putc(c);
            for (j = 0; j < cnt; j++) mdl_putc(p[i + 2 + j]);
            j = i + 2 + cnt;
            if (j < len && (p[j] == '$' || p[j] == '%' || p[j] == '!' || p[j] == '#')) { mdl_putc(p[j]); j++; }
            i = j;
            continue;
        }
        mdl_putc(c); i++;
    }
    mdl_putc('\n');
}
void core_list(void) {
    const unsigned char __far *p = basic_prog_base();
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no;
        if (link == 0) return;
        no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if ((link & 0xFF) == 0x1A && no == 0) return;  /* DISK-BASIC file
                        form: a lone 1Ah byte replaces the 0000h link word */
        out_unum(no); mdl_putc(' ');
        list_body(p + 4, link - 4);
        p += link;
    }
}
