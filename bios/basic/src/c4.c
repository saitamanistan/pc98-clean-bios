/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* INT C4h resident callback dispatcher.
 *
 * Entry: INT C4h (or far call) with DS=SS=0060h, DI=command.  The
 * main-bank entry stub switches to the interpreter's data segment and
 * a private stack, calls basic_c4_dispatch(), then restores the caller.
 * The saved register block lives on the caller's stack; its segment
 * and offset are published at 0060:1790h for this C dispatcher. */
#include <stdint.h>
#include "mdl.h"
#include "basic_internal.h"

extern unsigned int g_prog_seg;

#define FAR_PTR(seg, off, type) \
    ((type __far *)(((uint32_t)(seg) << 16) | (uint16_t)(off)))
#define WA8(off)  (*(volatile uint8_t __far *)FAR_PTR(0x0060, (off), volatile uint8_t))
#define WA16(off) (*(volatile uint16_t __far *)FAR_PTR(0x0060, (off), volatile uint16_t))
#define FR8(s, o)  (*(volatile uint8_t __far *)FAR_PTR((s), (o), volatile uint8_t))
#define FR16(s, o) (*(volatile uint16_t __far *)FAR_PTR((s), (o), volatile uint16_t))
#define FW8(s, o, v)  (*(volatile uint8_t __far *)FAR_PTR((s), (o), volatile uint8_t) = (v))
#define C4_FRAME_PTR 0x1790

/* Work-area scratch (documented free area of segment 0060): temp
   string data and its four-byte descriptor. */
#define C4_STRBUF 0x1600
#define C4_DESC   0x1700

struct C4Regs {
    uint16_t ax, bx, cx, dx, si, di, bp, es, ds, ip, cs, flags;
};
#define R_AL(r) ((uint8_t)(r)->ax)
#define R_BL(r) ((uint8_t)(r)->bx)
#define R_DL(r) ((uint8_t)(r)->dx)
#define SET_AL(r, v) ((r)->ax = (uint16_t)(((r)->ax & 0xff00u) | (uint8_t)(v)))
#define SET_BL(r, v) ((r)->bx = (uint16_t)(((r)->bx & 0xff00u) | (uint8_t)(v)))
#define SET_DL(r, v) ((r)->dx = (uint16_t)(((r)->dx & 0xff00u) | (uint8_t)(v)))

static struct C4Regs __far *c4_regs(void)
{
    return (struct C4Regs __far *)FAR_PTR(0x0060, WA16(C4_FRAME_PTR),
                                           struct C4Regs);
}

static uint16_t prog_seg(void)
{
    uint16_t s = WA16(0x1410);
    return s ? s : (uint16_t)g_prog_seg;
}

static void c4_set_text(void)
{
    txt = (unsigned char __far *)FAR_PTR(prog_seg(), WA16(0x06ea),
                                         unsigned char);
}

static void c4_store_text(void)
{
    WA16(0x06ea) = (uint16_t)(unsigned long)txt;
}

/* FAC at 0060:1414h, FAC1 at 0060:141Eh.  Each has a type byte, a
   sign bit byte and eight value bytes.  Integer uses the low two
   value bytes, single the high four, and double all eight. */
static mbf32_t fac_get_single(uint16_t t)
{
    uint8_t ty = WA8(t);
    if (ty == 2) return mbf32_from_i32((int16_t)WA16(t + 6));
    return (mbf32_t)WA16(t + 6) | ((mbf32_t)WA16(t + 8) << 16);
}

static void fac_set_single(uint16_t t, mbf32_t s)
{
    WA8(t) = 4;
    WA8(t + 1) = (s & MBF32_SIGN_MASK) ? 0x80 : 0;
    WA16(t + 6) = (uint16_t)s;
    WA16(t + 8) = (uint16_t)(s >> 16);
}

static void fac_set_int(uint16_t t, uint16_t v)
{
    WA8(t) = 2;
    WA8(t + 1) = 0;
    WA16(t + 6) = v;
    WA16(t + 8) = 0;
}

