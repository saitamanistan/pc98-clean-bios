/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Hardware MDL. BIOS service calls remain small inline interrupt gates. */
#include <stdint.h>
#include "mdl.h"

#define FAR_AT(seg, off, type) ((type __far *)(((uint32_t)(seg) << 16) | (off)))
#define PAINT_TABLE_OFF 0x2d00
static uint8_t resident_available;
extern uint8_t __paint_workspace;

static uint16_t current_cs(void)
{
    uint16_t cs;
    __asm__ volatile ("mov %%cs,%0" : "=r" (cs));
    return cs;
}

int __far __attribute__((used, noinline)) paint_read_callback(int x, int y)
{ return mdl_gfx_read_pixel(x, y); }
void __far __attribute__((used, noinline)) paint_write_callback(int x, int y, int colour)
{ mdl_gfx_write_pixel(x, y, colour); }

static volatile uint16_t __far *cursor_row(void)
{ return FAR_AT(0x0060, 0x1f00, volatile uint16_t); }

static volatile uint16_t __far *cursor_col(void)
{ return FAR_AT(0x0060, 0x1f02, volatile uint16_t); }

/* BIOS work fields occupy the UCW tail from offset 2Ah; reserve the
   documented full 80-byte block so graphics calls cannot overwrite
   the neighbouring pattern and read buffers. */
static uint8_t gfx_ucw[0x50];
static uint8_t gfx_pattern;
static uint8_t gfx_read[3];

/* Console display assembly state (spec/basic/kanji-display.md):
   the KI/KO span state of the console byte stream, whether
   SCREEN has moved the console to the graphics screen, the
   graphics console cursor in dots, the plotting colour and
   the AH=14h glyph buffer.  See mdl_putc. */
static uint8_t con_esc, con_span, con_first, con_have_first;
static uint8_t con_gfx;
static int gfx_cur_x, gfx_cur_y;
static int gfx_fg = 7;
static uint8_t gfx_glyph[34];

static void gfx_w16(unsigned int off, uint16_t value)
{
    gfx_ucw[off] = (uint8_t)value;
    gfx_ucw[off + 1] = (uint8_t)(value >> 8);
}

void mdl_gfx_set_mode(int mode, int display_switch)
{
    uint16_t ax = 0x4200, bx = 0, cx;
    uint8_t condition = mode == 0 ? 0x80 : mode == 1 ? 0xa0 :
                        mode == 2 ? 0xe0 : 0xc0;
    cx = (uint16_t)condition << 8;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
    ax = display_switch < 2 ? 0x4000 : 0x4100;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
    /* Console output stays on the text path across all SCREEN modes
       (kanji-display.md, measured on genuine ROM). */
    con_gfx = 0;
}

void mdl_gfx_set_foreground(int colour)
{
    gfx_fg = colour & 7;
}

void mdl_gfx_set_border(int colour)
{
    uint16_t ax = 0x4400;
    uint16_t bx = (uint16_t)(unsigned long)gfx_ucw;
    uint16_t cx = 0xb000;
    gfx_ucw[1] = (uint8_t)(colour & 7) << 4;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
}

static inline void q_gfx_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}

void mdl_gfx_write_pixel(int x, int y, int colour)
{
    volatile uint8_t __far *p;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return;
    q_gfx_outb(0x7c, 0xc8);
    q_gfx_outb(0x7e, (colour & 1) ? 0xff : 0);
    q_gfx_outb(0x7e, (colour & 2) ? 0xff : 0);
    q_gfx_outb(0x7e, (colour & 4) ? 0xff : 0);
    q_gfx_outb(0x7e, 0);
    p = (volatile uint8_t __far *)(((uint32_t)0xa800U << 16) |
                                   (uint16_t)(y * 80 + (x >> 3)));
    *p = (uint8_t)(0x80U >> (x & 7));
    q_gfx_outb(0x7c, 0);
}

