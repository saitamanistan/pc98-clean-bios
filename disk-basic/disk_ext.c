/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Clean-Room DISK-BASIC C extension module (loaded at 1400:0000). */
#include <stdint.h>
#include <stddef.h>
#include "basic_internal.h"

static uint16_t disk_int_c6_dx(uint16_t ax, uint16_t bx, uint16_t cx, uint16_t dx, uint16_t di);
#pragma aux disk_int_c6_dx = "int 0C6h" parm [ax] [bx] [cx] [dx] [di] value [ax] modify [ax bx cx dx si di];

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
        if (k >= 6) return 0;
        wa[dest_off + k++] = ch;
    }
    if (name[n] == '.') {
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
    uint16_t rc;
    if (!fcb || fcb > 0xFFD0u) { r->err = 53; return 0; }
    if (!disk_parse_name_at(r->fname, 0x152C, &drive)) { r->err = 56; return 0; }
    wa[0x152A] = 0;
    wa[0x152B] = drive;
    rc = r->c6_fn(drive, 0, 0x8000, 0x0005);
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

int disk_ext_service(struct BasicDiskIoRequest __far *r)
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
    if (r->op == 19) {
        volatile uint16_t __far *words = (volatile uint16_t __far *)0x00600000UL;
        volatile uint8_t __far *p;
        uint16_t buf_off = words[0x0506 / 2];
        uint16_t rc, i;
        if (r->len < 1 || r->len > 9 || r->cap > 255 ||
            r->is_string > 1 || r->fileno < 1 || r->fileno > 26) {
            r->err = 5;
            return 0;
        }
        if (!buf_off) { r->err = 53; return 0; }
        rc = disk_int_c6_dx(r->len, 0, r->cap, r->fcb, 0x000B);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        p = (volatile uint8_t __far *)0x00600000UL + buf_off;
        for (i = 0; i < 255; i++) r->buf[i] = p[i];
        return 1;
    }
    if (r->op == 20) {
        uint16_t rc = disk_int_c6_dx(r->len, 0, 0x8000, 0, 0x0005);
        if (!(rc & 0xFF00u)) rc = disk_int_c6_dx(0, 0, 0, 0, 0x0009);
        if (rc & 0xFF00u) { r->err = (uint8_t)(rc >> 8); return 0; }
        r->cap = rc;
        return 1;
    }
    r->err = 2;
    return 0;
}

int disk_rnd_service(struct BasicRndRequest __far *r)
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

/* Kanji string conversion service: JIS$ (45h), KNJ$ (46h),
 * AKCNV$ (4Ch), KACNV$ (4Dh) -- the DISK-mode string functions
 * of Issue #230.  In the genuine ROM the whole group sits in
 * the INT C6h stub row and the bodies live on the DISK side;
 * here they sit behind the 1400:000Ch gate slot of this
 * resident extension module, and the interpreter raises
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
 * in the gate's code segment (disk_ext_gate.asm) at the fixed
 * offsets below: like the other extension modules, this
 * module runs with DS = the caller's stack segment and must
 * not reference module-local data, so the tables are read
 * through far pointers into the module's own segment.
 * KACNV$ inputs the manual does not cover -- fullwidth
 * characters with no one-byte equivalent, halfwidth two-byte
 * characters, control codes -- pass through unchanged
 * (in-tree decision, 2026-12-23). */

#define KSTR_SEG 0x14000000UL
#define KSTR_ANK_PUNCT_OFF 0x10     /* 33 (char, ten) pairs */
#define KSTR_KANA21_OFF 0x52        /* 8 (char, ten) pairs */
#define KSTR_KANA25_OFF 0x62        /* 55 tens, A6h-DDh sans B0h */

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

int disk_kstr_service(struct BasicKanjiRequest __far *r)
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
