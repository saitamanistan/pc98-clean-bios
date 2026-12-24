/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* BASIC cold-path routines mapped at F800:4000..7FEF.
   Keep the BASIC data and stack segments across the far gate. */
#include "cold_using.h"
#include <stdint.h>
#include "basic_internal.h"

const char __attribute__((used)) basic_cold_sig[8] = "PC98CLD1";

/* The numeric complex that used to sit here -- PRINT USING
   render, the double decode/encode marshals, the single print
   format and the MBF library behind them -- moved to the
   bank-2 numeric extension module (basic/src/num_ext.c),
   reached through mdl_bank_call; see that file for why. */

void __attribute__((used, noinline))
basic_cold_statement_end(unsigned char __far **cursor)
{
    unsigned char __far *p = *cursor;
    while (*p && *p != ':' && *p != 0x99) {
        unsigned char token = *p++;
        if (token >= 'A' && token <= 'Z') {
            unsigned int count = *p++;
            p += count;
        } else if (token == 0x1d) p += 4;
        else if (token == 0x1f) p += 8;
        else if (token == 0x0f) p++;
        else if (token == 0x0b || token == 0x0c || token == 0x0e ||
                 token == 0x1c) p += 2;
        else if (token == 0xff && *p >= 0x80 && *p <= 0xcf) p++;
        else if (token == 0xff || token == 0x91) {
            while (*p) p++;
        } else if (token == '"') {
            while (*p && *p != '"') p++;
            if (*p) p++;
        }
    }
    *cursor = p;
}

/* Return an offset in the current ROM segment. The caller reads it with
   an explicit far pointer; BASIC data remains in its own segment. */
const char * __attribute__((used, noinline))
basic_cold_error_text(unsigned int code)
{
    switch (code) {
    case 1: return "NEXT without FOR";
    case 2: return "Syntax error";
    case 3: return "RETURN without GOSUB";
    case 4: return "Out of DATA";
    case 5: return "Illegal function call";
    case 6: return "Overflow";
    case 7: return "Out of memory";
    case 8: return "Undefined line number";
    case 9: return "Subscript out of range";
    case 10: return "Duplicate Definition";
    case 11: return "Division by Zero";
    case 12: return "Illegal direct";
    case 13: return "Type mismatch";
    case 14: return "Out of string space";
    case 15: return "String too long";
    case 16: return "String formula too complex";
    case 17: return "Can't Continue";
    case 18: return "Undefined user function";
    case 19: return "No RESUME";
    case 20: return "RESUME without error";
    case 22: return "Missing operand";
    case 23: return "Line buffer overflow";
    case 26: return "FOR without NEXT";
    case 27: return "Tape read error";
    case 29: return "WHILE without WEND";
    case 30: return "WEND without WHILE";
    case 31: return "Duplicate label";
    case 32: return "Undefined label";
    case 33: return "Feature not available";
    case 50: return "FIELD overflow";
    case 51: return "Internal error";
    case 52: return "Bad file number";
    case 53: return "File not found";
    case 54: return "File already open";
    case 55: return "Input past end";
    case 56: return "Bad file name";
    case 57: return "Direct statement in file";
    case 58: return "Sequential after PUT";
    case 59: return "Sequential I/O only";
    case 60: return "File not open";
    case 61: return "File write protected";
    case 62: return "Disk offline";
    case 64: return "Disk I/O error";
    case 65: return "File already exists";
    case 68: return "Disk full";
    case 69: return "Bad allocation table";
    case 70: return "Bad drive number";
    case 71: return "Bad track/sector";
    case 72: return "Deleted record";
    case 73: return "Rename across disks";
    case 74: return "Illegal operation";
    default: return "Unprintable error";
    }
}

#ifdef __WATCOMC__
void cold_outb(uint16_t port, uint8_t val);
#pragma aux cold_outb = \
    "out dx, al" \
    parm [dx] [al] \
    modify exact [];
#else
static inline void cold_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}
#endif

static inline void cold_grcg_begin(uint8_t mode, uint8_t colour)
{
    cold_outb(0x7c, mode);
    cold_outb(0x7e, (colour & 1) ? 0xff : 0x00);
    cold_outb(0x7e, (colour & 2) ? 0xff : 0x00);
    cold_outb(0x7e, (colour & 4) ? 0xff : 0x00);
    cold_outb(0x7e, 0x00);
}