static void fac_set_string(const uint8_t *data, unsigned int len)
{
    unsigned int i;
    if (len > 255) len = 255;
    for (i = 0; i < len; i++) WA8(C4_STRBUF + i) = data[i];
    WA8(C4_DESC) = (uint8_t)len;
    WA8(C4_DESC + 1) = 1;           /* relocation code: data is in 0060h */
    WA16(C4_DESC + 2) = C4_STRBUF;
    WA8(0x1414) = 3;
    WA8(0x1415) = 0;
    WA16(0x141a) = C4_DESC;
    WA16(0x141c) = 0x0060;
}

static unsigned int fac_get_string(uint8_t *dst, unsigned int max)
{
    uint16_t seg = WA16(0x141c), off = WA16(0x141a);
    uint8_t len = FR8(seg, off), reloc = FR8(seg, off + 1);
    uint16_t src = FR16(seg, off + 2);
    uint16_t src_seg = reloc ? 0x0060 : prog_seg();
    unsigned int i;
    if (len > max) len = (uint8_t)max;
    for (i = 0; i < len; i++) dst[i] = FR8(src_seg, src + i);
    return len;
}

/* Evaluate the expression at [0060:06EA], store its value in FAC and
   advance [0060:06EA] to the next token. */
static int c4_eval_expr(void)
{
    c4_set_text();
    err = 0;
    skip_ws();
    if (*txt == '"' || is_string_function_token() ||
        is_string_variable_token()) {
        struct BasicString s = string_value();
        if (!err) fac_set_string(s.data, s.len);
    } else {
        mbf32_t v = expr();
        if (!err) {
            if (last_expr_is_double) v = mbf64_to_mbf32(last_expr_double);
            fac_set_single(0x1414, v);
        }
    }
    c4_store_text();
    return !err;
}

static void c4_error(unsigned int code)
{
    basic_command_error(code);
}

static void c4_cint(void)
{
    long n;
    if (WA8(0x1414) == 3) { c4_error(13); return; }
    err = 0;
    n = rounded_integer_operand(fac_get_single(0x1414));
    if (err) {
        err = 0;
        c4_error(6);
        fac_set_int(0x1414, 0);
        return;
    }
    fac_set_int(0x1414, (uint16_t)n);
}

static void c4_math32(uint8_t op)
{
    mbf32_t a = fac_get_single(0x141e);
    mbf32_t b = fac_get_single(0x1414);
    mbf32_t r;
    if (op == 0) r = mbf32_add(a, b);
    else if (op == 1) r = mbf32_sub(a, b);
    else if (op == 2) r = mbf32_mul(a, b);
    else {
        if (mbf32_is_zero(b)) { out_str("0/\n"); return; }
        r = mbf32_div(a, b);
    }
    fac_set_single(0x1414, r);
}

static void c4_token(struct C4Regs __far *r)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea);
    uint8_t c, i;
    for (;;) {
        c = FR8(seg, off);
        if (c >= 1 && c <= 0x0a) { off++; continue; }
        break;
    }
    if (c == 0) {
        SET_BL(r, 0x0e); SET_AL(r, 0); off++;
    } else if (c == 0xff) {
        uint8_t nx = FR8(seg, off + 1);
        if (nx >= 0x80 && nx <= 0xcf) {
            /* DX returns the second byte in full (the DDh class
             * below does the same): DH must not leak the caller's
             * ambient DH, which the resident-call path leaves
             * undefined (DX is modify-only scratch in the
             * basic_disk_c6 contract). */
            SET_BL(r, 0x0c); r->dx = nx; off += 2;
        } else {
            SET_BL(r, 0x0e); SET_AL(r, 0); off++;
        }
    } else if (c == 0xdd) {
        uint8_t nx = FR8(seg, off + 1);
        SET_BL(r, 0x0a);
        if (nx >= 0x10 && nx <= 0x19) { r->dx = nx - 0x10; off += 2; }
        else { r->dx = 0; off++; }
    } else if (c == 0xa1) {
        SET_BL(r, 0x04); off++;
    } else {
        SET_BL(r, c);
        if (c == 0x0f) {
            fac_set_int(0x1414, FR8(seg, off + 1)); off += 2;
        } else if (c >= 0x10 && c <= 0x1a) {
            fac_set_int(0x1414, (uint16_t)(c - 0x10)); off++;
        } else if (c == 0x1c) {
            fac_set_int(0x1414, FR16(seg, off + 1)); off += 3;
        } else if (c == 0x1d) {
            uint32_t v = 0;
            for (i = 0; i < 4; i++)
                v |= (uint32_t)FR8(seg, off + 1 + i) << (i * 8);
            fac_set_single(0x1414, v); off += 5;
        } else if (c == 0x1f) {
            off += 9;
        } else if (c >= 0x0b && c <= 0x0e) {
            off += 3;
        } else if (c == '"') {
            off++;
            while (FR8(seg, off) && FR8(seg, off) != '"') off++;
            if (FR8(seg, off)) off++;
        } else if (c >= 'A' && c <= 'Z') {
            uint8_t cnt = FR8(seg, off + 1);
            off += 2 + cnt;
            c = FR8(seg, off);
            if (c == '$' || c == '%' || c == '!' || c == '#') off++;
        } else {
            off++;
        }
    }
    WA16(0x06ea) = off;
    r->si = off;
}

