/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Tokenized program listing and numeric literal formatting. */
#include <stdint.h>
#include "mdl.h"
#include "basic_internal.h"

extern const unsigned char kwtab[];
extern const unsigned char functab[];

static const char *tab_name(const unsigned char *tab, unsigned char tok, int *len) {
    const unsigned char *k = tab;
    for (;;) {
        unsigned char t = *k++; unsigned char n = *k++;
        if (n == 0) return 0;          /* terminator entry */
        if (t == tok) { *len = n; return (const char *)k; }
        k += n;
    }
}
static void list_str(const char *s) { while (*s) basic_putc(*s++); }
static void out_tab(const unsigned char *tab, unsigned char tok) {
    int nlen = 0; const char *nm = tab_name(tab, tok, &nlen);
    if (nm) { int i; for (i = 0; i < nlen; i++) basic_putc(nm[i]); }
    else { basic_putc('<'); basic_putc('?'); basic_putc('>'); }
}

/* MBF float printing with integer arithmetic only.
   value = N * 2^k with N the mantissa incl. the implicit bit; the exact
   decimal digits come from scaling N by 5^-k (k<0) or 2^k (k>=0).
   Printed with P significant digits (7 single / 15 double), rounding
   half up at the first dropped digit, %g-style notation. */
extern unsigned int mdl_numeric_format_ext(
    const mbf32_t __far *, const unsigned char __far *, int, unsigned char __far *);
static unsigned char list_numeric_buffer[32];

static void list_float(const unsigned char __far *bytes, int is_double) {
    unsigned int length, i;
    length = mdl_numeric_format_ext(0, bytes, is_double,
                    (unsigned char __far *)basic_near_far(list_numeric_buffer));
    for (i = 0; i < length; i++) basic_putc(list_numeric_buffer[i]);
}

static void list_octal(unsigned int value)
{
    int shift = 15;
    list_str("&O");
    while (shift && !(value >> shift)) shift -= 3;
    do {
        basic_putc('0' + ((value >> shift) & 7));
        shift -= 3;
    } while (shift >= 0);
}

static void list_body(const unsigned char __far *p, unsigned int len) {
    unsigned int i = 0;
    int raw = 0;                   /* 1 = REM tail, 2 = DATA tail */
    while (i < len) {
        unsigned char c = p[i];
        if (raw) {
            if (i == len - 1) { basic_putc('\n'); return; }
            if (raw == 2 && c == 0 && p[i + 1] == '\'') {
                /* apostrophe comment after DATA: 00h + stored ' */
                basic_putc('\'');
                for (i++; i < len - 1; i++) basic_putc(p[i]);
                basic_putc('\n');
                return;
            }
            basic_putc(c); i++; continue;
        }
        if (c == 0) {              /* terminator, or apostrophe + raw tail */
            if (i == len - 1) { basic_putc('\n'); return; }
            basic_putc('\'');
            for (i++; i < len - 1; i++) basic_putc(p[i]);
            basic_putc('\n');
            return;
        }
        if (c >= 0x01 && c <= 0x08) { int k; for (k = 0; k < c; k++) basic_putc(' '); i++; continue; }
        if (c == 0x09) { basic_putc('\t'); i++; continue; }
        if (c == 0x0A) { int k; for (k = 0; k < 10; k++) basic_putc(' '); i++; continue; }
        if (c == 0x0B) { list_octal((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0C) { list_str("&H"); out_hex((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0E) { out_unum((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0F) { out_unum(p[i + 1]); i += 2; continue; }
        if (c >= 0x10 && c <= 0x1A) { out_unum(c - 0x10); i++; continue; }
        if (c == 0x1C) { out_num((int)(short)((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8))); i += 3; continue; }
        if (c == 0x1D) { list_float(p + i + 1, 0); i += 5; continue; }
        if (c == 0x1F) { list_float(p + i + 1, 1); i += 9; continue; }
        if (c == '"') {
            int span = 0;
            basic_putc('"'); i++;
            while (i < len) {
                unsigned char s = p[i];
                if (s == 0 && !span) break;   /* 00h inside an ESC K
                                                   span is graphic content */
                if (s == '"' && !span) { basic_putc('"'); i++; break; }
                basic_putc(s);
                if (s == 0x1B && i + 1 < len && p[i + 1] == 'K') span = 1;
                else if (s == 0x1B && i + 1 < len && p[i + 1] == 'H') span = 0;
                i++;
            }
            continue;
        }
        if (c == 0xFF) {
            unsigned char nx = (i + 1 < len) ? p[i + 1] : 0;
            if (nx >= 0x80 && nx <= 0xCF) { out_tab(functab, nx - 0x80); i += 2; continue; }
            list_str("REM"); raw = 1; i++; continue;   /* REM tail */
        }
        if (c >= 0x80) {
            out_tab(kwtab, c);
            if (c == 0x91) raw = 2;              /* DATA tail */
            i++; continue;
        }
        if (c >= 'A' && c <= 'Z') {
            unsigned char cnt = p[i + 1];
            unsigned int j;
            basic_putc(c);
            for (j = 0; j < cnt; j++) basic_putc(p[i + 2 + j]);
            j = i + 2 + cnt;
            if (j < len && (p[j] == '$' || p[j] == '%' || p[j] == '!' || p[j] == '#')) { basic_putc(p[j]); j++; }
            i = j;
            continue;
        }
        basic_putc(c); i++;
    }
    basic_putc('\n');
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
        out_unum(no);
        if (p[4] != 0x01) basic_putc(' ');
        list_body(p + 4, link - 4);
        p += link;
    }
}

/* Interactive paged listing: 20 lines/page, Left/Right arrows move pages,
   ESC/Q/Ctrl-C exits. Programs with <= 20 lines never pause. */
void core_list_paged(void) {
    const unsigned char __far *pages[32];
    int page_idx = 0;
    const unsigned char __far *p = basic_prog_base();
    pages[0] = p;
    for (;;) {
        int shown = 0;
        p = pages[page_idx];
        for (;;) {
            unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
            unsigned int no;
            if (link == 0) return;
            no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
            if ((link & 0xFF) == 0x1A && no == 0) return;
            out_unum(no);
            if (p[4] != 0x01) basic_putc(' ');
            list_body(p + 4, link - 4);
            p += link;
            shown++;
            if (shown >= 20) {
                unsigned int nlink = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
                unsigned int nno = nlink ? ((unsigned int)p[2] | ((unsigned int)p[3] << 8)) : 0;
                int key;
                if (nlink == 0 || ((nlink & 0xFF) == 0x1A && nno == 0)) return;
                mdl_set_text_color(5);
                list_str("-- [LEFT] Prev  [RIGHT/SPACE] Next  [ESC/Q] Quit --");
                mdl_set_text_color(7);
                key = mdl_getkey();
                if (key == 0x1B || key == 'q' || key == 'Q' || key == 0x03) {
                    basic_putc('\n');
                    return;
                }
                if (key == 0x1D) {
                    if (page_idx > 0) page_idx--;
                } else {
                    if (page_idx < 31) page_idx++;
                    pages[page_idx] = p;
                }
                mdl_cls();
                break;
            }
        }
    }
}