static void cold_pixel_write(int x, int y, int colour)
{
    volatile uint8_t __far *p;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return;
    cold_grcg_begin(0xc8, (uint8_t)colour);
    p = (volatile uint8_t __far *)(((uint32_t)0xa800U << 16) |
                                   (uint16_t)(y * 80 + (x >> 3)));
    *p = (uint8_t)(0x80U >> (x & 7));
    cold_outb(0x7c, 0x00);
}

static uint16_t cold_rev16_pat(unsigned int pat)
{
    uint16_t r = 0;
    int i;
    for (i = 0; i < 16; i++)
        if (pat & (0x8000U >> i))
            r |= (uint16_t)(1U << i);
    return r;
}

static void cold_gdc_segment(int x1, int y1, int x2, int y2, int colour,
                             unsigned int pattern)
{
    int dx = x2 - x1, dy = y2 - y1;
    int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    int maj = ax >= ay ? ax : ay, min = ax >= ay ? ay : ax;
    uint8_t dir;
    uint16_t ead = (uint16_t)(0x4000U + (uint16_t)y1 * 40U + (uint16_t)(x1 >> 4));
    uint16_t dc = (uint16_t)maj;
    uint16_t d1 = (uint16_t)(2 * min);
    int16_t d = (int16_t)(d1 - maj);
    int16_t d2 = (int16_t)(d - maj);
    uint16_t gdc_pat = pattern == 0xffffU ? 0xffffU : cold_rev16_pat(pattern);

    if (dx >= 0)
        dir = (dy >= 0) ? (ax >= ay ? 1 : 0) : (ax >= ay ? 2 : 3);
    else
        dir = (dy < 0) ? (ax >= ay ? 5 : 4) : (ax >= ay ? 6 : 7);

    cold_outb(0xa2, 0x78);
    cold_outb(0xa0, (uint8_t)gdc_pat);
    cold_outb(0xa0, (uint8_t)(gdc_pat >> 8));
    cold_outb(0xa2, 0x23);
    cold_grcg_begin(0xc8, (uint8_t)colour);
    cold_outb(0xa2, 0x49);
    cold_outb(0xa0, (uint8_t)ead);
    cold_outb(0xa0, (uint8_t)(ead >> 8));
    cold_outb(0xa0, (uint8_t)((x1 & 15) << 4));
    cold_outb(0xa2, 0x4c);
    cold_outb(0xa0, (uint8_t)(0x08U | dir));
    cold_outb(0xa0, (uint8_t)dc);
    cold_outb(0xa0, (uint8_t)(dc >> 8));
    cold_outb(0xa0, (uint8_t)(d & 0xff));
    cold_outb(0xa0, (uint8_t)((d >> 8) & 0x3f));
    cold_outb(0xa0, (uint8_t)(d2 & 0xff));
    cold_outb(0xa0, (uint8_t)((d2 >> 8) & 0x3f));
    cold_outb(0xa0, (uint8_t)(d1 & 0xff));
    cold_outb(0xa0, (uint8_t)((d1 >> 8) & 0x3f));
    cold_outb(0xa2, 0x6c);
    cold_outb(0x7c, 0x00);
}

static int cold_outcode(int x, int y, int x1, int y1, int x2, int y2)
{
    int c = 0;
    if (x < x1) c |= 1; else if (x > x2) c |= 2;
    if (y < y1) c |= 4; else if (y > y2) c |= 8;
    return c;
}