static uint8_t upcase8(uint8_t c)
{
    return (c >= 'a' && c <= 'z') ? (uint8_t)(c - 32) : c;
}

static int prefix_is(const uint8_t *s, unsigned int len, const char *p,
                     unsigned int n)
{
    unsigned int i;
    if (len < n) return 0;
    for (i = 0; i < n; i++)
        if (upcase8(s[i]) != (uint8_t)p[i]) return 0;
    return 1;
}

static void parse_descriptor(const uint8_t *s, unsigned int len)
{
    unsigned int i = 0, j, k;
    uint8_t dev = 0, drive = 1;
    if (len >= 3 && prefix_is(s, len, "COM", 3)) dev = 2;
    else if (len >= 3 && prefix_is(s, len, "LPT", 3)) dev = 3;
    else if (len >= 4 && prefix_is(s, len, "SCRN", 4)) dev = 4;
    else if (len >= 4 && prefix_is(s, len, "KYBD", 4)) dev = 5;
    else if (len >= 3 && prefix_is(s, len, "CAS", 3)) dev = 1;
    else if (len >= 3 && prefix_is(s, len, "CMT", 3)) dev = 1;
    WA8(0x152a) = dev;
    if (dev) {
        for (j = 0; j < 9; j++) WA8(0x152c + j) = ' ';
        WA8(0x152b) = 1;
        return;
    }
    if (len >= 2 && s[0] >= '1' && s[0] <= '9' && s[1] == ':') {
        drive = (uint8_t)(s[0] - '0');
        i = 2;
    }
    for (j = 0; j < 9; j++) WA8(0x152c + j) = ' ';
    k = 0;
    while (i < len && s[i] != '.' && k < 6) {
        uint8_t c = upcase8(s[i++]);
        if (c != ' ') WA8(0x152c + k++) = c;
    }
    while (i < len && s[i] != '.') i++;
    if (i < len && s[i] == '.') {
        i++; k = 6;
        while (i < len && k < 9) {
            uint8_t c = upcase8(s[i++]);
            if (c != ' ') WA8(0x152c + k++) = c;
        }
    }
    WA8(0x152b) = drive;
}

static void c4_var_addr(void)
{
    c4_set_text();
    err = 0;
    if (is_string_variable_token()) {
        char a, b, t;
        struct BasicStringVariable *v;
        read_name(&a, &b, &t);
        skip_ws();
        if (*txt == '(') {
            err = 1;
        } else {
            v = find_string_var(a, b, 1);
            if (!err && v) {
                unsigned char __far *p = basic_near_far(v->data);
                WA16(0x154e) = (uint16_t)(unsigned long)p;
                WA16(0x1550) = (uint16_t)((unsigned long)p >> 16);
            }
        }
    } else {
        mbf32_t __far *p = variable_pointer();
        if (!err && p) {
            WA16(0x154e) = (uint16_t)(unsigned long)p;
            WA16(0x1550) = (uint16_t)((unsigned long)p >> 16);
        }
    }
    c4_store_text();
}