int mdl_gfx_read_pixel(int x, int y)
{
    uint16_t ax = 0x4600, bx, cx = 0xb000;
    unsigned int i;
    int colour = 0;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return -1;
    for (i = 0; i < sizeof(gfx_ucw); i++) gfx_ucw[i] = 0;
    gfx_w16(0x08, (uint16_t)x);
    gfx_w16(0x0a, (uint16_t)y);
    gfx_w16(0x0c, 1);
    for (i = 0; i < 3; i++) {
        gfx_read[i] = 0;
        gfx_w16(0x10 + i * 2,
                (uint16_t)(unsigned long)&gfx_read[i]);
    }
    bx = (uint16_t)(unsigned long)gfx_ucw;
    __asm__ volatile ("push %%es\n\tpush %%ds\n\tpop %%es\n\t"
                      "int $0x18\n\tpop %%es"
                      : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
    for (i = 0; i < 3; i++) if (gfx_read[i] & 0x80) colour |= 1 << i;
    return colour;
}

extern int mdl_clear_rect_ext(struct mdl_clear_request __far *);
extern void mdl_gfx_draw_ext(int, int, int, int, int, int, unsigned int, int, int, int, int);
extern int mdl_fill_rect_ext(struct mdl_fill_request __far *);
extern int mdl_fill_area_ext(struct mdl_fill_request __far *);
extern int mdl_paint_fill_ext(struct mdl_paint_request __far *);
extern int mdl_console_ext(int op);

int mdl_gfx_clear_rect(int x1, int y1, int x2, int y2, int inset_border)
{
    struct mdl_clear_request request;
    if (!resident_available) return -2;
    request.x1 = (int16_t)x1; request.y1 = (int16_t)y1;
    request.x2 = (int16_t)x2; request.y2 = (int16_t)y2;
    request.inset_border = (uint16_t)inset_border;
    return mdl_clear_rect_ext(FAR_AT(0x0060, (uint16_t)(unsigned long)&request,
                                     struct mdl_clear_request));
}

void mdl_gfx_draw(int x1, int y1, int x2, int y2, int colour,
                  int rectangle, unsigned int pattern,
                  int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    mdl_gfx_draw_ext(x1, y1, x2, y2, colour, rectangle, pattern,
                     clip_x1, clip_y1, clip_x2, clip_y2);
}

static int gfx_fill_call(int (*service)(struct mdl_fill_request __far *),
                         int x1, int y1, int x2, int y2,
                         int colour, int clip_x1, int clip_y1,
                         int clip_x2, int clip_y2)
{
    struct mdl_fill_request request;
    uint16_t cs = current_cs();
    uint16_t write_off;
    __asm__ volatile ("mov $paint_write_callback,%0" : "=r" (write_off));
    if (!resident_available) return -2;
    request.x1 = (int16_t)x1; request.y1 = (int16_t)y1;
    request.x2 = (int16_t)x2; request.y2 = (int16_t)y2;
    request.colour = (uint16_t)colour;
    request.clip_left = (int16_t)clip_x1;
    request.clip_right = (int16_t)clip_x2;
    request.clip_top = (int16_t)clip_y1;
    request.clip_bottom = (int16_t)clip_y2;
    request.write_pixel = (mdl_paint_write_fn)(((uint32_t)cs << 16) |
                                               write_off);
    return service(FAR_AT(0x0060, (uint16_t)(unsigned long)&request,
                          struct mdl_fill_request));
}

int mdl_gfx_fill_rect(int x1, int y1, int x2, int y2, int colour,
                      int clip_x1, int clip_y1, int clip_x2, int clip_y2)
{
    return gfx_fill_call(mdl_fill_rect_ext, x1, y1, x2, y2, colour,
                         clip_x1, clip_y1, clip_x2, clip_y2);
}

int mdl_gfx_fill_area(int x1, int y1, int x2, int y2, int colour)
{
    return gfx_fill_call(mdl_fill_area_ext, x1, y1, x2, y2, colour, 0, 0, 0, 0);
}

static uint8_t fkey_pos, fkey_rem;

static int console_ext(int op)
{
    return mdl_console_ext(op);
}

static void draw_fkey_bar(void)
{
    console_ext(0);
}

void mdl_init(void)
{
    *cursor_row() = 7;
    *cursor_col() = 0;
    con_esc = 0;
    con_span = 0;
    con_have_first = 0;
    fkey_rem = 0;
    resident_available = 1;
    draw_fkey_bar();
}

int mdl_gfx_paint_fill(int sx, int sy, int fill, int border,
                       int left, int right, int top, int bottom)
{
    struct mdl_paint_request request;
    uint16_t cs = current_cs();
    uint16_t read_off, write_off;
    __asm__ volatile ("mov $paint_read_callback,%0" : "=r" (read_off));
    __asm__ volatile ("mov $paint_write_callback,%0" : "=r" (write_off));
    if (!resident_available) return -2;
    request.sx = (int16_t)sx; request.sy = (int16_t)sy;
    request.fill = (uint16_t)fill; request.border = (uint16_t)border;
    request.left = (int16_t)left; request.right = (int16_t)right;
    request.top = (int16_t)top; request.bottom = (int16_t)bottom;
    request.workspace = FAR_AT(0x0060,
        (uint16_t)(unsigned long)&__paint_workspace, uint16_t);
    request.read_pixel = (mdl_paint_read_fn)(((uint32_t)cs << 16) | read_off);
    request.write_pixel = (mdl_paint_write_fn)(((uint32_t)cs << 16) | write_off);
    return mdl_paint_fill_ext(FAR_AT(0x0060, (uint16_t)(unsigned long)&request,
                         struct mdl_paint_request));
}

/* Fetch one glyph pattern through the BIOS font read
 * (INT 18h AH=14h, spec/bios/spec-18-14.md): DX is the code
 * form (8000h | ANK code, or JIS row << 8 | cell).  Returns
 * a pointer to the pattern bytes (the size word precedes
 * them).  A BIOS without the function leaves the buffer
 * untouched - zeroed at load - and the character plots
 * blank. */
static const uint8_t *fetch_glyph(uint16_t dx)
{
    uint16_t ax = 0x1400, bx = 0x0060;
    uint16_t cx = (uint16_t)(unsigned long)gfx_glyph;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx),
                      "+d" (dx) : : "cc", "memory");
    return gfx_glyph + 2;
}

