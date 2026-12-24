/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Flat-unit KI/KO line editor for DISK-BASIC (Issue #307).
 * Linked into FEPBLK.BIN so DISK-specific kanji editing stays on the
 * floppy rather than in Bank 2 ROM.
 *
 * All editing (INS, OVR, BS, DEL, LEFT, RIGHT, roamed-line adopt)
 * operates on a flat array of logical characters (uint16_t:
 * <0x100 = ASCII byte, >=0x100 = JIS X 0208 pair (b1 << 8) | b2)
 * and re-encodes back into minimal ESC 'K' .. ESC 'H' spans.
 */
#include <stdint.h>
#include "basic_internal.h"
#include "cold_using.h"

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
                        unsigned int cur, uint16_t __far *units,
                        unsigned int __far *out_n, unsigned int __far *out_ucur)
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

static int kiko_encode(const uint16_t __far *units, unsigned int n,
                       unsigned int ucur, unsigned char __far *buf,
                       unsigned int max, unsigned int __far *out_len,
                       unsigned int __far *out_cur)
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

static void kiko_calc_xy(const uint16_t __far *units, unsigned int ucur,
                         int ox, int oy, int __far *cx, int __far *cy)
{
    int col = oy * 80 + ox;
    unsigned int i;
    for (i = 0; i < ucur; i++) col += (int)kiko_unit_width(units[i]);
    if (col < 0) col = 0;
    if (col >= 24 * 80) col = 24 * 80 - 1;
    *cx = col % 80;
    *cy = col / 80;
}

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
                             uint16_t __far *units, unsigned int __far *out_n,
                             unsigned int __far *out_ucur)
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

int __far fep_kiko_edit(struct BasicColdEditorEdit __far *req)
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

    if (!is_fep_byte) {
        *(volatile uint8_t __far *)KIKO_ST_ESC = 0;
        *(volatile uint8_t __far *)KIKO_ST_SPAN = 0;
        *(volatile uint8_t __far *)KIKO_ST_HAVE1 = 0;
    }

    if ((c == 0x1C || c == 0x1D) &&
        (!in_field || !kiko_has_esc(req->buf, req->len))) {
        int col = req->cy * 80 + req->cx;
        int delta = 0;
        if (c == 0x1C && col < 24 * 80 - 1) {
            uint16_t w = kiko_tv_cell(req->cx, req->cy);
            delta = (kiko_is_wide_kanji(w) && col + 2 < 24 * 80) ? 2 : 1;
        } else if (c == 0x1D && col > 0) {
            if (req->cx == 0 && req->cy > 0) {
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

    if (c == 0x1C) {
        if (ucur < n) ucur++;
    } else if (c == 0x1D) {
        if (ucur > 0) ucur--;
    } else if (c == 0x08) {
        if (!ucur) return 1;
        for (j = ucur - 1; j + 1 < n; j++) units[j] = units[j + 1];
        n--;
        ucur--;
        req->edited = 1;
        req->tail_clear = 1;
    } else if (c == 0x7F) {
        if (ucur >= n) return 1;
        for (j = ucur; j + 1 < n; j++) units[j] = units[j + 1];
        n--;
        req->edited = 1;
        req->tail_clear = 1;
    } else {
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
        req->redraw_tail = 1;
        req->cursor_set = 1;
    }
    return 1;
}
