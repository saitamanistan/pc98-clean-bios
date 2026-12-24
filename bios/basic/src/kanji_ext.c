/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC kanji / DATA extension module (ROM bank 2).
 *
 * The kanji K-function scanner and the DATA item scanner
 * used to sit in the resident BASIC image behind the
 * F000:7700 gate (basic/src/gfx_ext.c, section
 * .text.kanji_ext).  The resident image is full (425 bytes
 * free under the 64 KiB gate at the time of the move), so
 * the two scanners relocated here, into the bank-2
 * extension bank, under the project's relocation rule
 * (BASIC cold code may live in a banked module; the MBF
 * numeric module on the screen-editor branch uses the
 * same shape).  The resident gate keeps its fixed address
 * and its service contract -- service 0 takes a
 * BasicKanjiRequest, service 1 a BasicDataRequest -- and
 * forwards through the bank pager (port 043Fh, interrupts
 * masked) to this module's gate at F800:3000.
 *
 * The module is stateless: everything travels by far
 * pointer in the request structs, it carries no writable
 * state of its own, and its services are short pure
 * computations over the program image -- while bank 2 is
 * paged in, the F8000h window does not show bank 7.  The
 * one resident dependency, VAL's double-precision parse
 * of a fractional DATA datum, is deliberately NOT here:
 * the scanner flags it (BasicDataRequest.val_pending) and
 * the resident gate completes the number on the way back,
 * so the numeric evaluator is not duplicated.
 */
#include <stdint.h>
#include <stddef.h>
#include "basic_internal.h"
#include "cold_using.h"

static mbf32_t data_integer_to_mbf(int32_t value)
{
    struct BasicMbfRequest request;
    request.left.signed32 = value;
    /* The DATA gate already runs with bank 2 mapped and interrupts masked. */
    ow_gate_0000(BASIC_NUM_SVC_MBF32_FROM_I32, (void __far *)&request);
    return request.left.narrow;
}

/* ---- kanji K-functions and the DATA item scanner ----
 * These two scanners are this module's whole payload.
 * core.c reaches them through the resident gate
 * (basic_kanji_data_ext in basic/src/gfx_ext.c), which
 * pages bank 2 in and enters the module gate at
 * F800:3000.  The contracts are
 * spec/basic/kanji-strings.md and
 * spec/basic/statements/data.md / read.md.
 *
 * The character model: a string value is a byte sequence;
 * double-byte characters are JIS X 0208 byte pairs
 * bracketed by KI (ESC K) / KO (ESC H).  The scanner walks
 * a value character by character: kind 0 a one-byte
 * character, kind 1 a two-byte full-width character (JIS
 * row outside 29h-2Bh), kind 2 a two-byte half-width
 * character (rows 29h-2Bh), kind 3 a KI or KO marker.  A
 * byte inside a span that cannot pair (a lone trailing
 * byte, a stray ESC) closes the span and counts as a
 * one-byte character.  The K-functions' shared readings,
 * pending the genuine measurements kanji-strings.md
 * names: markers are structural - they are not character
 * positions for KMID$/KINSTR - and an extraction holding
 * a two-byte character is returned bracketed, so it stays
 * a well-formed value. */
#define KEXT_SECTION /* module-local: no fixed sections */

struct KChar {
    unsigned int start;     /* byte offset of the character */
    unsigned int len;       /* 1, or 2 for a pair / a marker */
    int kind;               /* 0 one-byte, 1 full, 2 half, 3 marker */
};

static int KEXT_SECTION
kscan_next(const unsigned char __far *data, unsigned int len,
           unsigned int *pos, int *span, struct KChar *kc)
{
    unsigned int i = *pos;
    if (i >= len) return 0;
    if (i + 1 < len && data[i] == 0x1B &&
        data[i + 1] == (*span ? 'H' : 'K')) {
        kc->start = i; kc->len = 2; kc->kind = 3;
        *pos = i + 2; *span = !*span;
        return 1;
    }
    if (*span && i + 1 < len && data[i] != 0x1B) {
        kc->start = i; kc->len = 2;
        kc->kind = (data[i] >= 0x29 && data[i] <= 0x2B) ? 2 : 1;
        *pos = i + 2;
        return 1;
    }
    if (*span) *span = 0;   /* a lone trailing byte or stray ESC */
    kc->start = i; kc->len = 1; kc->kind = 0;
    *pos = i + 1;
    return 1;
}

/* The next real character of a stream, skipping any KI/KO
 * markers: markers are structural, never match targets. */
static int KEXT_SECTION
kscan_real(const unsigned char __far *data, unsigned int len,
           unsigned int *pos, int *span, struct KChar *kc)
{
    while (kscan_next(data, len, pos, span, kc))
        if (kc->kind != 3) return 1;
    return 0;
}

/* JIS$ / KNJ$ / AKCNV$ / KACNV$ forwarding: the four
 * DISK-mode string functions' bodies live in the DISK-BASIC
 * 1200 extension module (disk-basic/ext1200_kstr.c) behind
 * the M26X gate slot 2 at 1200:1014h, so the request travels
 * unchanged in the BasicKanjiRequest layout; the resident
 * derives its write capacity from fn and slen.  Without the
 * 1200 extension module the request reports error 33,
 * Feature not available.  The resident image
 * has no room for a dispatch of its own beyond the shared
 * kanji call, which is why the forwarding sits here with the
 * other K-functions. */
static int KEXT_SECTION
kstr_service(struct BasicKanjiRequest __far *r)
{
    volatile unsigned long __far *sig =
        (volatile unsigned long __far *)0x12001008UL;
    int (__far *gate)(struct BasicKanjiRequest __far *) =
        (int (__far *)(struct BasicKanjiRequest __far *))0x12001014UL;
    if (*sig != 0x5836324DUL) {
        r->error = 33;
        return 0;
    }
    return gate(r);
}

static int KEXT_SECTION
kanji_service(struct BasicKanjiRequest __far *r)
{
    unsigned int pos, idx;
    int span;
    struct KChar kc;
    r->error = 0;
    r->value = 0;
    r->outlen = 0;
    if (r->fn == 0x45 || r->fn == 0x46 || r->fn == 0x4c || r->fn == 0x4d)
        return kstr_service(r);   /* JIS$, KNJ$, AKCNV$, KACNV$ */
    if (r->fn == 0x48) {                    /* KLEN */
        int total = 0;
        if (r->a1 < 0 || r->a1 > 5) { r->error = BASIC_ERR_ILLEGAL_FUNCTION; return 0; }
        pos = 0; span = 0;
        while (kscan_next(r->s, r->slen, &pos, &span, &kc)) {
            if (r->a1 == 0) total++;
            else if (r->a1 == 1 && kc.kind == 0) total++;
            else if (r->a1 == 2 && (kc.kind == 1 || kc.kind == 2)) total++;
            else if (r->a1 == 3 && kc.kind == 1) total++;
            else if (r->a1 == 4 && kc.kind == 2) total++;
            else if (r->a1 == 5 && kc.kind == 3) total++;
        }
        r->value = total;
        return 0;
    }
    if (r->fn == 0x47) {                    /* KTYPE */
        if (!r->slen || r->a1 < 1 || r->a1 > (int)r->slen) {
            r->error = BASIC_ERR_ILLEGAL_FUNCTION;
            return 0;
        }
        pos = 0; span = 0;
        {
            unsigned int p = (unsigned int)r->a1 - 1;
            while (kscan_next(r->s, r->slen, &pos, &span, &kc)) {
            if (p >= kc.start && p < kc.start + kc.len) {
                r->value = kc.kind == 3 ? 0 : kc.kind;
                return 0;
            }
            }
        }
        return 0;
    }
    if (r->fn == 0x4B) {                    /* KINSTR */
        unsigned int start = r->a1 < 1 ? 1 : (unsigned int)r->a1;
        unsigned int idx = 0;
        if (r->s2len == 0) { r->value = (int)start; return 0; }
        pos = 0; span = 0;
        for (;;) {
            unsigned int save_pos, q1, q2;
            int save_span, sp1, sp2, ok;
            struct KChar first, c1, c2;
            /* advance to the start-th real character, keeping
               the (pos, span) state just before it */
            save_pos = pos; save_span = span;
            if (!kscan_next(r->s, r->slen, &pos, &span, &first))
                break;
            if (first.kind == 3) continue;
            idx++;
            if (idx < start) continue;
            /* try a match at this character */
            q1 = save_pos; sp1 = save_span; q2 = 0; sp2 = 0;
            ok = 1;
            for (;;) {
                int have1 = kscan_real(r->s, r->slen, &q1, &sp1, &c1);
                int have2 = kscan_real(r->s2, r->s2len, &q2, &sp2, &c2);
                if (!have2) break;          /* pattern consumed */
                if (!have1 || c1.len != c2.len ||
                    r->s[c1.start] != r->s2[c2.start] ||
                    (c1.len == 2 &&
                     r->s[c1.start + 1] != r->s2[c2.start + 1])) {
                    ok = 0;
                    break;
                }
            }
            if (ok) { r->value = (int)idx; return 0; }
            /* the outer walk continues just past 'first':
               pos/span already hold that state */
        }
        r->value = 0;
        return 0;
    }
    if (r->fn == 0x49 || r->fn == 0x4A) {   /* KMID$ / KEXT$ */
        unsigned int o = 0, body = 0;
        int pairs = 0, pass;
        if (r->fn == 0x4A && r->a1 != 0 && r->a1 != 1) {
            r->error = BASIC_ERR_ILLEGAL_FUNCTION;
            return 0;
        }
        for (pass = 0; pass < 2; pass++) {
            pos = 0; span = 0; idx = 0;
            o = (pass == 1 && pairs) ? 2 : 0;
            while (kscan_next(r->s, r->slen, &pos, &span, &kc)) {
                unsigned int k;
                if (kc.kind == 3) continue;
                idx++;
                if (r->fn == 0x49) {
                    int start = r->a1 < 1 ? 1 : r->a1;
                    if ((int)idx < start) continue;
                    if (r->a2 >= 0 &&
                        (int)(idx - (unsigned int)start) >= r->a2) break;
                } else {
                    if (r->a1 == 0 && kc.kind != 0) continue;
                    if (r->a1 == 1 && kc.kind == 0) continue;
                }
                if (pass == 0) {
                    if (kc.kind != 0) pairs = 1;
                    body += kc.len;
                } else {
                    for (k = 0; k < kc.len; k++)
                        r->out[o++] = r->s[kc.start + k];
                }
            }
            if (pass == 0 && pairs) {
                r->out[0] = 0x1B; r->out[1] = 'K';
                r->out[body + 2] = 0x1B; r->out[body + 3] = 'H';
            }
        }
        r->outlen = body + (pairs ? 4 : 0);
        return 0;
    }
    r->error = 1;
    return 0;
}