static void c4_store_fac(void)
{
    uint32_t addr = ((uint32_t)WA16(0x1550) << 16) | WA16(0x154e);
    uint8_t t = WA8(0x1414), n, i;
    uint16_t src;
    if (t == 8) { src = 0x1416; n = 8; }
    else if (t == 2) { src = 0x141a; n = 2; }
    else if (t == 4 || t == 3) { src = 0x141a; n = 4; }
    else return;
    for (i = 0; i < n; i++)
        FW8((uint16_t)(addr >> 16), (uint16_t)(addr + i), WA8(src + i));
}

static void c4_val(void)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea);
    uint8_t buf[32];
    unsigned int n = 0;
    int is_dbl = 0, ovf = 0;
    mbf64_t dv;
    while (n < 31) {
        uint8_t c = FR8(seg, off + n);
        if (c == 0 || c == '"') break;
        buf[n++] = c;
    }
    dv = mdl_val_double_ext((const unsigned char __far *)basic_near_far(buf),
                            n, (int __far *)basic_near_far(&is_dbl),
                            (int __far *)basic_near_far(&ovf));
    (void)is_dbl;
    if (ovf) { c4_error(6); return; }
    fac_set_single(0x1414, mbf64_to_mbf32(dv));
}

static void c4_lineref(struct C4Regs __far *r)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea);
    uint8_t c = FR8(seg, off);
    unsigned int no = 0;
    const unsigned char __far *p;
    if (c == 0x0e) no = FR16(seg, off + 1);
    else if (c >= '0' && c <= '9') {
        while (c >= '0' && c <= '9') {
            no = no * 10u + (unsigned int)(c - '0');
            c = FR8(seg, ++off);
        }
    }
    p = no ? find_line(no) : 0;
    r->bx = p ? (uint16_t)(unsigned long)p : 0;
}

static void c4_expr_present(struct C4Regs __far *r)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea);
    uint8_t c;
    for (;;) {
        c = FR8(seg, off);
        if (c >= 1 && c <= 0x0a) { off++; continue; }
        break;
    }
    if (c == 0 || c == 0x3a || c == 0x99) r->flags |= 1;
    else r->flags &= (uint16_t)~1u;
}

static void c4_skip_stmt(void)
{
    uint16_t seg = prog_seg();
    unsigned char __far *p =
        (unsigned char __far *)FAR_PTR(seg, WA16(0x06ea), unsigned char);
    p = statement_end(p);
    if (*p == ':') p++;
    WA16(0x06ea) = (uint16_t)(unsigned long)p;
}

static void c4_data_skip(void)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea), cur = 0;
    for (;;) {
        uint16_t l = FR16(seg, cur);
        if (!l) break;
        if (cur <= off && off < (uint16_t)(cur + l)) {
            off = (uint16_t)(cur + l);
            break;
        }
        cur = (uint16_t)(cur + l);
    }
    WA16(0x06ea) = off;
}

static void c4_expr_update(void)
{
    c4_set_text();
    skip_ws();
    c4_store_text();
}

static void c4_keyword_search(struct C4Regs __far *r)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea);
    uint16_t end = basic_prog_used();
    uint8_t want = R_AL(r);
    while (off < end) {
        if (FR8(seg, off) == want) {
            WA16(0x06ea) = off;
            return;
        }
        off++;
    }
    SET_AL(r, 0);
}

static void c4_file_number(struct C4Regs __far *r)
{
    uint16_t seg = prog_seg(), off = WA16(0x06ea);
    uint8_t c;
    long n;
    for (;;) {
        c = FR8(seg, off);
        if (c >= 1 && c <= 0x0a) { off++; continue; }
        break;
    }
    if (c == '#') off++;
    WA16(0x06ea) = off;
    if (!c4_eval_expr() || WA8(0x1414) == 3) {
        c4_error(52);
        return;
    }
    n = mbf32_to_i32(fac_get_single(0x1414));
    if (n < 1 || n > 15) {
        c4_error(52);
        return;
    }
    WA16(0x1536) = (uint16_t)n;
    WA16(0x1538) = WA16(0x050a);
    (void)r;
}