static int cold_clip_line(int *px1, int *py1, int *px2, int *py2,
                          int cx1, int cy1, int cx2, int cy2)
{
    int x1 = *px1, y1 = *py1, x2 = *px2, y2 = *py2;
    int c1 = cold_outcode(x1, y1, cx1, cy1, cx2, cy2);
    int c2 = cold_outcode(x2, y2, cx1, cy1, cx2, cy2);
    for (;;) {
        int c, x = 0, y = 0;
        if (!(c1 | c2)) { *px1 = x1; *py1 = y1; *px2 = x2; *py2 = y2; return 1; }
        if (c1 & c2) return 0;
        c = c1 ? c1 : c2;
        if (c & 8) { x = x1 + (int)((long)(x2 - x1) * (cy2 - y1) / (y2 - y1)); y = cy2; }
        else if (c & 4) { x = x1 + (int)((long)(x2 - x1) * (cy1 - y1) / (y2 - y1)); y = cy1; }
        else if (c & 2) { y = y1 + (int)((long)(y2 - y1) * (cx2 - x1) / (x2 - x1)); x = cx2; }
        else { y = y1 + (int)((long)(y2 - y1) * (cx1 - x1) / (x2 - x1)); x = cx1; }
        if (c == c1) { x1 = x; y1 = y; c1 = cold_outcode(x1, y1, cx1, cy1, cx2, cy2); }
        else { x2 = x; y2 = y; c2 = cold_outcode(x2, y2, cx1, cy1, cx2, cy2); }
    }
}

static void cold_rect_edge(int x1, int y1, int x2, int y2, int colour,
                           int cx1, int cy1, int cx2, int cy2)
{
    if (cold_clip_line(&x1, &y1, &x2, &y2, cx1, cy1, cx2, cy2))
        cold_gdc_segment(x1, y1, x2, y2, colour, 0xffffU);
}

void __attribute__((used)) basic_cold_gfx_draw(struct BasicDrawRequest *req)
{
    int x1 = req->x1, y1 = req->y1, x2 = req->x2, y2 = req->y2;
    int colour = req->colour, cx1 = req->clip_x1, cy1 = req->clip_y1;
    int cx2 = req->clip_x2, cy2 = req->clip_y2;
    unsigned int pat = req->pattern;
    if (!req->rectangle) {
        if (pat == 0xffffU) {
            if (cold_clip_line(&x1, &y1, &x2, &y2, cx1, cy1, cx2, cy2))
                cold_gdc_segment(x1, y1, x2, y2, colour, 0xffffU);
            return;
        }
        if (x1 >= cx1 && x1 <= cx2 && x2 >= cx1 && x2 <= cx2 &&
            y1 >= cy1 && y1 <= cy2 && y2 >= cy1 && y2 <= cy2) {
            cold_gdc_segment(x1, y1, x2, y2, colour, pat);
            return;
        }
        {
            int dx = x2 - x1, dy = y2 - y1;
            int axd = dx < 0 ? -dx : dx, ayd = dy < 0 ? -dy : dy;
            int count = axd > ayd ? axd : ayd, j;
            for (j = 0; j <= count; j++) {
                int x = count ? x1 + (dx < 0 ? -1 : 1) *
                        (axd >= ayd ? j : (axd * j + count / 2) / count) : x1;
                int y = count ? y1 + (dy < 0 ? -1 : 1) *
                        (ayd >= axd ? j : (ayd * j + count / 2) / count) : y1;
                if ((pat & (0x8000U >> (j & 15))) &&
                    x >= cx1 && x <= cx2 && y >= cy1 && y <= cy2)
                    cold_pixel_write(x, y, colour);
            }
        }
        return;
    }
    cold_rect_edge(x1, y1, x2, y1, colour, cx1, cy1, cx2, cy2);
    cold_rect_edge(x2, y1, x2, y2, colour, cx1, cy1, cx2, cy2);
    cold_rect_edge(x2, y2, x1, y2, colour, cx1, cy1, cx2, cy2);
    cold_rect_edge(x1, y2, x1, y1, colour, cx1, cy1, cx2, cy2);
}



/* The screen editor's cold half (spec/basic/editor.md): the text
 * plane is the edit buffer.  A logical line is a row plus the
 * following rows as long as each preceding row is completely full
 * (its last cell non-blank).  Kanji cells hold the JIS pair as
 * (first byte - 0x20) in the low byte and the second byte in the
 * high byte, with the twin cell repeating the same word. */
static uint16_t editor_text_cell(int x, int y)
{
    volatile uint16_t __far *p =
        (volatile uint16_t __far *)(((uint32_t)0xa000U << 16) |
                                    (uint16_t)((y * 80 + x) * 2));
    return *p;
}