/* The DATA item scanner: one item per call from the
 * (rec, pos) cursor pair, which the request carries in
 * and out.  A datum is a quoted string (a quote byte
 * inside an ESC K .. ESC H span is content, as in string
 * literals), a decimal number, or an unquoted string
 * (the raw item text).  A fractional number's value is the
 * one part not computed here: its parse is VAL's
 * double-precision evaluator, which stays resident with
 * the numeric complex, so the scanner flags the datum
 * (val_pending) and the resident gate completes the
 * number from the datum text on the way back. */

static int KEXT_SECTION
data_service(struct BasicDataRequest __far *r)
{
    const unsigned char __far *rec = r->rec;
    const unsigned char __far *pos = r->pos;
    const unsigned char __far *q;
    r->status = 0;
    r->val_pending = 0;
    for (;;) {
        if (pos) {
            const unsigned char __far *orig = pos;
            q = pos;
            while (*q == ' ' || *q == '\t' || (*q >= 1 && *q <= 0x0A)) q++;
            if (*q && *q != ':') { pos = q; break; }
            if (orig[-1] == ',' || orig[-1] == 0x91) {
                r->is_string = 1; r->text = q; r->len = 0;
                r->rec = rec; r->pos = 0; r->status = 1;
                return 0;
            }
            pos = 0;
        }
        if (!rec) { r->rec = 0; r->pos = 0; return 0; }
        {
            unsigned int link = (unsigned int)rec[0] |
                                ((unsigned int)rec[1] << 8);
            unsigned int i;
            const unsigned char __far *p = rec + 4;
            if (!link) { r->rec = 0; r->pos = 0; return 0; }
            for (i = 0; i + 4 < link; i++) {
                if (p[i] == 0xFF) break;
                if (p[i] == 0x91) { pos = p + i + 1; break; }
            }
            rec += link;
        }
    }
    q = pos;
    if (*q == '"') {
        const unsigned char __far *start = ++q;
        int span = 0;
        while (*q && (*q != '"' || span)) {
            if (q[0] == 0x1B && q[1] == 'K') { span = 1; q += 2; }
            else if (q[0] == 0x1B && q[1] == 'H') { span = 0; q += 2; }
            else q++;
        }
        r->is_string = 1;
        r->text = start;
        r->len = (unsigned int)(q - start);
        if (*q == '"') q++;
        while (*q == ' ' || *q == '\t' || (*q >= 1 && *q <= 0x0A)) q++;
        if (*q == ',') q++;
        else if (*q != 0 && *q != ':') { r->status = -1; return 0; }
        r->rec = rec; r->pos = q; r->status = 1;
        return 0;
    }
    {
        const unsigned char __far *start = q;
        const unsigned char __far *end;
        const unsigned char __far *p;
        unsigned long n = 0;
        int sign = 1, digits = 0, fractional = 0;
        while (*q && *q != ',' && *q != ':') q++;
        end = q;
        while (end > start && (end[-1] == ' ' || end[-1] == '\t' || (end[-1] >= 1 && end[-1] <= 0x0A))) end--;
        if (*q == ',') q++;
        else if (*q == ':') q = 0;
        r->text = start;
        r->len = (unsigned int)(end - start);
        p = start;
        if (p < end && (*p == '+' || *p == '-')) {
            if (*p == '-') sign = -1;
            p++;
        }
        while (p < end && *p >= '0' && *p <= '9') {
            n = n * 10UL + (unsigned long)(*p++ - '0');
            digits++;
        }
        if (p < end && *p == '.') {
            fractional = 1;
            p++;
            while (p < end && *p >= '0' && *p <= '9') {
                p++;
                digits++;
            }
        }
        if (digits && p < end && (*p == 'E' || *p == 'e' || *p == 'D' || *p == 'd')) {
            const unsigned char __far *ep = p + 1;
            int exp_digits = 0;
            if (ep < end && (*ep == '+' || *ep == '-')) ep++;
            while (ep < end && *ep >= '0' && *ep <= '9') {
                ep++;
                exp_digits++;
            }
            if (exp_digits > 0) {
                fractional = 1;
                p = ep;
            }
        }
        if (digits && p == end) {
            r->is_string = 0;
            if (fractional) {
                r->val_pending = 1;
                r->number = MBF32_ZERO;
            } else {
                r->number = data_integer_to_mbf((long)n * sign);
            }
        } else {
            r->is_string = 1;
        }
        r->rec = rec; r->pos = q; r->status = 1;
        return 0;
    }
}

/* ---- RENUM service (service 2) ---- */
static unsigned int KEXT_SECTION
renum_lookup(const struct BasicRenumRequest __far *r, unsigned int count, unsigned int old_no)
{
    unsigned int i;
    for (i = 0; i < count; i++) {
        if (r->old_no[i] == old_no) return r->new_no[i];
    }
    return old_no;
}

static int KEXT_SECTION
renum_service(struct BasicRenumRequest __far *r)
{
    unsigned char __far *p = r->prog;
    unsigned int count = 0;
    unsigned long cur;
    if (r->step == 0 || r->new_start > 65529U) {
        r->status = 1;
        return 0;
    }
    cur = r->new_start;
    /* Pass 1: build old -> new line number map */
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no;
        if (link == 0) break;
        no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if ((link & 0xFF) == 0x1A && no == 0) break;
        if (no >= r->old_start) {
            if (count >= BASIC_RENUM_MAX_LINES || cur > 65529UL) {
                r->status = 1;
                return 0;
            }
            r->old_no[count] = no;
            r->new_no[count] = (unsigned int)cur;
            count++;
            cur += r->step;
        }
        p += link;
    }
    /* Pass 2: rewrite line headers and 0x0E line-number tokens */
    p = r->prog;
    for (;;) {
        unsigned int link = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
        unsigned int no, i, end;
        int raw = 0;
        if (link == 0) break;
        no = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
        if ((link & 0xFF) == 0x1A && no == 0) break;
        no = renum_lookup(r, count, no);
        p[2] = (unsigned char)(no & 0xFF);
        p[3] = (unsigned char)(no >> 8);
        end = link;
        i = 4;
        while (i < end) {
            unsigned char c = p[i];
            if (raw) {
                if (raw == 2 && c == ':') raw = 0;
                i++;
                continue;
            }
            if (c == '"') {
                i++;
                while (i < end && p[i] != '"') i++;
                if (i < end) i++;
                continue;
            }
            if (c == 0xFF) {
                if (i + 1 < end && p[i + 1] >= 0x80 && p[i + 1] <= 0xCF) i += 2;
                else { raw = 1; i++; }
                continue;
            }
            if (c == 0x91) { raw = 2; i++; continue; }
            if (c == 0x0E && i + 2 < end) {
                unsigned int ref = (unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8);
                unsigned int mapped = renum_lookup(r, count, ref);
                p[i + 1] = (unsigned char)(mapped & 0xFF);
                p[i + 2] = (unsigned char)(mapped >> 8);
                i += 3;
                continue;
            }
            if (c == 0x0B || c == 0x0C || c == 0x1C) { i += 3; continue; }
            if (c == 0x0F) { i += 2; continue; }
            if (c == 0x1D) { i += 5; continue; }
            if (c == 0x1F) { i += 9; continue; }
            if (c >= 'A' && c <= 'Z' && i + 1 < end) {
                unsigned int len = p[i + 1];
                i += 2 + len;
                if (i < end && (p[i] == '$' || p[i] == '%' || p[i] == '!' || p[i] == '#')) i++;
                continue;
            }
            i++;
        }
        p += link;
    }
    r->status = 0;
    return 1;
}

/* ---- DRAW macro parser service (service 3) ---- */
static void KEXT_SECTION
draw_skip(const unsigned char __far *s, unsigned int len, unsigned int __far *pos)
{
    while (*pos < len && (s[*pos] == ' ' || s[*pos] == '\t' || s[*pos] == ';'))
        (*pos)++;
}

static int KEXT_SECTION
draw_int(const unsigned char __far *s, unsigned int len, unsigned int __far *pos, int *has_val, int *has_sign)
{
    int sign = 1;
    uint16_t val = 0;
    *has_val = 0;
    *has_sign = 0;
    draw_skip(s, len, pos);
    if (*pos + 1 < len && s[*pos] == '&' && (s[*pos + 1] == 'H' || s[*pos + 1] == 'h')) {
        *pos += 2;
        while (*pos < len) {
            unsigned char c = s[*pos];
            int d = (c >= '0' && c <= '9') ? (c - '0')
                  : (c >= 'A' && c <= 'F') ? (c - 'A' + 10)
                  : (c >= 'a' && c <= 'f') ? (c - 'a' + 10) : -1;
            if (d < 0) break;
            val = (uint16_t)((val << 4) | (uint16_t)d);
            (*pos)++;
            *has_val = 1;
        }
        return (int)(int16_t)val;
    }
    if (*pos < len && (s[*pos] == '+' || s[*pos] == '-')) {
        *has_sign = 1;
        if (s[*pos] == '-') sign = -1;
        (*pos)++;
    }
    while (*pos < len && s[*pos] >= '0' && s[*pos] <= '9') {
        val = (uint16_t)(val * 10u + (unsigned int)(s[*pos] - '0'));
        (*pos)++;
        *has_val = 1;
    }
    return (int)val * sign;
}

static void KEXT_SECTION
draw_rot(int angle, int *dx, int *dy)
{
    int x = *dx, y = *dy;
    if (angle == 1) { *dx = y; *dy = -x; }
    else if (angle == 2) { *dx = -x; *dy = -y; }
    else if (angle == 3) { *dx = -y; *dy = x; }
}