void basic_c4_dispatch(void)
{
    struct C4Regs __far *r = c4_regs();
    unsigned char __far *save_txt = txt;
    int save_err = err;
    mbf64_t save_dbl = last_expr_double;
    mbf32_t save_sgl = last_expr_single;
    int save_isdbl = last_expr_is_double;
    uint16_t fn = r->di;
    err = 0;

    switch (fn) {
    case 0x00:
        c4_error(r->ax & 0xff);
        break;
    case 0x01: case 0x26:
        c4_error(2);
        break;
    case 0x02: case 0x28:
        c4_error(5);
        break;
    case 0x03: case 0x27:
        c4_error(13);
        break;
    case 0x04:
        c4_error(r->ax & 0xff);
        break;
    case 0x0a:
        out_str("OV\n");
        break;
    case 0x0b:
        out_str("0/\n");
        break;
    case 0x0c:
        c4_cint();
        break;
    case 0x0d:
        c4_token(r);
        break;
    case 0x0e:
        c4_eval_expr();
        break;
    case 0x0f:
        if (WA8(0x1414) == 3) {
            uint8_t buf[80];
            unsigned int n = fac_get_string(buf, sizeof(buf));
            fac_set_string(buf, n);
        }
        break;
    case 0x12:
        c4_file_number(r);
        break;
    case 0x13:
        if (!c4_eval_expr() || WA8(0x1414) != 3) {
            c4_error(13);
        } else {
            uint8_t buf[64];
            unsigned int n = fac_get_string(buf, sizeof(buf));
            parse_descriptor(buf, n);
        }
        break;
    case 0x16:
        c4_var_addr();
        break;
    case 0x17:
        c4_eval_expr();
        break;
    case 0x18:
        c4_store_fac();
        break;
    case 0x19:
        if (!c4_eval_expr() || WA8(0x1414) != 3) c4_error(13);
        break;
    case 0x1a:
        c4_expr_update();
        if (FR8(prog_seg(), WA16(0x06ea)) != 0x2c) {
            c4_error(2);
        } else {
            WA16(0x06ea) = (uint16_t)(WA16(0x06ea) + 1);
        }
        break;
    case 0x1b:
        {
            uint16_t seg = prog_seg();
            uint16_t p = r->bx;
            if (FR16(seg, p)) core_run_from(FR16(seg, p + 2));
        }
        break;
    case 0x1c:
        {
            uint16_t seg = prog_seg();
            uint16_t p = WA16(0x06ec);
            uint16_t l = FR16(seg, p);
            if (l) core_run_from(FR16(seg, (uint16_t)(p + l + 2)));
        }
        break;
    case 0x1d:
        c4_val();
        break;
    case 0x1e:
        core_direct_mode();
        break;
    case 0x1f:
        core_reset_status();
        break;
    case 0x21: case 0x24:
        {
            uint8_t buf[32];
            unsigned int n, i;
            mbf32_t v = fac_get_single(0x1414);
            n = mdl_numeric_format_ext(&v, 0, 0,
                (unsigned char __far *)basic_near_far(buf));
            for (i = 0; i < n; i++) WA8(r->bx + i) = buf[i];
        }
        break;
    case 0x22:
        c4_expr_update();
        break;
    case 0x23:
        {
            uint16_t seg = prog_seg();
            uint8_t c = FR8(seg, r->si);
            if (c == 0 || c == 0x3a || c == 0x99) r->flags |= 1;
            else r->flags &= (uint16_t)~1u;
        }
        break;
    case 0x25:
        {
            uint16_t off = WA16(0x1842);
            uint16_t n = r->cx;
            while (n--) mdl_putc(FR8(0x0060, off++));
        }
        break;
    case 0x29:
        fac_set_single(0x1414, fac_get_single(0x1414));
        break;
    case 0x2b: c4_math32(0); break;
    case 0x2c: c4_math32(1); break;
    case 0x2d: c4_math32(2); break;
    case 0x2e: c4_math32(3); break;
    case 0x2f:
        {
            int c = mbf32_cmp(fac_get_single(0x141e), fac_get_single(0x1414));
            fac_set_int(0x1414, (uint16_t)(c < 0 ? -1 : c > 0 ? 1 : 0));
        }
        break;
    case 0x32: case 0x33:
        {
            uint16_t off = r->bx;
            unsigned int n = mdl_radix_str_ext(fn == 0x33,
                fac_get_single(0x1414),
                (unsigned char __far *)FAR_PTR(0x0060, off, unsigned char));
            (void)n;
        }
        break;
    case 0x34:
        {
            uint16_t v = r->ax, p = r->bx;
            char buf[6];
            unsigned int i = 0;
            if (!v) buf[i++] = '0';
            else while (v) { buf[i++] = (char)('0' + v % 10); v /= 10; }
            r->cx = (uint16_t)i;
            while (i) WA8(p++) = (uint8_t)buf[--i];
        }
        break;
    case 0x35:
        WA8(0x06d6) = 0;
        break;
    case 0x37: case 0x38:
        c4_lineref(r);
        break;
    case 0x39:
        {
            const unsigned char __far *p = find_line((unsigned int)r->ax);
            if (p) { r->bx = (uint16_t)(unsigned long)p; r->flags &= (uint16_t)~1u; }
            else { r->bx = 0; r->flags |= 1; }
        }
        break;
    case 0x3a:
        c4_expr_present(r);
        break;
    case 0x3b: case 0x3c:
        {
            uint16_t off = 0x0202, n = r->cx;
            while (n--) mdl_putc(FR8(0x0060, off++));
        }
        break;
    case 0x3d:
        mdl_putc(R_AL(r));
        break;
    case 0x3e: case 0x41:
        {
            int x, y;
            mdl_get_cursor(&x, &y);
            mdl_set_cursor(0, y);
        }
        break;
    case 0x3f: case 0x40:
        mdl_putc('\r'); mdl_putc('\n');
        break;
    case 0x42:
        {
            mbf32_t v = fac_get_single(0x1414);
            if (mbf32_is_neg(v) || mbf32_cmp(v, mbf32_from_u32(65535UL)) > 0) {
                c4_error(5); break;
            }
            fac_set_int(0x1414, (uint16_t)mbf32_to_u32(v));
        }
        break;
    case 0x44:
        break;
    case 0x45:
        {
            uint32_t v = (WA8(0x1414) == 2)
                ? (uint16_t)WA16(0x141a)
                : mbf32_to_u32(fac_get_single(0x1414));
            fac_set_single(0x1414, mbf32_from_u32(v));
        }
        break;
    case 0x46:
        out_str(" in ");
        out_unum(r->ax);
        break;
    case 0x47:
        c4_skip_stmt();
        break;
    case 0x48:
        c4_data_skip();
        break;
    case 0x49:
        {
            uint16_t seg = prog_seg(), off = WA16(0x06ea);
            if (FR8(seg, off) == '"') {
                off++;
                while (FR8(seg, off) && FR8(seg, off) != '"') off++;
                if (FR8(seg, off)) off++;
            }
            WA16(0x06ea) = off;
        }
        break;
    case 0x4a:
        if (c4_eval_expr()) c4_cint();
        break;
    case 0x4b: case 0x4c:
        break;
    case 0x4e:
        SET_AL(r, 0xff);
        break;
    case 0x4f:
        break;
    case 0x50:
        WA16(0x06b4) = C4_STRBUF;
        break;
    case 0x51:
        c4_keyword_search(r);
        break;
    case 0x52:
        {
            uint16_t n = 0, p = 0x0202;
            for (;;) {
                int c = mdl_getkey();
                if (c == 0x0d) break;
                if ((c == 0x08 || c == 0x7f) && n) {
                    n--; p--;
                    mdl_putc(0x08); mdl_putc(' '); mdl_putc(0x08);
                    continue;
                }
                if (c >= 0x20 && c < 0x7f && n < 253) {
                    WA8(p++) = (uint8_t)c;
                    n++; mdl_putc(c);
                }
            }
            WA8(p++) = 0x0d; WA8(p++) = 0x0a;
            mdl_putc('\r'); mdl_putc('\n');
        }
        break;
    default:
        break;
    }
    txt = save_txt;
    err = save_err;
    last_expr_double = save_dbl;
    last_expr_single = save_sgl;
    last_expr_is_double = save_isdbl;
}