static void plot_row8(int x, int y, uint8_t bits)
{
    int b;
    for (b = 0; b < 8; b++)
        if (bits & (0x80 >> b))
            mdl_gfx_write_pixel(x + b, y, gfx_fg);
}

static void plot_advance(int width)
{
    gfx_cur_x += width;
    if (gfx_cur_x >= 640) { gfx_cur_x = 0; gfx_cur_y += 16; }
}

static void plot_8(const uint8_t *rows)
{
    int r;
    for (r = 0; r < 16; r++)
        plot_row8(gfx_cur_x, gfx_cur_y + r, rows[r]);
    plot_advance(8);
}

static void plot_16(const uint8_t *rows)
{
    int r;
    for (r = 0; r < 16; r++) {
        plot_row8(gfx_cur_x, gfx_cur_y + r, rows[2 * r]);
        plot_row8(gfx_cur_x + 8, gfx_cur_y + r, rows[2 * r + 1]);
    }
    plot_advance(16);
}

static void scroll_up(void)
{
    console_ext(1);
}

static void text_cell(uint16_t word)
{
    uint16_t row = *cursor_row(), col = *cursor_col();
    volatile uint16_t __far *chars = FAR_AT(0xa000, 0, volatile uint16_t);
    volatile uint8_t __far *attrs = FAR_AT(0xa000, 0x2000, volatile uint8_t);
    uint16_t cell = row * 80 + col;
    chars[cell] = word;
    attrs[cell * 2] = 0xe1;
    col++;
    *cursor_col() = col;
    if (col < 80) return;
    *cursor_col() = 0;
    if (row < 23) *cursor_row() = row + 1;
    else scroll_up();
}

static void emit_byte(uint8_t c)
{
    if (c == '\n') {
        if (con_gfx) { gfx_cur_x = 0; gfx_cur_y += 16; }
        else {
            *cursor_col() = 0;
            if (*cursor_row() < 23) *cursor_row() = *cursor_row() + 1;
            else scroll_up();
        }
        return;
    }
    if (c == '\r') {
        if (con_gfx) gfx_cur_x = 0; else *cursor_col() = 0;
        return;
    }
    if (c == '\b') {
        if (!con_gfx && *cursor_col()) *cursor_col() = *cursor_col() - 1;
        return;
    }
    if (con_gfx) plot_8(fetch_glyph((uint16_t)(0x8000 | c)));
    else text_cell(c);
}

static void emit_pair(uint8_t ku, uint8_t ten)
{
    uint16_t word = (uint16_t)(((uint16_t)ten << 8) | (uint8_t)(ku - 0x20));
    uint16_t dx = (uint16_t)(((uint16_t)ku << 8) | ten);
    if (ku >= 0x29 && ku <= 0x2B) {         /* half-width: one cell */
        if (con_gfx) plot_8(fetch_glyph(dx));
        else text_cell(word);
        return;
    }
    if (con_gfx) plot_16(fetch_glyph(dx));
    else { text_cell(word); text_cell(word); }
}