static int KEXT_SECTION
draw_service(struct BasicDrawMacroRequest __far *r)
{
    const unsigned char __far *s = r->text;
    unsigned int len = r->len;
    r->count = 0;
    while (r->pos < len && r->count < BASIC_DRAW_MAX_CMDS) {
        unsigned char cmd;
        int blank = 0, noreturn = 0;
        int dx = 0, dy = 0, has_val = 0, has_sign = 0, dist, nx, ny, ox, oy;
        uint8_t op = 0;
        int16_t col = r->colour;
        uint16_t cmd_start;
        draw_skip(s, len, &r->pos);
        if (r->pos >= len) break;
        cmd_start = r->pos;
        for (;;) {
            if (r->pos >= len) break;
            cmd = s[r->pos++];
            if (cmd >= 'a' && cmd <= 'z') cmd -= 32;
            if (cmd == 'B') { blank = 1; continue; }
            if (cmd == 'N') { noreturn = 1; continue; }
            break;
        }
        if (cmd == 'B' || cmd == 'N') break;
        if (cmd == 'C') {
            r->colour = (int16_t)draw_int(s, len, &r->pos, &has_val, &has_sign);
            continue;
        }
        if (cmd == 'Z') {
            r->fill_colour = (int16_t)draw_int(s, len, &r->pos, &has_val, &has_sign);
            continue;
        }
        if (cmd == 'Y') {
            r->line_style = (uint16_t)draw_int(s, len, &r->pos, &has_val, &has_sign);
            continue;
        }
        if (cmd == 'S') {
            int sc = draw_int(s, len, &r->pos, &has_val, &has_sign);
            if (has_val && sc > 0) r->scale = (int16_t)sc;
            continue;
        }
        if (cmd == 'A') {
            int an = draw_int(s, len, &r->pos, &has_val, &has_sign);
            r->angle = (int16_t)(an & 3);
            continue;
        }
        ox = r->x; oy = r->y;
        if (cmd == 'P') {
            int pcol = draw_int(s, len, &r->pos, &has_val, &has_sign);
            int bcol = pcol;
            draw_skip(s, len, &r->pos);
            if (r->pos < len && s[r->pos] == ',') {
                r->pos++;
                bcol = draw_int(s, len, &r->pos, &has_val, &has_sign);
            }
            struct BasicDrawCmd __far *c = &r->cmds[r->count++];
            c->x1 = (int16_t)ox; c->y1 = (int16_t)oy;
            c->x2 = (int16_t)bcol; c->y2 = 0;
            c->colour = (int16_t)pcol;
            c->plot = 1;
            c->op = 3;
            c->style = r->line_style;
            continue;
        }
        if (cmd == 'M' || cmd == 'W' || cmd == 'Q' || cmd == 'T') {
            int mx = draw_int(s, len, &r->pos, &has_val, &has_sign);
            int rel = (cmd != 'M') || has_sign;
            int my;
            draw_skip(s, len, &r->pos);
            if (r->pos < len && s[r->pos] == ',') r->pos++;
            my = draw_int(s, len, &r->pos, &has_val, &has_sign);
            if (rel) {
                dx = (mx * r->scale) / 4;
                dy = (my * r->scale) / 4;
                if (cmd != 'M') draw_rot(r->angle, &dx, &dy);
                nx = ox + dx; ny = oy + dy;
            } else { nx = mx; ny = my; }
            if (cmd == 'Q') op = 1;
            else if (cmd == 'T') { op = 2; col = r->fill_colour; }
        } else {
            dist = draw_int(s, len, &r->pos, &has_val, &has_sign);
            if (!has_val) dist = 1;
            dist = (dist * r->scale) / 4;
            switch (cmd) {
                case 'U': dy = -dist; break;
                case 'D': dy =  dist; break;
                case 'L': dx = -dist; break;
                case 'R': dx =  dist; break;
                case 'E': dx =  dist; dy = -dist; break;
                case 'F': dx =  dist; dy =  dist; break;
                case 'G': dx = -dist; dy =  dist; break;
                case 'H': dx = -dist; dy = -dist; break;
                default: r->status = -1; return 0;
            }
            draw_rot(r->angle, &dx, &dy);
            nx = ox + dx;
            ny = oy + dy;
        }
        if (op == 2 && !blank && r->count + 1 >= BASIC_DRAW_MAX_CMDS) {
            r->pos = cmd_start;
            break;
        }
        {
            struct BasicDrawCmd __far *c;
            if (op == 2 && !blank) {
                c = &r->cmds[r->count++];
                c->x1 = (int16_t)ox; c->y1 = (int16_t)oy;
                c->x2 = (int16_t)nx; c->y2 = (int16_t)ny;
                c->colour = r->colour;
                c->plot = 1;
                c->op = 1;
                c->style = 0xFFFF;
            }
            c = &r->cmds[r->count++];
            c->x1 = (int16_t)ox; c->y1 = (int16_t)oy;
            c->x2 = (int16_t)nx; c->y2 = (int16_t)ny;
            c->colour = col;
            c->plot = (uint8_t)(blank ? 0 : 1);
            c->op = op;
            c->style = r->line_style;
            if (!noreturn) { r->x = (int16_t)nx; r->y = (int16_t)ny; }
        }
    }
    r->status = (r->pos < len) ? 1 : 0;
    return 1;
}

/* ---- Random file I/O service (service 4: FIELD/LSET/RSET/GET/PUT) ---- */
static int KEXT_SECTION
rnd_service(struct BasicRndRequest __far *r)
{
    unsigned int i, j, cnt = *r->field_cnt;
    r->status = 0;
    if (r->op == 0) {
        *r->field_cnt = 0;
        return 1;
    }
    if (r->op == 1) {
        unsigned int off = 0;
        for (i = 0; i < cnt; i++) off += r->fields[i].len;
        if (cnt >= RND_MAX_FIELDS || off + r->width > RND_REC_SIZE) {
            r->status = 1;
            return 0;
        }
        r->fields[cnt].a = r->a;
        r->fields[cnt].b = r->b;
        r->fields[cnt].off = (unsigned char)off;
        r->fields[cnt].len = (unsigned char)r->width;
        *r->field_cnt = (unsigned char)(cnt + 1);
        return 1;
    }
    if (r->op == 2 || r->op == 3) {
        unsigned int copy = r->src_len < r->dst_len ? r->src_len : r->dst_len;
        unsigned int pad = r->dst_len - copy;
        if (r->op == 3) {
            for (i = 0; i < pad; i++) r->dst[i] = ' ';
            for (i = 0; i < copy; i++) r->dst[pad + i] = r->src[i];
        } else {
            for (i = 0; i < copy; i++) r->dst[i] = r->src[i];
            for (i = copy; i < r->dst_len; i++) r->dst[i] = ' ';
        }
        for (i = 0; i < cnt; i++) {
            if (r->fields[i].a == r->a && r->fields[i].b == r->b) {
                for (j = 0; j < r->fields[i].len; j++)
                    r->buf[r->fields[i].off + j] = (j < r->dst_len) ? r->dst[j] : ' ';
            }
        }
        return 1;
    }
    if (r->op == 4 || r->op == 5) {
        unsigned int rec = r->width ? r->width : *r->rec_pos;
        unsigned char __far *slot;
        if (rec < 1 || rec > RND_MAX_RECS) { r->status = 1; return 0; }
        slot = r->store + (rec - 1) * RND_REC_SIZE;
        if (r->op == 5) {
            for (i = 0; i < RND_REC_SIZE; i++) slot[i] = r->buf[i];
        } else {
            for (i = 0; i < RND_REC_SIZE; i++) r->buf[i] = slot[i];
        }
        *r->rec_pos = rec + 1;
        return 1;
    }
    r->status = 1;
    return 0;
}

static int disk_parse_name_at(const char __far *name, uint16_t dest_off, unsigned char *drive_out)
{
    volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
    unsigned char drive = 1;
    unsigned int n = 0, k = 0, i;
    if (name[0] >= '1' && name[0] <= '9' && name[1] == ':') {
        drive = (unsigned char)(name[0] - '0');
        n = 2;
    }
    for (i = 0; i < 9; i++) wa[dest_off + i] = ' ';
    while (name[n] && name[n] != '.') {
        unsigned char ch = (unsigned char)name[n++];
        if (ch == ' ') continue;
        if (ch >= 'a' && ch <= 'z') ch = (unsigned char)(ch - 'a' + 'A');
        if (k >= 9) return 0;
        wa[dest_off + k++] = ch;
    }
    if (name[n] == '.') {
        if (k > 6) return 0;
        n++;
        k = 6;
        while (name[n]) {
            unsigned char ch = (unsigned char)name[n++];
            if (ch == ' ') continue;
            if (ch >= 'a' && ch <= 'z') ch = (unsigned char)(ch - 'a' + 'A');
            if (k >= 9) return 0;
            wa[dest_off + k++] = ch;
        }
    }
    if (drive_out) *drive_out = drive;
    return 1;
}

static int disk_select_common(struct BasicDiskIoRequest __far *r, uint16_t *fcb_out)
{
    volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
    volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
    uint16_t fcb = words[0x050A / 2];
    unsigned char drive = 1;
    uint8_t first_char;
    uint16_t rc;
    if (!fcb || fcb > 0xFFD0u) { r->err = 53; return 0; }
    if (!disk_parse_name_at(r->fname, 0x152C, &drive)) { r->err = 56; return 0; }
    first_char = wa[0x152C];
    wa[0x152A] = 0;
    wa[0x152B] = drive;
    rc = r->c6_fn(drive, 0, 0x8000, 0x0005);
    wa[0x152C] = first_char;
    if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
    *fcb_out = fcb;
    return 1;
}

static int disk_io_getc(struct BasicDiskIoRequest __far *r)
{
    if (r->pushback >= 0) {
        int b = r->pushback;
        r->pushback = -1;
        return b;
    }
    if (r->eof) return -1;
    {
        uint16_t rc = r->c6_fn(0, r->fcb, 0, 0x0006);
        uint8_t byte = (uint8_t)(rc & 0xFFu);
        uint8_t status = (uint8_t)(rc >> 8);
        if (status == 0x37u || (status == 0u && byte == 0x1Au)) {
            r->eof = 1;
            return -1;
        }
        if (status != 0u) {
            r->err = status;
            return -1;
        }
        return (int)byte;
    }
}

static int disk_is_as(const unsigned char __far *p, unsigned int *pos)
{
    if ((p[*pos] & 0xDFu) == 'A' && p[*pos + 1] == 1 && (p[*pos + 2] & 0xDFu) == 'S') {
        *pos += 3;
        return 1;
    }
    return 0;
}

static int disk_is_output(const unsigned char __far *p, unsigned int *pos)
{
    if ((p[*pos] & 0xDFu) == 'O' && p[*pos + 1] == 5 &&
        (p[*pos + 2] & 0xDFu) == 'U' && (p[*pos + 3] & 0xDFu) == 'T' &&
        (p[*pos + 4] & 0xDFu) == 'P' && (p[*pos + 5] & 0xDFu) == 'U' &&
        (p[*pos + 6] & 0xDFu) == 'T') {
        *pos += 7;
        return 1;
    }
    return 0;
}

static int disk_is_append(const unsigned char __far *p, unsigned int *pos)
{
    if ((p[*pos] & 0xDFu) == 'A' && p[*pos + 1] == 5 &&
        (p[*pos + 2] & 0xDFu) == 'P' && (p[*pos + 3] & 0xDFu) == 'P' &&
        (p[*pos + 4] & 0xDFu) == 'E' && (p[*pos + 5] & 0xDFu) == 'N' &&
        (p[*pos + 6] & 0xDFu) == 'D') {
        *pos += 7;
        return 1;
    }
    return 0;
}