static int editor_cell_blank(uint16_t w)
{
    if (w >> 8) return 0;                       /* a kanji cell */
    return (w & 0xff) == 0x20 || (w & 0xff) == 0x00;
}

static int editor_line_home(int row)
{
    while (row > 0 && !editor_cell_blank(editor_text_cell(79, row - 1)))
        row--;
    return row;
}

/* Gather the logical line containing the cursor into the buffer
 * when the cursor has roamed onto a line other than the read's
 * own, and it is not the line the buffer already holds; place
 * the cursor's offset within it.  The read's own line is never
 * gathered: its buffer starts empty and holds what was typed
 * into it during this read, whatever the screen shows there. */
static void editor_adopt(struct BasicColdEditorEdit *req)
{
    int field_row = req->field / 80;
    int home = editor_line_home(req->cy);
    int sx, sy, x, y, skip_first = 0;
    unsigned int n = 0, trimmed = 0;
    if (home == editor_line_home(field_row)) return;  /* the read's own line */
    sx = 0; sy = home;                          /* a roamed line */
    if (req->home_row == home) return;
    y = sy;
    x = sx;
    for (;;) {
        while (x < 80) {
            uint16_t w = editor_text_cell(x, y);
            if (skip_first) { skip_first = 0; x++; continue; }
            if (w >> 8) {                       /* kanji: emit the pair */
                if (n + 2 <= req->max) {
                    req->buf[n++] = (unsigned char)((w & 0x7f) + 0x20);
                    req->buf[n++] = (unsigned char)(w >> 8);
                }
                trimmed = n;
                x++;
                if (x < 80 && editor_text_cell(x, y) == (w | 0x80u)) x++;
                else if (x == 80 && y < 23 &&
                         editor_text_cell(0, y + 1) == (w | 0x80u)) skip_first = 1;
            } else {
                unsigned char ch = (unsigned char)(w & 0xff);
                if (ch == 0) ch = 0x20;
                if (n < req->max) req->buf[n++] = ch;
                if (ch != 0x20) trimmed = n;
                x++;
            }
            if (n >= req->max) break;
        }
        if (n >= req->max || y == 23 ||
            editor_cell_blank(editor_text_cell(79, y))) break;
        y++;
        x = 0;
    }
    req->buf[trimmed] = 0;
    req->len = trimmed;
    req->home_row = home;
    req->ox = sx;
    req->oy = sy;
    {
        int off = (req->cy - sy) * 80 + (req->cx - sx);
        if (off < 0) off = 0;
        if (off > (int)trimmed) off = (int)trimmed;
        req->cur = (unsigned int)off;
    }
}

static void editor_shift(unsigned char *buf, unsigned int i, unsigned int len)
{
    for (; i < len; i++) buf[i - 1] = buf[i];
}