static void display_putc(uint8_t c)
{
    if (con_esc) {
        con_esc = 0;
        if (c == 'K') { con_span = 1; con_have_first = 0; return; }
        if (c == 'H') { con_span = 0; con_have_first = 0; return; }
        emit_byte(0x1B);                    /* a stray ESC is a byte */
    } else if (c == 0x1B) {
        con_esc = 1;
        return;
    }
    if (con_span) {
        if (!con_have_first) {
            con_first = c;
            con_have_first = 1;
            return;
        }
        con_have_first = 0;
    fkey_rem = 0;
        emit_pair(con_first, c);
        return;
    }
    emit_byte(c);
}

static void sync_cursor(void)
{
    uint16_t ax = 0x1300;
    uint16_t dx = (uint16_t)((*cursor_row() * 80 + *cursor_col()) * 2);
    __asm__ volatile ("int $0x18" : "+a" (ax), "+d" (dx) : : "cc", "memory");
}

void mdl_putc(int c)
{
    display_putc((uint8_t)c);
    if (!con_gfx) sync_cursor();
}

void mdl_cls(void)
{
    volatile uint16_t __far *chars = FAR_AT(0xa000, 0, volatile uint16_t);
    volatile uint8_t __far *attrs = FAR_AT(0xa000, 0x2000, volatile uint8_t);
    uint16_t i;
    for (i = 0; i < 2000; i++) {
        chars[i] = 0x0020;
        attrs[i * 2] = 0xe1;
    }
    mdl_init();
}

void mdl_set_cursor(int x, int y)
{
    if (x >= 0 && x < 80) {
        *cursor_col() = (uint16_t)x;
        if (con_gfx) gfx_cur_x = x * 8;
    }
    if (y >= 0 && y < 25) {
        *cursor_row() = (uint16_t)y;
        if (con_gfx) gfx_cur_y = y * 16;
    }
    if (!con_gfx) sync_cursor();
}

int mdl_getkey(void)
{
    uint16_t ax = 0;
    uint8_t ah;
    if (fkey_rem) {
        fkey_rem--;
        return console_ext(2 + fkey_pos++);
    }
    __asm__ volatile ("int $0x18" : "+a" (ax) : : "cc", "memory");
    ah = (uint8_t)(ax >> 8);
    if ((uint8_t)(ah - 0x62) < 10) {
        fkey_pos = (uint8_t)((ah - 0x62) * 6);
        fkey_rem = 5;
        return console_ext(2 + fkey_pos++);
    }
    return ax & 0xff;
}

int mdl_cmt_open(int rate)
{
    uint16_t ax = (uint8_t)rate;
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
    return (ax >> 8) & 0xff;
}

int mdl_cmt_getc(void)
{
    uint16_t ax = 0x0100;
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
    return (ax & 0xff00) ? -1 : ax & 0xff;
}

void mdl_cmt_close(void)
{
    uint16_t ax = 0x0400;
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
}

static inline void q_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}

static inline uint8_t q_inb(uint16_t port)
{
    uint16_t val;
    __asm__ volatile ("inb %%dx, %%al" : "=a" (val) : "d" (port));
    return (uint8_t)val;
}

int mdl_com_open(void)
{
    q_outb(0x77, 0xB6);
    q_outb(0x75, 0x10); q_outb(0x75, 0x00);
    q_outb(0x32, 0x00); q_outb(0x32, 0x00);
    q_outb(0x32, 0x00); q_outb(0x32, 0x40);
    q_outb(0x32, 0x4E); q_outb(0x32, 0x37);
    return 0;
}

void mdl_com_putc(int c)
{
    while ((q_inb(0x32) & 0x01) == 0) { }
    q_outb(0x30, (uint8_t)c);
}

int mdl_com_getc(void)
{
    while ((q_inb(0x32) & 0x02) == 0) { }
    return q_inb(0x30);
}

void mdl_com_close(void)
{
    q_outb(0x32, 0x00);
}

void mdl_halt(void)
{
    __asm__ volatile ("cli");
    for (;;) __asm__ volatile ("hlt");
}