static int disk_io_service(struct BasicDiskIoRequest __far *r)
{
    r->err = 0;
    if (r->op == 18) {
        unsigned int n = 0, cap = r->cap;
        if (r->pushback >= 0 && n < cap) {
            r->buf[n++] = (unsigned char)r->pushback;
            r->pushback = -1;
        }
        while (n < cap) {
            uint16_t rc = r->c6_fn(0, r->fcb, 0, 0x0006);
            if (rc & 0xFF00u) {
                if ((rc >> 8) == 0x37) r->eof = 1;
                else r->err = (uint8_t)(rc >> 8);
                break;
            }
            r->buf[n++] = (uint8_t)rc;
        }
        r->len = (uint16_t)n;
        return n > 0 ? 1 : 0;
    }
    if (r->op == 0) {
        r->byte_out = (int16_t)disk_io_getc(r);
        return r->byte_out >= 0 ? 1 : 0;
    }
    if (r->op == 1) {
        unsigned int length = 0;
        int b = disk_io_getc(r);
        if (b < 0) {
            if (!r->err) r->err = 55;
            return 0;
        }
        for (;;) {
            if (b == '\r') {
                int next = disk_io_getc(r);
                if (next >= 0 && next != '\n') r->pushback = next;
                break;
            }
            if (b == '\n') break;
            if (length < r->cap) r->buf[length++] = (unsigned char)b;
            b = disk_io_getc(r);
            if (b < 0) {
                if (r->err) return 0;
                break;
            }
        }
        r->buf[length] = 0;
        r->len = (uint16_t)length;
        return 1;
    }
    if (r->op == 2) {
        unsigned int length = 0;
        int b;
        do {
            b = disk_io_getc(r);
            if (b < 0) {
                if (!r->err) r->err = 55;
                return 0;
            }
        } while (b == ' ' || b == '\t' || b == '\r' || b == '\n');
        if (r->is_string && b == '"') {
            for (;;) {
                b = disk_io_getc(r);
                if (b < 0 || b == '"') break;
                if (length < r->cap) r->buf[length++] = (unsigned char)b;
            }
            if (b == '"') {
                b = disk_io_getc(r);
                while (b == ' ' || b == '\t') b = disk_io_getc(r);
                if (b == '\r') {
                    int next = disk_io_getc(r);
                    if (next >= 0 && next != '\n') r->pushback = next;
                } else if (b >= 0 && b != ',' && b != '\n') {
                    r->pushback = b;
                }
            }
        } else {
            for (;;) {
                if (b == ',' || b == '\n') break;
                if (b == '\r') {
                    int next = disk_io_getc(r);
                    if (next >= 0 && next != '\n') r->pushback = next;
                    break;
                }
                if (length < r->cap) r->buf[length++] = (unsigned char)b;
                b = disk_io_getc(r);
                if (b < 0) {
                    if (r->err) return 0;
                    break;
                }
            }
            while (length && (r->buf[length - 1] == ' ' || r->buf[length - 1] == '\t'))
                length--;
        }
        r->buf[length] = 0;
        r->len = (uint16_t)length;
        return 1;
    }
    if (r->op == 3) {
        uint16_t rc = r->c6_fn(0, r->fcb, 0, 0x0001);
        if (rc & 0xFF00u) {
            r->err = (uint8_t)(rc >> 8);
            return 0;
        }
        return 1;
    }
    if (r->op >= 4 && r->op <= 7) {
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        uint16_t fcb = 0, rc;
        if (!disk_select_common(r, &fcb)) return 0;
        if (r->op == 7) { r->fcb = fcb; return 1; }
        if (r->op == 5) {
            rc = r->c6_fn(0, fcb, 0, 0x0003);
            if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
            return 1;
        }
        if (r->op == 6) {
            if (!disk_parse_name_at(r->fname2, 0x154C, 0)) { r->err = 56; return 0; }
            rc = r->c6_fn(0, fcb, 0, 0x0008);
            if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
            return 1;
        }
        if (r->fileno) fcb = (uint16_t)(fcb + (uint16_t)(r->fileno - 1) * 0x120u);
        words[0x1536 / 2] = r->fileno ? r->fileno : 1;
        words[0x1538 / 2] = fcb;
        wa[fcb + 1] = (r->mode == 'i') ? 0x49 : ((r->mode == 'o') ? 0x4F : 0x41);
        rc = r->c6_fn(0, fcb, 0, 0x0000);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        r->fcb = fcb;
        if (r->mode == 'i' || r->mode == 'a') {
            uint16_t sz = words[0x3802 / 2];
            if (wa[0x3807] != 1) {
                uint16_t k;
                for (k = 0; k < sz; k++) {
                    if (wa[0x2800 + k] == 0x1A) { sz = k; break; }
                }
            }
            r->len = sz;
        } else {
            r->len = 0;
        }
        return 1;
    }
    if (r->op == 8) {
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        uint16_t drv_tbl = words[0x0508 / 2];
        uint16_t rc, i, k = 0;
        uint8_t drive = 1;
        const char __far *p = r->fname;
        if (!drv_tbl) { r->err = 53; return 0; }
        for (i = 0; i < 9; i++) wa[0x152C + i] = '?';
        if (p && p[0]) {
            uint16_t n = 0;
            if (p[0] >= '1' && p[0] <= '9' && p[1] == ':') { drive = (uint8_t)(p[0] - '0'); n = 2; }
            if (p[n]) {
                for (i = 0; i < 9; i++) wa[0x152C + i] = ' ';
                while (p[n] && p[n] != '.') {
                    unsigned char ch = (unsigned char)p[n++];
                    if (ch == '*') { while (k < 6) wa[0x152C + k++] = '?'; }
                    else if (k < 6) {
                        if (ch >= 'a' && ch <= 'z') ch = (unsigned char)(ch - 'a' + 'A');
                        wa[0x152C + k++] = ch;
                    }
                }
                if (p[n] == '.') {
                    n++; k = 6;
                    while (p[n]) {
                        unsigned char ch = (unsigned char)p[n++];
                        if (ch == '*') { while (k < 9) wa[0x152C + k++] = '?'; }
                        else if (k < 9) {
                            if (ch >= 'a' && ch <= 'z') ch = (unsigned char)(ch - 'a' + 'A');
                            wa[0x152C + k++] = ch;
                        }
                    }
                }
            }
        }
        rc = r->c6_fn(drive, 0, 0x8000, 0x0005);
        if (!(rc & 0xFF00u)) rc = r->c6_fn(drive, drv_tbl, 0x8000, 0x0004);
        if (!(rc & 0xFF00u)) rc = r->c6_fn(0, 0, 0, 0x000A);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        return 1;
    }
    if (r->op == 11) {
        const unsigned char __far *p = r->buf;
        unsigned int pos = 0;
        uint8_t mode = 0;
        while (p[pos] >= 1 && p[pos] <= 0x0A) pos++;
        if (r->is_string) {
            if (!disk_is_as(p, &pos)) { r->err = 2; return 0; }
            r->len = (uint16_t)pos;
            return 1;
        }
        if (p[pos] != 0x9E) { r->err = 2; return 0; }
        pos++;
        while (p[pos] >= 1 && p[pos] <= 0x0A) pos++;
        if (p[pos] == 0xA7 || p[pos] == 0xE6) { pos++; mode = 'i'; }
        else if (disk_is_output(p, &pos)) mode = 'o';
        else if (disk_is_append(p, &pos)) mode = 'a';
        else { r->err = 2; return 0; }
        while (p[pos] >= 1 && p[pos] <= 0x0A) pos++;
        if (!disk_is_as(p, &pos)) { r->err = 2; return 0; }
        r->mode = mode;
        r->len = (uint16_t)pos;
        return 1;
    }
    if (r->op == 9) {
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        uint16_t fcb = 0, rc, total, off;
        unsigned char __far *base = r->buf;
        unsigned int cap = r->cap;
        if (!disk_select_common(r, &fcb)) return 0;
        words[0x1538 / 2] = fcb;
        wa[fcb + 1] = 0x49;
        rc = r->c6_fn(0, fcb, 0, 0x0000);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        total = r->c6_fn(0, fcb, 4096, 0x000D);
        r->c6_fn(0, fcb, 0, 0x0001);
        r->len = total;
        if (!base || !cap) return 1;
        for (off = 0; off + 4 < total; ) {
            volatile uint8_t __far *p = (volatile uint8_t __far *)0x00603D00UL + off;
            unsigned int length = (unsigned int)p[0] | ((unsigned int)p[1] << 8);
            unsigned int lineno = (unsigned int)p[2] | ((unsigned int)p[3] << 8);
            unsigned char __far *q = base;
            unsigned char __far *endp;
            unsigned int old = 0, used, tail, j;
            if (length < 5 || length - 4 > 256 || off + length > total) break;
            for (;;) {
                unsigned int q_link = (unsigned int)q[0] | ((unsigned int)q[1] << 8);
                unsigned int q_no;
                if (!q_link) break;
                q_no = (unsigned int)q[2] | ((unsigned int)q[3] << 8);
                if (q_no >= lineno) {
                    if (q_no == lineno) old = q_link;
                    break;
                }
                q += q_link;
            }
            endp = q;
            for (;;) {
                unsigned int q_link = (unsigned int)endp[0] | ((unsigned int)endp[1] << 8);
                if (!q_link) break;
                endp += q_link;
            }
            used = (unsigned int)(endp - base) + 2;
            tail = used - (unsigned int)(q - base) - old;
            if (used - old + length > cap) { r->err = 7; return 0; }
            if (length > old) {
                unsigned char __far *d = q + length;
                unsigned char __far *s = q + old;
                unsigned int k = tail;
                while (k) { k--; d[k] = s[k]; }
            } else if (length < old) {
                unsigned char __far *d = q + length;
                unsigned char __far *s = q + old;
                unsigned int k;
                for (k = 0; k < tail; k++) d[k] = s[k];
            }
            for (j = 0; j < length; j++) q[j] = p[j];
            off = (uint16_t)(off + length);
        }
        return 1;
    }
    if (r->op == 10) {
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        uint16_t fcb = 0, rc;
        unsigned int i;
        if (!disk_select_common(r, &fcb)) return 0;
        words[0x1538 / 2] = fcb;
        wa[fcb + 1] = 0x4F;
        wa[fcb + 0x0F] = r->mode;
        rc = r->c6_fn(0, fcb, 0, 0x0000);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        r->fcb = fcb;
        if (r->mode == 0x80) {
            for (i = 0; i < r->len; i++) wa[0x3D00 + i] = r->buf[i];
            rc = r->c6_fn(0, fcb, r->len, 0x000C);
            if (rc & 0xFF00u) {
                r->c6_fn(0, fcb, 0, 0x0001);
                r->err = (uint8_t)(rc >> 8);
                return 0;
            }
            rc = r->c6_fn(0, fcb, 0, 0x0001);
            if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        }
        return 1;
    }
    if (r->op == 14) {
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        uint16_t fcb = words[0x050A / 2], result;
        if (!disk_select_common(r, &fcb)) return 0;
        words[0x1538 / 2] = fcb;
        wa[fcb + 1] = 0x49;
        wa[fcb + 0x14] = 0;
        words[(fcb + 0x18) / 2] = 0;
        wa[fcb + 0x1D] = 0;
        wa[fcb + 0x1E] = 0;
        wa[fcb + 0x1F] = 0;
        wa[fcb + 0x22] = 0;
        wa[fcb + 0x23] = 0;
        result = r->c6_fn(0, fcb, 0, 0x0000);
        if (result & 0xFF00u) return 0;
        r->fcb = fcb;
        if (wa[fcb + 0x0F] == 0x00) { r->mode = 3; return 1; }
    }
    if (r->op == 12 || r->op == 14) {
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        uint16_t fcb = r->fcb, result;
        int protected_file = (wa[fcb + 0x0F] == 0xA0);
        if (wa[fcb + 0x0F] == 0x01) {
            uint16_t start = 0, length = 0, i;
            unsigned char __far *target;
            for (i = 0; i < 4; i++) {
                result = r->c6_fn(0, fcb, 0, 0x0006);
                if (result & 0xFF00u) return 0;
                if (i < 2) start |= (uint16_t)(uint8_t)result << (8 * i);
                else length |= (uint16_t)(uint8_t)result << (8 * (i - 2));
            }
            if (length < start) return 0;
            length = (uint16_t)(length - start);
            target = (unsigned char __far *)(((uint32_t)r->len << 16) | start);
            for (i = 0; i < length; i++) {
                result = r->c6_fn(0, fcb, 0, 0x0006);
                if (result & 0xFF00u) return 0;
                target[i] = (uint8_t)result;
            }
            result = r->c6_fn(0, fcb, 0, 0x0001);
            r->mode = 2;
            return (result & 0xFF00u) ? 0 : 1;
        }
        if (!protected_file && wa[fcb + 0x0F] != 0x80) return 0;
        {
            unsigned int pos = 0, cap = r->cap;
            unsigned char __far *dst = r->buf;
            for (;;) {
                unsigned int length, j;
                uint8_t first;
                result = r->c6_fn(0, fcb, 0, 0x0006);
                first = (uint8_t)result;
                if (first == 0x1A && (result >> 8) == 0x37) break;
                if (result & 0xFF00u) return 0;
                result = r->c6_fn(0, fcb, 0, 0x0006);
                if (first == 0x1A && (result >> 8) == 0x37) break;
                if (result & 0xFF00u) return 0;
                if (protected_file) {
                    first = (uint8_t)((first << 1) | (first >> 7));
                    result = (uint8_t)(((uint8_t)result << 1) | ((uint8_t)result >> 7));
                }
                length = first | ((unsigned int)(uint8_t)result << 8);
                if (length == 0) break;
                if (pos > cap - 2 || length < 5 || length > cap - pos - 2) return 0;
                dst[pos++] = (uint8_t)length;
                dst[pos++] = (uint8_t)(length >> 8);
                for (j = 2; j < length; j++) {
                    uint8_t ch;
                    result = r->c6_fn(0, fcb, 0, 0x0006);
                    if (result & 0xFF00u) return 0;
                    ch = (uint8_t)result;
                    dst[pos++] = protected_file ? (uint8_t)((ch << 1) | (ch >> 7)) : ch;
                }
            }
            dst[pos++] = 0;
            dst[pos] = 0;
            result = r->c6_fn(0, fcb, 0, 0x0001);
            r->mode = 1;
            return (result & 0xFF00u) ? 0 : 1;
        }
    }
    if (r->op == 13) {
        unsigned char __far *base = r->buf;
        unsigned int lo = r->len, hi = r->cap;
        unsigned int src = 0, dst = 0;
        for (;;) {
            unsigned int link = (unsigned int)base[src] | ((unsigned int)base[src + 1] << 8);
            unsigned int no;
            if (!link) break;
            no = (unsigned int)base[src + 2] | ((unsigned int)base[src + 3] << 8);
            if (no < lo || no > hi) {
                if (dst != src) {
                    unsigned int k;
                    for (k = 0; k < link; k++) base[dst + k] = base[src + k];
                }
                dst += link;
            }
            src += link;
        }
        base[dst] = 0;
        base[dst + 1] = 0;
        return 1;
    }
    if (r->op == 15) {
        uint16_t fcb, rc, start = 0, end = 0, len, i;
        unsigned char __far *target;
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        if (!disk_select_common(r, &fcb)) return 0;
        words[0x1538 / 2] = fcb;
        wa[fcb + 1] = 0x49;
        rc = r->c6_fn(0, fcb, 0, 0x0000);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        if (wa[fcb + 0x0F] != 0x01) {
            r->c6_fn(0, fcb, 0, 0x0001);
            r->err = 53;
            return 0;
        }
        for (i = 0; i < 4; i++) {
            rc = r->c6_fn(0, fcb, 0, 0x0006);
            if (rc & 0xFF00u) { r->c6_fn(0, fcb, 0, 0x0001); r->err = (uint8_t)(rc >> 8); return 0; }
            if (i < 2) start |= (uint16_t)(uint8_t)rc << (8 * i);
            else end |= (uint16_t)(uint8_t)rc << (8 * (i - 2));
        }
        if (end < start) { r->c6_fn(0, fcb, 0, 0x0001); r->err = 64; return 0; }
        len = (uint16_t)(end - start);
        if (!r->mode) r->cap = start;
        target = (unsigned char __far *)(((uint32_t)r->len << 16) | r->cap);
        for (i = 0; i < len; i++) {
            rc = r->c6_fn(0, fcb, 0, 0x0006);
            if (rc & 0xFF00u) { r->c6_fn(0, fcb, 0, 0x0001); r->err = (uint8_t)(rc >> 8); return 0; }
            target[i] = (uint8_t)rc;
        }
        rc = r->c6_fn(0, fcb, 0, 0x0001);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        return 1;
    }
    if (r->op == 16) {
        uint16_t fcb, rc, off = r->cap, blen = r->fcb, end = (uint16_t)(off + blen), i;
        unsigned char __far *src = (unsigned char __far *)(((uint32_t)r->len << 16) | off);
        uint8_t hdr[4];
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *wa = (volatile uint8_t __far *)0x00600000UL;
        if (!disk_select_common(r, &fcb)) return 0;
        words[0x1538 / 2] = fcb;
        wa[fcb + 1] = 0x4F;
        wa[fcb + 0x0F] = 0x01;
        rc = r->c6_fn(0, fcb, 0, 0x0000);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        hdr[0] = (uint8_t)(off & 0xFFu);
        hdr[1] = (uint8_t)(off >> 8);
        hdr[2] = (uint8_t)(end & 0xFFu);
        hdr[3] = (uint8_t)(end >> 8);
        for (i = 0; i < 4; i++) {
            rc = r->c6_fn(hdr[i], fcb, 0, 0x0007);
            if (rc & 0xFF00u) { r->c6_fn(0, fcb, 0, 0x0001); r->err = (uint8_t)(rc >> 8); return 0; }
        }
        for (i = 0; i < blen; i++) {
            rc = r->c6_fn(src[i], fcb, 0, 0x0007);
            if (rc & 0xFF00u) { r->c6_fn(0, fcb, 0, 0x0001); r->err = (uint8_t)(rc >> 8); return 0; }
        }
        rc = r->c6_fn(0, fcb, 0, 0x0001);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        return 1;
    }
    if (r->op == 17) {
        unsigned int li = 0;
        for (;;) {
            uint16_t rc = r->c6_fn(0, r->fcb, 0, 0x0006);
            uint8_t ch = (uint8_t)rc;
            if ((ch == 0x1A && (rc >> 8) == 0x37) || (rc & 0xFF00u)) {
                r->buf[li] = 0;
                r->len = (uint16_t)li;
                r->mode = li ? 2 : 0;
                return 1;
            }
            if (ch == '\r') continue;
            if (ch == '\n') {
                r->buf[li] = 0;
                r->len = (uint16_t)li;
                r->mode = 1;
                return 1;
            }
            if (li < 254) r->buf[li++] = ch;
        }
    }
    r->err = 2;
    return 0;
}

