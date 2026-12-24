/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Clean-Room DISK-BASIC 1200 extension module body (loaded at
 * 1200:1000 as part of ext1200.bin; gate in ext1200.asm). */
#include <stdint.h>
#include <stddef.h>
#include "basic_internal.h"

/* Kanji string conversion service: JIS$ (45h), KNJ$ (46h),
 * AKCNV$ (4Ch), KACNV$ (4Dh) -- the DISK-mode string functions
 * of Issue #230.  In the genuine ROM the whole group sits in
 * the INT C6h stub row and the bodies live on the DISK side;
 * here they sit behind the M26X gate slot 2 of the
 * 1200 extension module (ext1200.asm), and the interpreter raises
 * error 33 (Feature not available) when the module is absent.
 *
 * Character model (spec/basic/kanji-strings.md): strings are
 * byte sequences; a two-byte character is a JIS X 0208 pair
 * bracketed by the KI code (ESC K) and the KO code (ESC H).
 * The scanner below is the same walk the bank-2 kanji service
 * uses: kinds 0 = one-byte, 1 = fullwidth pair, 2 = halfwidth
 * pair (JIS rows 29h-2Bh), 3 = KI/KO marker.  Conversion
 * output is re-bracketed: markers are emitted only around
 * maximal runs of two-byte characters.
 *
 * The one-byte <-> fullwidth mapping is built from the public
 * JIS X 0208 / JIS X 0201 standard correspondence (never from
 * a ROM dump): ASCII 20h-7Eh map to their JIS X 0208 fullwidth
 * forms (row 3 for alphanumerics -- computed; row 1 for
 * punctuation -- table; the four ASCII characters whose
 * fullwidth forms are JIS X 0212 only -- quotation mark,
 * apostrophe, hyphen-minus, tilde -- use the X 0208 stand-ins
 * 2149h, 2147h, 213Dh, 2141h), and the JIS X 0201 halfwidth
 * katakana A1h-DFh map to their JIS X 0208 fullwidth katakana
 * forms.  KACNV$ applies the exact inverse.  The tables live
 * in the gate's code segment (ext1200.asm) at the fixed
 * offsets below: like the other extension modules, this
 * module runs with DS = the caller's stack segment and must
 * not reference module-local data, so the tables are read
 * through far pointers into the module's own segment.
 * KACNV$ inputs the manual does not cover -- fullwidth
 * characters with no one-byte equivalent, halfwidth two-byte
 * characters, control codes -- pass through unchanged
 * (in-tree decision, 2026-12-23). */

#define KSTR_SEG 0x12001000UL
#define KSTR_ANK_PUNCT_OFF 0x18     /* 33 (char, ten) pairs */
#define KSTR_KANA21_OFF 0x5A        /* 8 (char, ten) pairs */
#define KSTR_KANA25_OFF 0x6A        /* 55 tens, A6h-DDh sans B0h */

static unsigned char kstr_tab(unsigned int idx)
{
    return *(const unsigned char __far *)(KSTR_SEG + idx);
}

struct KStrEmit {
    unsigned char __far *out;
    unsigned int len, cap;
    int span, overflow;
};

static void kstr_emit_raw(struct KStrEmit *e, unsigned char b)
{
    if (e->len >= e->cap) { e->overflow = 1; return; }
    e->out[e->len++] = b;
}

static void kstr_emit_byte(struct KStrEmit *e, unsigned char b)
{
    if (e->span) {
        kstr_emit_raw(e, 0x1B); kstr_emit_raw(e, 'H');
        e->span = 0;
    }
    kstr_emit_raw(e, b);
}

static void kstr_emit_pair(struct KStrEmit *e, unsigned char b0,
                           unsigned char b1)
{
    if (!e->span) {
        kstr_emit_raw(e, 0x1B); kstr_emit_raw(e, 'K');
        e->span = 1;
    }
    kstr_emit_raw(e, b0); kstr_emit_raw(e, b1);
}

static void kstr_ank_fwd(unsigned char c, unsigned char *pair)
{
    unsigned int i;
    pair[0] = 0x21; pair[1] = 0x21;
    if ((c >= 0x30 && c <= 0x39) || (c >= 0x41 && c <= 0x5A) ||
        (c >= 0x61 && c <= 0x7A)) {
        pair[0] = 0x23; pair[1] = c;
        return;
    }
    for (i = 0; i < 33; i++) {
        if (kstr_tab(KSTR_ANK_PUNCT_OFF + i * 2) == c) {
            pair[1] = kstr_tab(KSTR_ANK_PUNCT_OFF + i * 2 + 1);
            return;
        }
    }
}

static void kstr_kana_fwd(unsigned char c, unsigned char *pair)
{
    unsigned int i;
    if (c >= 0xA6 && c <= 0xDD && c != 0xB0) {
        pair[0] = 0x25;
        pair[1] = kstr_tab(KSTR_KANA25_OFF + (c - 0xA6) -
                           (c >= 0xB1 ? 1 : 0));
        return;
    }
    pair[0] = 0x21; pair[1] = 0x21;
    for (i = 0; i < 8; i++) {
        if (kstr_tab(KSTR_KANA21_OFF + i * 2) == c) {
            pair[1] = kstr_tab(KSTR_KANA21_OFF + i * 2 + 1);
            return;
        }
    }
}