void __attribute__((used, noinline))
basic_cold_editor_edit(struct BasicColdEditorEdit *req)
{
    int c = req->key;
    req->echo_char = 0;
    req->echo_triples = 0;
    req->cursor_set = 0;
    req->done = 0;
    req->redraw_tail = 0;
    req->tail_clear = 0;
    if (c == '\r' || (req->lf_submits && c == '\n')) {
        editor_adopt(req);
        req->done = 1;
        return;
    }
    if (c >= 0x1C && c <= 0x1F) {               /* arrow keys */
        int delta = 0;
        if (c == 0x1C) {                        /* right */
            if (req->cx < 79) { req->cx++; delta = 1; }
            else if (req->cy < 23) { req->cx = 0; req->cy++; delta = 1; }
        } else if (c == 0x1D) {                 /* left */
            if (req->cx > 0) { req->cx--; delta = -1; }
            else if (req->cy > 0) { req->cx = 79; req->cy--; delta = -1; }
        } else if (c == 0x1E) {                 /* up */
            if (req->cy > 0) { req->cy--; delta = -80; }
        } else {                                /* down */
            if (req->cy < 23) { req->cy++; delta = 80; }
        }
        req->cur = (unsigned int)((int)req->cur + delta);
        req->cursor_set = 1;
        return;
    }
    if (c == 0x0B) {                            /* CTRL+K: screen home */
        req->cx = 0;
        req->cy = 0;
        req->cursor_set = 1;
        return;
    }
    if (c == 0x12) {                            /* INS / CTRL+R: toggle insert */
        req->insert_mode ^= 1;
        return;
    }
    if ((c & ~0xFF) == 0x100) {
        /* Issue #307: a literal byte fed by basic_cold_fep_key
         * (committed FEP text).  It bypasses the special-key
         * handling -- the KI/KO escape bytes would be filtered
         * there -- and goes straight to the typed-character
         * path below. */
        c &= 0xFF;
        req->edited = 1;
        editor_adopt(req);
        goto typed_char;
    }
    if (!(c == 0x18 || c == 0x08 || c == 0x7F || c == 0x05 ||
          c == 0x15 || (c >= 0x20 && c != 0x7F) || c == 0x09))
        return;                                 /* ESC etc.: ignored */
    req->edited = 1;
    editor_adopt(req);
    if (c == 0x18) {                            /* CTRL+X: end of text */
        int t = req->oy * 80 + req->ox + (int)req->len;
        req->cur = req->len;
        req->cx = t % 80;
        req->cy = t / 80;
        req->cursor_set = 1;
        return;
    }
    if (c == 0x08) {                            /* BS */
        if (req->cur) {
            editor_shift(req->buf, req->cur, req->len);
            req->cur--;
            req->len--;
            if (req->cur == req->len) req->echo_triples = 1;
            else { req->redraw_tail = 1; req->tail_clear = 1; }
            if (req->cx > 0) req->cx--;
            else if (req->cy > 0) { req->cx = 79; req->cy--; }
            req->cursor_set = 1;
        }
        return;
    }
    if (c == 0x7F) {                            /* DEL */
        if (req->cur < req->len) {
            editor_shift(req->buf, req->cur + 1, req->len);
            req->len--;
            req->redraw_tail = 1;
            req->tail_clear = 1;
        }
        return;
    }
    if (c == 0x15) {                            /* CTRL+U: delete the line */
        req->echo_triples = (unsigned char)req->cur;
        req->cur = 0;
        req->len = 0;
        req->cx = req->ox;
        req->cy = req->oy;
        req->cursor_set = 1;
        return;
    }
    if (c == 0x05) {                            /* CTRL+E */
        req->len = req->cur;
        return;
    }
typed_char:
    /* A typed character (or TAB). */
    if (req->cy < req->oy || (req->cy == req->oy && req->cx < req->ox)) {
        /* In the prompt area left of the field start: the
         * character shows but is not part of the value. */
        req->echo_char = (unsigned char)c;
    } else {
        if (req->insert_mode && req->cur < req->len) {
            unsigned int j;
            if (req->len >= req->max) return;
            for (j = req->len; j > req->cur; j--) req->buf[j] = req->buf[j - 1];
            req->buf[req->cur] = (unsigned char)c;
            req->len++;
            req->redraw_tail = 1;
        } else {
            if (req->cur < req->len) req->buf[req->cur] = (unsigned char)c;
            else if (req->len < req->max) req->buf[req->len++] = (unsigned char)c;
            else return;
        }
        req->cur++;
        req->echo_char = (unsigned char)c;
    }
    if (req->cx < 79) req->cx++;
    else if (req->cy < 23) { req->cx = 0; req->cy++; }
}

/* Array-access helper moved out of the resident bank so the INT C4h
   dispatcher fits.  The resident wrapper F800:4030h passes a
   BasicArrayRefReq on the resident stack; DS=SS=resident data
   segment, so all request fields are directly addressable. */
#define ARRAY_SLOTS 24
#define ARRAY_DIMS 64
struct BasicArrayMeta {
    char n0, n1, type;
    uint16_t name_hash;
    uint16_t base_seg;
    uint16_t para_count;
    uint32_t count;
    unsigned int rank;
    uint32_t dims[ARRAY_DIMS];
};

static int array_slot(char a, char b, uint16_t name_hash, char type,
                      unsigned char __far *raw)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i;
    for (i = 0; i < ARRAY_SLOTS; i++)
        if (m[i].n0 == a && m[i].n1 == b &&
            m[i].name_hash == name_hash && m[i].type == type)
            return (int)i;
    return -1;
}