static void list_put(struct BasicListRequest __far *r, int ch)
{
    if (r->len < r->cap) r->out[r->len++] = (unsigned char)ch;
}

static void list_unum_cb(struct BasicListRequest __far *r, unsigned int n)
{
    char buf[6];
    int k = 0;
    do { buf[k++] = (char)('0' + (n % 10u)); n /= 10u; } while (n);
    while (k--) list_put(r, buf[k]);
}

static void list_num_cb(struct BasicListRequest __far *r, int n)
{
    unsigned int u;
    if (n < 0) { list_put(r, '-'); u = (unsigned int)(-(long)n); }
    else u = (unsigned int)n;
    list_unum_cb(r, u);
}

static void list_hex_cb(struct BasicListRequest __far *r, unsigned int n)
{
    int started = 0, s;
    for (s = 12; s >= 0; s -= 4) {
        unsigned int d = (n >> s) & 0xFu;
        if (d || started || s == 0) {
            started = 1;
            list_put(r, (int)(d < 10 ? ('0' + d) : ('A' + d - 10)));
        }
    }
}

static void list_oct_cb(struct BasicListRequest __far *r, unsigned int v)
{
    int shift = 15;
    list_put(r, '&'); list_put(r, 'O');
    while (shift && !(v >> shift)) shift -= 3;
    do {
        list_put(r, '0' + ((v >> shift) & 7));
        shift -= 3;
    } while (shift >= 0);
}

static int list_tab_find(struct BasicListRequest __far *r, const unsigned char __far *tab, unsigned char tok)
{
    const unsigned char __far *k = tab;
    for (;;) {
        unsigned char t = *k++, n = *k++;
        if (n == 0) return 0;
        if (t == tok) {
            unsigned char i;
            for (i = 0; i < n; i++) list_put(r, k[i]);
            return 1;
        }
        k += n;
    }
}

/* Print a token's name: the ROM table first, then the dynamically
   registered DISK-BASIC table (Issue #284) when the disk_ext
   module is loaded; <<?>> when neither knows the token. */
static void list_name_cb(struct BasicListRequest __far *r, unsigned char tok, int func,
                         const unsigned char __far *dkw, const unsigned char __far *dfn)
{
    const unsigned char __far *tab = func ? r->functab : r->kwtab;
    const unsigned char __far *dtab = func ? dfn : dkw;
    if (list_tab_find(r, tab, tok)) return;
    if (dtab && list_tab_find(r, dtab, tok)) return;
    list_put(r, '<'); list_put(r, '?'); list_put(r, '>');
}