/* The one-byte equivalent of a fullwidth pair, or -1. */
static int kstr_single_rev(unsigned char b0, unsigned char b1)
{
    unsigned int i;
    if (b0 == 0x23) {
        if ((b1 >= 0x30 && b1 <= 0x39) || (b1 >= 0x41 && b1 <= 0x5A) ||
            (b1 >= 0x61 && b1 <= 0x7A))
            return b1;
        return -1;
    }
    if (b0 == 0x21) {
        /* the punctuation and row-21h katakana (char, ten)
           tables are contiguous in the gate image */
        for (i = 0; i < 41; i++)
            if (kstr_tab(KSTR_ANK_PUNCT_OFF + i * 2 + 1) == b1)
                return kstr_tab(KSTR_ANK_PUNCT_OFF + i * 2);
        return -1;
    }
    if (b0 == 0x25) {
        for (i = 0; i < 55; i++)
            if (kstr_tab(KSTR_KANA25_OFF + i) == b1)
                return 0xA6 + (int)i + (i >= 10 ? 1 : 0);
    }
    return -1;
}

static unsigned char kstr_hexdigit(unsigned int v)
{
    return (unsigned char)(v < 10 ? '0' + v : 'A' + (v - 10));
}

int ext1200_kstr_service(struct BasicKanjiRequest __far *r)
{
    r->error = 0;
    r->outlen = 0;
    if (r->fn == 0x46) {                    /* KNJ$ */
        int v[4], i;
        unsigned char b0, b1;
        if (r->slen < 4) { r->error = BASIC_ERR_ILLEGAL_FUNCTION; return 1; }
        for (i = 0; i < 4; i++) {
            unsigned char c = r->s[i];
            v[i] = (c >= '0' && c <= '9') ? c - '0' :
                   (c >= 'A' && c <= 'F') ? c - 'A' + 10 :
                   (c >= 'a' && c <= 'f') ? c - 'a' + 10 : -1;
            if (v[i] < 0) { r->error = BASIC_ERR_ILLEGAL_FUNCTION; return 1; }
        }
        b0 = (unsigned char)(v[0] * 16 + v[1]);
        b1 = (unsigned char)(v[2] * 16 + v[3]);
        if (!((b0 >= 0x21 && b0 <= 0x7E && b1 >= 0x21 && b1 <= 0x7E) ||
              (b0 == 0x1B && (b1 == 0x4B || b1 == 0x48)))) {
            r->error = BASIC_ERR_ILLEGAL_FUNCTION;
            return 1;
        }
        r->out[0] = b0; r->out[1] = b1;
        r->outlen = 2;
        return 1;
    }
    if (r->fn == 0x45) {                    /* JIS$ */
        if (r->slen <= 2) { r->error = BASIC_ERR_ILLEGAL_FUNCTION; return 1; }
        r->out[0] = kstr_hexdigit((r->s[0] >> 4) & 0xF);
        r->out[1] = kstr_hexdigit(r->s[0] & 0xF);
        r->out[2] = kstr_hexdigit((r->s[1] >> 4) & 0xF);
        r->out[3] = kstr_hexdigit(r->s[1] & 0xF);
        r->outlen = 4;
        return 1;
    }
    if (r->fn == 0x4C || r->fn == 0x4D) {   /* AKCNV$ / KACNV$ */
        struct KStrEmit e;
        unsigned int pos = 0;
        int span = 0;
        e.out = r->out; e.len = 0;
    e.cap = r->fn == 0x4C ? r->slen * 2 + 4 : r->slen + 4;
        e.span = 0; e.overflow = 0;
        while (pos < r->slen) {
            unsigned int i = pos;
            unsigned char c0 = r->s[i];
            unsigned char c1 = (i + 1 < r->slen) ? r->s[i + 1] : 0;
            if (i + 1 < r->slen && c0 == 0x1B &&
                c1 == (span ? 'H' : 'K')) {
                pos = i + 2; span = !span;
                continue;           /* markers are rebuilt */
            }
            if (span && i + 1 < r->slen && c0 != 0x1B) {
                /* a two-byte character (kinds 1 and 2) */
                pos = i + 2;
                if (r->fn == 0x4C) {
                    /* two-byte characters pass through unchanged */
                    kstr_emit_pair(&e, c0, c1);
                } else {
                    int single = kstr_single_rev(c0, c1);
                    if (single >= 0)
                        kstr_emit_byte(&e, (unsigned char)single);
                    else
                        kstr_emit_pair(&e, c0, c1);
                }
            } else {
                unsigned char pr[2];
                if (span) span = 0; /* lone trailing byte, stray ESC */
                pos = i + 1;
                if (r->fn == 0x4D) {
                    kstr_emit_byte(&e, c0);
                } else if (c0 >= 0x20 && c0 <= 0x7E) {
                    kstr_ank_fwd(c0, pr);
                    kstr_emit_pair(&e, pr[0], pr[1]);
                } else if (c0 >= 0xA1 && c0 <= 0xDF) {
                    kstr_kana_fwd(c0, pr);
                    kstr_emit_pair(&e, pr[0], pr[1]);
                } else {
                    /* no fullwidth form: passed through unchanged */
                    kstr_emit_byte(&e, c0);
                }
            }
        }
        if (e.span) {
            kstr_emit_raw(&e, 0x1B); kstr_emit_raw(&e, 'H');
        }
        if (e.overflow) { r->error = 1; return 1; }
        r->outlen = e.len;
        return 1;
    }
    r->error = 1;
    return 1;
}