static int array_free_slot(unsigned char __far *raw)
{
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i;
    for (i = 0; i < ARRAY_SLOTS; i++) if (!m[i].n0) return (int)i;
    return -1;
}

static mbf32_t __far *array_elem_far(uint16_t base_seg, uint32_t elem_idx,
                                     unsigned int stride)
{
    uint32_t byte_off = elem_idx * (uint32_t)(stride * 4U);
    uint16_t seg = (uint16_t)(base_seg + (uint16_t)(byte_off >> 4));
    uint16_t off = (uint16_t)(byte_off & 0x0FU);
    return (mbf32_t __far *)(((uint32_t)seg << 16) | off);
}

static uint16_t array_alloc_paras(uint16_t __far *heap_cur, uint16_t heap_end,
                                  uint32_t count, unsigned int stride)
{
    uint32_t cells_needed, paras;
    uint16_t seg, p;
    if (!count || count > (0xFFFFFFFFUL - 3UL) / stride) return 0;
    cells_needed = count * (uint32_t)stride;
    paras = (cells_needed + 3UL) >> 2;
    if (heap_end <= *heap_cur || paras > (uint32_t)(heap_end - *heap_cur)) return 0;
    seg = *heap_cur;
    *heap_cur = (uint16_t)(seg + (uint16_t)paras);
    for (p = 0; p < (uint16_t)paras; p++) {
        uint32_t __far *q = (uint32_t __far *)((uint32_t)(seg + p) << 16);
        q[0] = 0; q[1] = 0; q[2] = 0; q[3] = 0;
    }
    return seg;
}

void basic_cold_array_ref(struct BasicArrayRefReq *req)
{
    char a = req->a, b = req->b, type = req->type;
    uint16_t name_hash = req->name_hash;
    uint32_t __far *indices = req->indices;
    unsigned char __far *raw = req->raw;
    uint16_t __far *heap_cur = req->heap_cur;
    int implicit_size = req->implicit_size;
    struct BasicArrayMeta __far *m = (struct BasicArrayMeta __far *)raw;
    unsigned int i, n, rank = req->rank;
    uint32_t offset = 0;
    unsigned int stride = (type == '#') ? 2U : 1U;
    int slot = array_slot(a, b, name_hash, type, raw);
    req->result = 0;
    if (implicit_size < 0) {
        uint32_t count = 1;
        uint16_t seg;
        if (slot >= 0 || rank == 0 || (slot = array_free_slot(raw)) < 0) return;
        for (i = 0; i < rank; i++) {
            if (!indices[i] || count > 0xFFFFFFFFUL / indices[i]) return;
            count *= indices[i];
        }
        seg = array_alloc_paras(heap_cur, req->heap_end, count, stride);
        if (!seg) return;
        i = (unsigned int)slot;
        m[i].n0 = a; m[i].n1 = b; m[i].type = type; m[i].name_hash = name_hash;
        m[i].base_seg = seg;
        m[i].para_count = (uint16_t)(*heap_cur - seg);
        m[i].count = count; m[i].rank = rank;
        for (n = 0; n < rank; n++) m[i].dims[n] = indices[n];
        req->result = array_elem_far(seg, 0, stride);
        return;
    }
    if (slot < 0) {
        uint16_t seg;
        if (!implicit_size || rank != 1 || (slot = array_free_slot(raw)) < 0) return;
        seg = array_alloc_paras(heap_cur, req->heap_end, (uint32_t)implicit_size, stride);
        if (!seg) return;
        i = (unsigned int)slot;
        m[i].n0 = a; m[i].n1 = b; m[i].type = type; m[i].name_hash = name_hash;
        m[i].base_seg = seg;
        m[i].para_count = (uint16_t)(*heap_cur - seg);
        m[i].count = (uint32_t)implicit_size; m[i].rank = 1; m[i].dims[0] = (uint32_t)implicit_size;
    }
    i = (unsigned int)slot;
    if (rank != m[i].rank) return;
    for (n = 0; n < rank; n++) {
        if (indices[n] >= m[i].dims[n]) return;
        offset = offset * m[i].dims[n] + indices[n];
    }
    req->result = array_elem_far(m[i].base_seg, offset, stride);
}
