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

static int KEXT_SECTION
kanji_service(struct BasicKanjiRequest __far *r)
{
    unsigned int pos, idx;
    int span;
    struct KChar kc;
    r->error = 0;
    r->value = 0;
    r->outlen = 0;
    if (r->fn == 0x48) {                    /* KLEN */
        int total = 0;
        if (r->a1 < 0 || r->a1 > 5) { r->error = 2; return 0; }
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
            r->error = 2;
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
            r->error = 2;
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
    int sign = 1, val = 0;
    *has_val = 0;
    *has_sign = 0;
    draw_skip(s, len, pos);
    if (*pos < len && (s[*pos] == '+' || s[*pos] == '-')) {
        *has_sign = 1;
        if (s[*pos] == '-') sign = -1;
        (*pos)++;
    }
    while (*pos < len && s[*pos] >= '0' && s[*pos] <= '9') {
        val = val * 10 + (s[*pos] - '0');
        (*pos)++;
        *has_val = 1;
    }
    return val * sign;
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
        int is_move = 0;
        draw_skip(s, len, &r->pos);
        if (r->pos >= len) break;
        cmd = s[r->pos++];
        if (cmd >= 'a' && cmd <= 'z') cmd -= 32;
        if (cmd == 'B') { blank = 1; if (r->pos >= len) break; cmd = s[r->pos++]; if (cmd >= 'a' && cmd <= 'z') cmd -= 32; }
        else if (cmd == 'N') { noreturn = 1; if (r->pos >= len) break; cmd = s[r->pos++]; if (cmd >= 'a' && cmd <= 'z') cmd -= 32; }
        if (cmd == 'C') {
            r->colour = (int16_t)draw_int(s, len, &r->pos, &has_val, &has_sign);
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
        if (cmd == 'M') {
            int mx = draw_int(s, len, &r->pos, &has_val, &has_sign);
            int rel = has_sign;
            int my;
            draw_skip(s, len, &r->pos);
            if (r->pos < len && s[r->pos] == ',') r->pos++;
            my = draw_int(s, len, &r->pos, &has_val, &has_sign);
            if (rel) { nx = ox + (mx * r->scale) / 4; ny = oy + (my * r->scale) / 4; }
            else { nx = mx; ny = my; }
            is_move = 1;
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
            if (r->angle == 1) { int t = dx; dx =  dy; dy = -t; }
            else if (r->angle == 2) { dx = -dx; dy = -dy; }
            else if (r->angle == 3) { int t = dx; dx = -dy; dy =  t; }
            nx = ox + dx;
            ny = oy + dy;
            is_move = 1;
        }
        if (is_move) {
            struct BasicDrawCmd __far *c = &r->cmds[r->count++];
            c->x1 = (int16_t)ox; c->y1 = (int16_t)oy;
            c->x2 = (int16_t)nx; c->y2 = (int16_t)ny;
            c->colour = r->colour;
            c->plot = (uint8_t)(blank ? 0 : 1);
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

/* Called by the far entry at F800:3000. */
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
    return -1;
}