static int list_service(struct BasicListRequest __far *r)
{
    /* Dynamically registered DISK-BASIC tables (Issue #284), read
       from the disk_ext module header while M26D is loaded. */
    const unsigned char __far *dkw = 0;
    const unsigned char __far *dfn = 0;
    if (*(volatile uint32_t __far *)0x14000000UL == 0x4436324DUL) {
        volatile uint16_t __far *hdr = (volatile uint16_t __far *)0x1400000CUL;
        dkw = (const unsigned char __far *)(0x14000000UL + hdr[0]);
        dfn = (const unsigned char __far *)(0x14000000UL + hdr[1]);
    }
    const unsigned char __far *p = r->p;
    unsigned int len = r->total, i = r->pos;
    int raw = (r->pos && i > 0 && p[i - 1] == 0x91) ? 2 : 0;
    r->len = 0;
    while (i < len) {
        unsigned char c = p[i];
        if (raw) {
            if (i == len - 1) { list_put(r, '\n'); return 1; }
            if (raw == 2 && c == 0 && p[i + 1] == '\'') {
                list_put(r, '\'');
                for (i++; i < len - 1; i++) list_put(r, p[i]);
                list_put(r, '\n');
                return 1;
            }
            list_put(r, c); i++; continue;
        }
        if (c == 0) {
            if (i == len - 1) { list_put(r, '\n'); return 1; }
            list_put(r, '\'');
            for (i++; i < len - 1; i++) list_put(r, p[i]);
            list_put(r, '\n');
            return 1;
        }
        if (c >= 0x01 && c <= 0x08) { int k; for (k = 0; k < c; k++) list_put(r, ' '); i++; continue; }
        if (c == 0x09) { list_put(r, '\t'); i++; continue; }
        if (c == 0x0A) { int k; for (k = 0; k < 10; k++) list_put(r, ' '); i++; continue; }
        if (c == 0x0B) { list_oct_cb(r, (unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0C) { list_put(r, '&'); list_put(r, 'H'); list_hex_cb(r, (unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0E) { list_unum_cb(r, (unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8)); i += 3; continue; }
        if (c == 0x0F) { list_unum_cb(r, p[i + 1]); i += 2; continue; }
        if (c >= 0x10 && c <= 0x1A) { list_unum_cb(r, c - 0x10); i++; continue; }
        if (c == 0x1C) { list_num_cb(r, (int)(short)((unsigned int)p[i + 1] | ((unsigned int)p[i + 2] << 8))); i += 3; continue; }
        if (c == 0x1D || c == 0x1F) {
            r->pos = i;
            return 2;
        }
        if (c == '"') {
            int span = 0;
            list_put(r, '"'); i++;
            while (i < len) {
                unsigned char s = p[i];
                if (s == 0 && !span) break;
                if (s == '"' && !span) { list_put(r, '"'); i++; break; }
                list_put(r, s);
                if (s == 0x1B && i + 1 < len && p[i + 1] == 'K') span = 1;
                else if (s == 0x1B && i + 1 < len && p[i + 1] == 'H') span = 0;
                i++;
            }
            continue;
        }
        if (c == 0xFF) {
            unsigned char nx = (i + 1 < len) ? p[i + 1] : 0;
            if (nx >= 0x80 && nx <= 0xCF) { list_name_cb(r, (unsigned char)(nx - 0x80), 1, dkw, dfn); i += 2; continue; }
            list_put(r, 'R'); list_put(r, 'E'); list_put(r, 'M'); raw = 1; i++; continue;
        }
        if (c >= 0x80) {
            list_name_cb(r, c, 0, dkw, dfn);
            if (c == 0x91) raw = 2;
            i++; continue;
        }
        if (c >= 'A' && c <= 'Z') {
            unsigned char cnt = p[i + 1];
            unsigned int j;
            list_put(r, c);
            for (j = 0; j < cnt; j++) list_put(r, p[i + 2 + j]);
            j = i + 2 + cnt;
            if (j < len && (p[j] == '$' || p[j] == '%' || p[j] == '!' || p[j] == '#')) { list_put(r, p[j]); j++; }
            i = j;
            continue;
        }
        list_put(r, c); i++;
    }
    list_put(r, '\n');
    return 1;
}

static mbf64_t k64_bin(int svc, mbf64_t a, mbf64_t b, uint8_t *ovf)
{
    struct BasicMbfRequest req;
    req.left.wide = a;
    req.right.wide = b;
    req.overflow = 0;
    ow_gate_0000(svc, (void __far *)&req);
    if (ovf && req.overflow) *ovf = 1;
    return req.left.wide;
}

static mbf64_t k64_add(mbf64_t a, mbf64_t b) { return k64_bin(BASIC_NUM_SVC_MBF64_ADD, a, b, 0); }
static mbf64_t k64_sub(mbf64_t a, mbf64_t b) { return k64_bin(BASIC_NUM_SVC_MBF64_SUB, a, b, 0); }
static mbf64_t k64_mul(mbf64_t a, mbf64_t b) { return k64_bin(BASIC_NUM_SVC_MBF64_MUL, a, b, 0); }
static mbf64_t k64_div(mbf64_t a, mbf64_t b) { return k64_bin(BASIC_NUM_SVC_MBF64_DIV, a, b, 0); }

static int k64_cmp(mbf64_t a, mbf64_t b)
{
    struct BasicMbfRequest req;
    req.left.wide = a;
    req.right.wide = b;
    ow_gate_0000(BASIC_NUM_SVC_MBF64_CMP, (void __far *)&req);
    return req.left.comparison;
}

static mbf64_t k64_from_i32(int32_t v)
{
    struct BasicMbfRequest req;
    req.left.signed32 = v;
    ow_gate_0000(BASIC_NUM_SVC_MBF64_FROM_I32, (void __far *)&req);
    return req.left.wide;
}

static int32_t k64_to_i32(mbf64_t v)
{
    struct BasicMbfRequest req;
    req.left.wide = v;
    ow_gate_0000(BASIC_NUM_SVC_MBF64_TO_I32, (void __far *)&req);
    return req.left.signed32;
}

static mbf64_t k64_scale_exp(mbf64_t v, int delta, uint8_t *err)
{
    int e;
    if (mbf64_is_zero(v)) return MBF64_ZERO;
    e = (int)(v >> 56) + delta;
    if (e <= 0) return MBF64_ZERO;
    if (e > 255) { if (err) *err = 6; return MBF64_ZERO; }
    return (v & 0x00FFFFFFFFFFFFFFULL) | ((uint64_t)(uint8_t)e << 56);
}

static mbf64_t k64_sqr(mbf64_t x, uint8_t *err)
{
    int e, half_e, i;
    mbf64_t m, y;
    if (mbf64_is_neg(x)) { *err = 5; return MBF64_ZERO; }
    if (mbf64_is_zero(x)) return MBF64_ZERO;
    e = (int)(x >> 56) - 129;
    half_e = (e >= 0) ? (e / 2) : ((e - 1) / 2);
    m = k64_scale_exp(x, -2 * half_e, 0);
    y = k64_mul(k64_add(m, MBF64_ONE), MBF64_HALF);
    for (i = 0; i < 6; i++)
        y = k64_mul(k64_add(y, k64_div(m, y)), MBF64_HALF);
    return k64_scale_exp(y, half_e, err);
}

static mbf64_t k64_exp(mbf64_t x, uint8_t *err)
{
    /* ln(2) = 0x80317217F7D1CF7AULL, 1/ln(2) = 0x8138AA3B295C17F0ULL */
    const mbf64_t ln2 = 0x80317217F7D1CF7AULL;
    const mbf64_t inv_ln2 = 0x8138AA3B295C17F0ULL;
    const mbf64_t max_x = 0x87300A23E3B6C000ULL; /* ~88.029 */
    const mbf64_t min_x = 0x87B2666666666666ULL; /* ~-89.2 */
    int32_t k;
    mbf64_t r, term, sum, kf;
    int i;
    if (k64_cmp(x, max_x) > 0) { *err = 6; return MBF64_ZERO; }
    if (k64_cmp(x, min_x) < 0) return MBF64_ZERO;
    kf = k64_mul(x, inv_ln2);
    kf = k64_add(kf, mbf64_is_neg(kf) ? mbf64_neg(MBF64_HALF) : MBF64_HALF);
    k = k64_to_i32(kf);
    r = k64_sub(x, k64_mul(k64_from_i32(k), ln2));
    sum = MBF64_ONE;
    term = MBF64_ONE;
    for (i = 1; i <= 18; i++) {
        term = k64_div(k64_mul(term, r), k64_from_i32(i));
        sum = k64_add(sum, term);
    }
    return k64_scale_exp(sum, (int)k, err);
}

static mbf64_t k64_log(mbf64_t x, uint8_t *err)
{
    const mbf64_t ln2 = 0x80317217F7D1CF7AULL;
    const mbf64_t sqrt2 = 0x813504F333F9DE65ULL;
    int k, i;
    mbf64_t m, u, u2, term, sum;
    if (mbf64_is_zero(x) || mbf64_is_neg(x)) { *err = 5; return MBF64_ZERO; }
    k = (int)(x >> 56) - 129;
    m = (x & 0x00FFFFFFFFFFFFFFULL) | (129ULL << 56);
    if (k64_cmp(m, sqrt2) > 0) {
        m = k64_scale_exp(m, -1, 0);
        k++;
    }
    u = k64_div(k64_sub(m, MBF64_ONE), k64_add(m, MBF64_ONE));
    u2 = k64_mul(u, u);
    sum = MBF64_ZERO;
    term = u;
    for (i = 1; i <= 23; i += 2) {
        sum = k64_add(sum, k64_div(term, k64_from_i32(i)));
        term = k64_mul(term, u2);
    }
    sum = k64_scale_exp(sum, 1, 0);
    if (k != 0) sum = k64_add(sum, k64_mul(k64_from_i32(k), ln2));
    return sum;
}

static mbf64_t k64_sin_cos(mbf64_t x, int is_cos)
{
    const mbf64_t pi2 = 0x81490FDAA22168C2ULL;
    const mbf64_t inv_pi2 = 0x8022F9836E4E4418ULL;
    mbf64_t kf, r, r2, term, sum;
    int32_t k;
    int q, i, use_cos;
    kf = k64_mul(x, inv_pi2);
    kf = k64_add(kf, mbf64_is_neg(kf) ? mbf64_neg(MBF64_HALF) : MBF64_HALF);
    k = k64_to_i32(kf);
    r = k64_sub(x, k64_mul(k64_from_i32(k), pi2));
    if (is_cos) k++;
    q = (int)(k & 3);
    use_cos = (q & 1);
    r2 = k64_mul(r, r);
    if (use_cos) {
        sum = MBF64_ONE;
        term = MBF64_ONE;
        for (i = 1; i <= 10; i++) {
            term = mbf64_neg(k64_div(k64_mul(term, r2), k64_from_i32((2 * i - 1) * (2 * i))));
            sum = k64_add(sum, term);
        }
    } else {
        sum = r;
        term = r;
        for (i = 1; i <= 10; i++) {
            term = mbf64_neg(k64_div(k64_mul(term, r2), k64_from_i32((2 * i) * (2 * i + 1))));
            sum = k64_add(sum, term);
        }
    }
    return (q >= 2) ? mbf64_neg(sum) : sum;
}

static mbf64_t k64_atn(mbf64_t x)
{
    const mbf64_t pi2 = 0x81490FDAA22168C2ULL;
    const mbf64_t pi6 = 0x80060A91C16B9B2CULL;
    const mbf64_t sqrt3 = 0x815DB3D742C26554ULL;
    const mbf64_t tan_pi12 = 0x7F0930A2F4F66AB2ULL;
    int neg = mbf64_is_neg(x), recip = 0, hi = 0, i;
    mbf64_t x2, term, sum;
    x = mbf64_abs(x);
    if (k64_cmp(x, MBF64_ONE) > 0) {
        x = k64_div(MBF64_ONE, x);
        recip = 1;
    }
    if (k64_cmp(x, tan_pi12) > 0) {
        x = k64_div(k64_sub(k64_mul(x, sqrt3), MBF64_ONE), k64_add(x, sqrt3));
        hi = 1;
    }
    x2 = k64_mul(x, x);
    sum = MBF64_ZERO;
    term = x;
    for (i = 1; i <= 31; i += 2) {
        mbf64_t add = k64_div(term, k64_from_i32(i));
        sum = ((i & 2) != 0) ? k64_sub(sum, add) : k64_add(sum, add);
        term = k64_mul(term, x2);
    }
    if (hi) sum = k64_add(pi6, sum);
    if (recip) sum = k64_sub(pi2, sum);
    return neg ? mbf64_neg(sum) : sum;
}

static int dbl_math_service(struct BasicDblMathRequest __far *r)
{
    volatile uint16_t __far *ivt = (volatile uint16_t __far *)0x00000318UL;
    uint8_t err = 0;
    mbf64_t arg = *r->val, res = MBF64_ZERO;
    if (ivt[1] == 0 || ivt[1] == 0x9000 || !r->err) { r->err = -1; return 1; }
    switch (r->fn) {
    case 0xBA: res = k64_sqr(arg, &err); break;
    case 0xA0: res = k64_exp(arg, &err); break;
    case 0xAA: res = k64_log(arg, &err); break;
    case 0xBB: res = k64_sin_cos(arg, 0); break;
    case 0x9B: res = k64_sin_cos(arg, 1); break;
    case 0xBF: {
        mbf64_t c = k64_sin_cos(arg, 1);
        if (mbf64_is_zero(c)) { err = 6; break; }
        res = k64_div(k64_sin_cos(arg, 0), c);
        break;
    }
    case 0x91: res = k64_atn(arg); break;
    default: err = 5; break;
    }
    r->err = (err == 6) ? -3 : (err == 5) ? -4 : 0;
    *r->val = res;
    return err ? 1 : 0;
}

/* Called by the far entry at F800:3000. */
/* Issue #307: the DISK-mode interpreter-top reservation for
 * the resident FEP engine block, published from
 * basic_cold_continue before the resident start service runs.
 * In DISK mode only, lower the published top (0060:1402h and
 * its 1404h mirror) by 1C0h paragraphs (7,168 bytes) and
 * publish the reserved block's segment at 0060:1430h; the
 * resident sets the presence flag at 0060:1432h once the FEP
 * engine has loaded.  The block must stay below 9000h (the
 * ROM bank's RAM copy lives there) and above the DISK
 * array-heap base (3600h); when it cannot, the cells stay
 * zero and input runs without the FEP.  Pure cell writes, no
 * I/O: safe while bank 2 is paged in. */
static int fep_reserve_service(struct BasicFepReserveRequest __far *r)
{
    uint16_t fep_top, fep_seg;
    if (!(r->flags & 0x40) || !r->buffer_end) return 0;
    fep_top = r->buffer_end < 0x9000 ? r->buffer_end : 0x9000;
    fep_seg = (uint16_t)(fep_top - 0x01C0);
    if (fep_seg > 0x3600) {
        *(volatile uint16_t __far *)0x00601402UL = fep_seg;
        *(volatile uint16_t __far *)0x00601404UL = fep_seg;
        *(volatile uint16_t __far *)0x00601430UL = fep_seg;
    }
    return 0;
}

/* The Bytes free computation behind entry.c's out_free_bytes
 * (the main bank is full).  Mirrors basic_ram_end_seg() and
 * the out_free_bytes arithmetic exactly; the caller prints
 * the returned total.  Pure cell reads, no I/O. */
static int free_bytes_service(struct BasicFreeBytesRequest __far *r)
{
    uint16_t prog_seg = *(volatile uint16_t __far *)0x00601410UL;
    uint16_t heap_base = (uint16_t)(prog_seg + 0x2000u);
    uint16_t end = *(volatile uint16_t __far *)0x00601402UL;
    uint32_t array_free;
    if (!end) {
        uint8_t k = (uint8_t)(*(volatile uint8_t __far *)0x00000501UL & 7u);
        end = k ? (uint16_t)(0x2000u * (1u + k)) : 0x9000u;
    }
    if (end > 0x9000u) end = 0x9000u;
    array_free = (end > heap_base) ? ((uint32_t)(end - heap_base) << 4) : 0UL;
    r->total = (uint32_t)*(volatile uint16_t __far *)0x00601580UL
        + 63488UL + array_free;
    return 0;
}

/* Service 11: Flat-unit KI/KO line editor (bank 2, preserves bank 7
 * fixed entry F800:611Eh).
 *
 * All editing (INS, OVR, BS, DEL, LEFT, RIGHT) operates on a flat
 * array of logical characters (uint16_t: <0x100 = ASCII byte,
 * >=0x100 = JIS X 0208 pair (b1 << 8) | b2) and re-encodes back into
 * minimal, well-formed ESC 'K' .. ESC 'H' spans.  ESC 'K' / ESC 'H'
 * wrappers can never be split or corrupted mid-edit. */
#define KIKO_MAX_UNITS 128
#define KIKO_ST_ESC    0x00601434UL
#define KIKO_ST_SPAN   0x00601435UL
#define KIKO_ST_HAVE1  0x00601436UL
#define KIKO_ST_FIRST  0x00601437UL

static int kiko_has_esc(const unsigned char __far *buf, unsigned int len)
{
    unsigned int i;
    for (i = 0; i < len; i++)
        if (buf[i] == 0x1B) return 1;
    return 0;
}

static uint16_t kiko_tv_cell(int x, int y)
{
    volatile uint16_t __far *chars = (volatile uint16_t __far *)0xA0000000UL;
    return chars[y * 80 + x];
}

static int kiko_is_wide_kanji(uint16_t w)
{
    uint8_t ku;
    if (!(w >> 8)) return 0;
    ku = (uint8_t)((w & 0x7Fu) + 0x20u);
    return !(ku >= 0x29 && ku <= 0x2B);
}

static unsigned int kiko_unit_width(uint16_t u)
{
    if (u >= 0x100u) {
        uint8_t b1 = (uint8_t)(u >> 8);
        return (b1 >= 0x29 && b1 <= 0x2B) ? 1u : 2u;
    }
    return 1u;
}

static void kiko_decode(const unsigned char __far *buf, unsigned int len,
                        unsigned int cur, uint16_t *units,
                        unsigned int *out_n, unsigned int *out_ucur)
{
    unsigned int i = 0, n = 0, ucur = 0;
    int span = 0, got_cur = 0;
    while (i < len && n < KIKO_MAX_UNITS) {
        if (!got_cur && i >= cur) { ucur = n; got_cur = 1; }
        if (buf[i] == 0x1B && i + 1 < len &&
            (buf[i + 1] == 'K' || buf[i + 1] == 'H')) {
            span = (buf[i + 1] == 'K');
            i += 2;
            continue;
        }
        if (span && i + 1 < len) {
            units[n++] = (uint16_t)(((uint16_t)buf[i] << 8) | buf[i + 1]);
            i += 2;
        } else {
            units[n++] = (uint16_t)buf[i];
            i++;
        }
    }
    if (!got_cur) ucur = n;
    *out_n = n;
    *out_ucur = ucur;
}

static int kiko_encode(const uint16_t *units, unsigned int n,
                       unsigned int ucur, unsigned char __far *buf,
                       unsigned int max, unsigned int *out_len,
                       unsigned int *out_cur)
{
    unsigned int i, out = 0, cur = 0;
    int span = 0;
    for (i = 0; i < n; i++) {
        uint16_t u = units[i];
        if (i == ucur) cur = out;
        if (u >= 0x100u) {
            if (!span) {
                if (out + 2 > max) return 0;
                buf[out++] = 0x1B;
                buf[out++] = 'K';
                span = 1;
            }
            if (out + 2 > max) return 0;
            buf[out++] = (unsigned char)(u >> 8);
            buf[out++] = (unsigned char)(u & 0xFFu);
        } else {
            if (span) {
                if (out + 2 > max) return 0;
                buf[out++] = 0x1B;
                buf[out++] = 'H';
                span = 0;
            }
            if (out + 1 > max) return 0;
            buf[out++] = (unsigned char)u;
        }
    }
    if (ucur >= n) cur = out;
    if (span) {
        if (out + 2 > max) return 0;
        buf[out++] = 0x1B;
        buf[out++] = 'H';
        if (ucur >= n) cur = out;
    }
    *out_len = out;
    *out_cur = cur;
    return 1;
}

static void kiko_calc_xy(const uint16_t *units, unsigned int ucur,
                         int ox, int oy, int *cx, int *cy)
{
    int col = oy * 80 + ox;
    unsigned int i;
    for (i = 0; i < ucur; i++) col += (int)kiko_unit_width(units[i]);
    if (col < 0) col = 0;
    if (col >= 24 * 80) col = 24 * 80 - 1;
    *cx = col % 80;
    *cy = col / 80;
}

/* Adopt a roamed line directly from TVRAM into a flat unit array,
 * properly skipping kanji right-half cells (w | 0x80) and leaving
 * the caller to re-encode with well-formed ESC 'K' .. ESC 'H'. */
static int kiko_line_home(int y)
{
    while (y > 0) {
        uint16_t w = kiko_tv_cell(79, y - 1);
        if ((w >> 8) == 0 && ((w & 0xFFu) == 0 || (w & 0xFFu) == 0x20))
            break;
        y--;
    }
    return y;
}

static void kiko_adopt_units(struct BasicColdEditorEdit __far *req,
                             uint16_t *units, unsigned int *out_n,
                             unsigned int *out_ucur)
{
    int home = kiko_line_home(req->cy);
    int y = home, x = 0, skip_first = 0;
    int target_col = (req->cy - home) * 80 + req->cx;
    unsigned int n = 0, trimmed = 0, ucur = 0;
    int cur_col = 0, got_cur = 0;

    for (;;) {
        while (x < 80 && n < KIKO_MAX_UNITS) {
            uint16_t w = kiko_tv_cell(x, y);
            if (skip_first) { skip_first = 0; x++; continue; }
            if (!got_cur && cur_col >= target_col) {
                ucur = n;
                got_cur = 1;
            }
            if (w >> 8) {
                uint16_t u = (uint16_t)((((w & 0x7Fu) + 0x20u) << 8) | (w >> 8));
                units[n++] = u;
                trimmed = n;
                cur_col += (int)kiko_unit_width(u);
                x++;
                if (x < 80 && kiko_tv_cell(x, y) == (w | 0x80u)) x++;
                else if (x == 80 && y < 23 &&
                         kiko_tv_cell(0, y + 1) == (w | 0x80u)) skip_first = 1;
            } else {
                uint8_t ch = (uint8_t)(w & 0xFFu);
                if (ch == 0) ch = 0x20;
                units[n++] = ch;
                if (ch != 0x20) trimmed = n;
                cur_col++;
                x++;
            }
        }
        if (n >= KIKO_MAX_UNITS || y == 23) break;
        {
            uint16_t last = kiko_tv_cell(79, y);
            if ((last >> 8) == 0 && ((last & 0xFFu) == 0 || (last & 0xFFu) == 0x20))
                break;
        }
        y++;
        x = 0;
    }
    if (!got_cur || ucur > trimmed) ucur = trimmed;
    req->home_row = home;
    req->ox = 0;
    req->oy = home;
    *out_n = trimmed;
    *out_ucur = ucur;
}

static int kiko_row_has_kanji(int y)
{
    int home = kiko_line_home(y);
    int x;
    for (;;) {
        for (x = 0; x < 80; x++)
            if (kiko_tv_cell(x, home) >> 8) return 1;
        if (home == 23) break;
        {
            uint16_t last = kiko_tv_cell(79, home);
            if ((last >> 8) == 0 && ((last & 0xFFu) == 0 || (last & 0xFFu) == 0x20))
                break;
        }
        home++;
    }
    return 0;
}

static int kiko_edit_service(struct BasicColdEditorEdit __far *req)
{
    uint16_t units[KIKO_MAX_UNITS];
    unsigned int n, ucur, new_len, new_cur, j;
    int c = req->key;
    int is_fep_byte = ((c & ~0xFF) == 0x100);
    int in_field = (req->cy > req->oy ||
                    (req->cy == req->oy && req->cx >= req->ox));
    int has_unit = 0;
    int adopted = 0;
    uint16_t unit = 0;

    /* Reset FEP byte-assembly state on any non-FEP key. */
    if (!is_fep_byte) {
        *(volatile uint8_t __far *)KIKO_ST_ESC = 0;
        *(volatile uint8_t __far *)KIKO_ST_SPAN = 0;
        *(volatile uint8_t __far *)KIKO_ST_HAVE1 = 0;
    }

    /* Screen-level kanji skip on LEFT/RIGHT even outside the active buffer
     * (e.g. moving across previously printed or LISTed kanji lines). */
    if ((c == 0x1C || c == 0x1D) &&
        (!in_field || !kiko_has_esc(req->buf, req->len))) {
        int col = req->cy * 80 + req->cx;
        int delta = 0;
        if (c == 0x1C && col < 24 * 80 - 1) {
            uint16_t w = kiko_tv_cell(req->cx, req->cy);
            delta = (kiko_is_wide_kanji(w) && col + 2 < 24 * 80) ? 2 : 1;
        } else if (c == 0x1D && col > 0) {
            if (req->cx == 0 && req->cy > 0) {
                /* Wrap to end of previous line's visible content (last non-blank cell + 1). */
                int py = req->cy - 1;
                int x = 79;
                while (x >= 0) {
                    uint16_t w = kiko_tv_cell(x, py);
                    if ((w >> 8) != 0 || ((w & 0xFFu) != 0 && (w & 0xFFu) != 0x20))
                        break;
                    x--;
                }
                {
                    int nx = (x < 0) ? 0 : (x < 79 ? x + 1 : 79);
                    req->cx = nx;
                    req->cy = py;
                    req->cur = (unsigned int)((int)req->cur + (py * 80 + nx - col));
                    req->echo_char = 0;
                    req->echo_triples = 0;
                    req->done = 0;
                    req->redraw_tail = 0;
                    req->tail_clear = 0;
                    req->cursor_set = 1;
                    return 1;
                }
            } else {
                uint16_t prev = kiko_tv_cell((col - 1) % 80, (col - 1) / 80);
                delta = (kiko_is_wide_kanji(prev) && (prev & 0x80u) && col >= 2) ? -2 : -1;
            }
        }
        if (delta) {
            col += delta;
            req->cx = col % 80;
            req->cy = col / 80;
            req->cur = (unsigned int)((int)req->cur + delta);
            req->echo_char = 0;
            req->echo_triples = 0;
            req->done = 0;
            req->redraw_tail = 0;
            req->tail_clear = 0;
            req->cursor_set = 1;
            return 1;
        }
        return 0;
    }

    /* Adopt a roamed line containing kanji whenever editing or submitting it,
     * so cold.c's editor_adopt() never emits raw unbracketed JIS bytes. */
    {
        int field_home = kiko_line_home(req->field / 80);
        int cur_home = kiko_line_home(req->cy);
        int is_submit = (c == '\r' || (req->lf_submits && c == '\n'));
        int is_edit = (is_fep_byte || c == 0x08 || c == 0x7F ||
                       (c >= 0x20 && c != 0x7F) || c == 0x09 || is_submit);
        if (cur_home != field_home && req->home_row != cur_home &&
            is_edit && kiko_row_has_kanji(req->cy)) {
            kiko_adopt_units(req, units, &n, &ucur);
            adopted = 1;
            in_field = 1;
        }
    }

    if (!adopted && !in_field) return 0;
    if (!adopted && !is_fep_byte && !kiko_has_esc(req->buf, req->len)) return 0;

    req->echo_char = 0;
    req->echo_triples = 0;
    req->cursor_set = 0;
    req->done = 0;
    req->redraw_tail = 0;
    req->tail_clear = 0;

    if (c == '\r' || (req->lf_submits && c == '\n')) {
        /* Only reached when adopted == 1 (roamed kanji line submitted). */
        if (!kiko_encode(units, n, ucur, req->buf, req->max, &new_len, &new_cur))
            return 0;
        req->buf[new_len] = 0;
        req->len = new_len;
        req->cur = new_cur;
        req->done = 1;
        return 1;
    }

    if (is_fep_byte) {
        uint8_t b = (uint8_t)(c & 0xFFu);
        uint8_t esc = *(volatile uint8_t __far *)KIKO_ST_ESC;
        uint8_t span = *(volatile uint8_t __far *)KIKO_ST_SPAN;
        uint8_t have1 = *(volatile uint8_t __far *)KIKO_ST_HAVE1;
        if (esc) {
            *(volatile uint8_t __far *)KIKO_ST_ESC = 0;
            if (b == 'K') {
                *(volatile uint8_t __far *)KIKO_ST_SPAN = 1;
                *(volatile uint8_t __far *)KIKO_ST_HAVE1 = 0;
                if (!adopted) return 1;
                goto encode_and_return;
            }
            if (b == 'H') {
                *(volatile uint8_t __far *)KIKO_ST_SPAN = 0;
                *(volatile uint8_t __far *)KIKO_ST_HAVE1 = 0;
                if (!adopted) return 1;
                goto encode_and_return;
            }
            unit = b;
            has_unit = 1;
        } else if (b == 0x1B) {
            *(volatile uint8_t __far *)KIKO_ST_ESC = 1;
            if (!adopted) return 1;
            goto encode_and_return;
        } else if (span) {
            if (!have1) {
                *(volatile uint8_t __far *)KIKO_ST_FIRST = b;
                *(volatile uint8_t __far *)KIKO_ST_HAVE1 = 1;
                if (!adopted) return 1;
                goto encode_and_return;
            }
            unit = (uint16_t)(((uint16_t)*(volatile uint8_t __far *)KIKO_ST_FIRST << 8) | b);
            *(volatile uint8_t __far *)KIKO_ST_HAVE1 = 0;
            has_unit = 1;
        } else {
            unit = b;
            has_unit = 1;
        }
    } else if ((c >= 0x20 && c != 0x7F) || c == 0x09) {
        unit = (uint16_t)(c & 0xFFu);
        has_unit = 1;
    }

    if (!has_unit && c != 0x1C && c != 0x1D && c != 0x08 && c != 0x7F)
        return 0;

    if (!adopted)
        kiko_decode(req->buf, req->len, req->cur, units, &n, &ucur);

    if (c == 0x1C) {                                  /* RIGHT */
        if (ucur < n) ucur++;
    } else if (c == 0x1D) {                           /* LEFT */
        if (ucur > 0) ucur--;
    } else if (c == 0x08) {                           /* BS */
        if (!ucur) return 1;
        for (j = ucur - 1; j + 1 < n; j++) units[j] = units[j + 1];
        n--;
        ucur--;
        req->edited = 1;
        req->tail_clear = 1;
    } else if (c == 0x7F) {                           /* DEL */
        if (ucur >= n) return 1;
        for (j = ucur; j + 1 < n; j++) units[j] = units[j + 1];
        n--;
        req->edited = 1;
        req->tail_clear = 1;
    } else {                                          /* insert / overwrite */
        if (req->insert_mode && ucur < n) {
            if (n >= KIKO_MAX_UNITS) return 1;
            for (j = n; j > ucur; j--) units[j] = units[j - 1];
            units[ucur++] = unit;
            n++;
        } else {
            if (ucur < n) units[ucur++] = unit;
            else if (n < KIKO_MAX_UNITS) { units[n++] = unit; ucur++; }
            else return 1;
        }
        req->edited = 1;
        req->tail_clear = 1;
    }

encode_and_return:
    if (!kiko_encode(units, n, ucur, req->buf, req->max, &new_len, &new_cur))
        return 1;
    req->len = new_len;
    req->cur = new_cur;
    {
        int nx, ny;
        kiko_calc_xy(units, ucur, req->ox, req->oy, &nx, &ny);
        req->cx = nx;
        req->cy = ny;
    }
    if (c == 0x1C || c == 0x1D) {
        req->cursor_set = 1;
    } else {
        /* Redraw the whole normalized field from (ox, oy) so ESC K / ESC H
         * transitions never leave stale half-width/kanji cells behind. */
        req->redraw_tail = 1;
        req->cursor_set = 1;
    }
    return 1;
}

int basic_kanji_data_gate(int service, void __far *request)
{
    if (service == 0)
        return kanji_service((struct BasicKanjiRequest __far *)request);
    if (service == 1)
        return data_service((struct BasicDataRequest __far *)request);
    if (service == 2)
        return renum_service((struct BasicRenumRequest __far *)request);
    if (service == 3)
        return draw_service((struct BasicDrawMacroRequest __far *)request);
    if (service == 4)
        return rnd_service((struct BasicRndRequest __far *)request);
    if (service == 5)
        return disk_io_service((struct BasicDiskIoRequest __far *)request);
    if (service == 7)
        return dbl_math_service((struct BasicDblMathRequest __far *)request);
    if (service == 8)
        return list_service((struct BasicListRequest __far *)request);
    if (service == 9)
        return fep_reserve_service((struct BasicFepReserveRequest __far *)request);
    if (service == 10)
        return free_bytes_service((struct BasicFreeBytesRequest __far *)request);
    if (service == 11)
        return kiko_edit_service((struct BasicColdEditorEdit __far *)request);
    return -1;
}
