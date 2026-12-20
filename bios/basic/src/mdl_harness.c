/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Memory-injected MDL for the Unicorn test harness. */
#include <stdint.h>
#include "mdl.h"
#include "basic_internal.h"
#include "cold_using.h"

#define PAINT_TABLE_OFF 0x2d00
static uint8_t resident_available;
extern uint8_t __paint_workspace;

static volatile uint8_t __far *at(uint16_t seg, uint16_t off)
{
    return (volatile uint8_t __far *)(((uint32_t)seg << 16) | off);
}

#ifdef __WATCOMC__
uint16_t current_cs(void);
#pragma aux current_cs = "mov ax, cs" value [ax] modify exact [ax];
#else
static uint16_t current_cs(void)
{
    uint16_t cs;
    __asm__ volatile ("mov %%cs,%0" : "=r" (cs));
    return cs;
}
#endif

int __far __attribute__((used, noinline)) paint_read_callback(int x, int y)
{ return mdl_gfx_read_pixel(x, y); }
void __far __attribute__((used, noinline)) paint_write_callback(int x, int y, int colour)
{ mdl_gfx_write_pixel(x, y, colour); }

extern int mdl_clear_rect_ext(struct mdl_clear_request __far *);
extern void mdl_gfx_draw_ext(int, int, int, int, int, int, unsigned int, int, int, int, int);
extern int mdl_fill_rect_ext(struct mdl_fill_request __far *);
extern int mdl_fill_area_ext(struct mdl_fill_request __far *);
extern int mdl_paint_fill_ext(struct mdl_paint_request __far *);

void mdl_init(void)
{
    *(volatile uint16_t __far *)at(0xc000, 0) = 0;
    *at(0xc000, 2) = 3;
    resident_available = 1;
}

int mdl_gfx_paint_fill(int sx, int sy, int fill, int border,
                       int left, int right, int top, int bottom)
{
    struct mdl_paint_request request;
    uint16_t cs = current_cs();
#ifdef __WATCOMC__
    uint16_t read_off = (uint16_t)(void __near *)paint_read_callback;
    uint16_t write_off = (uint16_t)(void __near *)paint_write_callback;
#else
    uint16_t read_off, write_off;
    __asm__ volatile ("mov $paint_read_callback,%0" : "=r" (read_off));
    __asm__ volatile ("mov $paint_write_callback,%0" : "=r" (write_off));
#endif
    if (!resident_available) return -2;
    request.sx = (int16_t)sx; request.sy = (int16_t)sy;
    request.fill = (uint16_t)fill; request.border = (uint16_t)border;
    request.left = (int16_t)left; request.right = (int16_t)right;
    request.top = (int16_t)top; request.bottom = (int16_t)bottom;
    request.workspace = (uint16_t __far *)basic_near_far(&__paint_workspace);
    request.read_pixel = (mdl_paint_read_fn)(((uint32_t)cs << 16) | read_off);
    request.write_pixel = (mdl_paint_write_fn)(((uint32_t)cs << 16) | write_off);
    return mdl_paint_fill_ext((struct mdl_paint_request __far *)basic_near_far(&request));
}

/* ---- console display assembly (spec/basic/kanji-display.md) ----
 * The interpreter emits the genuine byte stream: single bytes,
 * and double-byte characters bracketed by KI (ESC K) / KO
 * (ESC H) as JIS X 0208 byte pairs.  The assembly lives here,
 * in the display layer: on the text screen a pair becomes a
 * text-RAM code word (ten << 8 | (ku - 20h); JIS rows
 * 29h-2Bh are half-width and take one cell), on a graphics
 * screen the glyph is fetched from the font image and
 * plotted (ANK 8 dots advance, kanji 16).  The harness loads
 * the project font image at segment 5000h; the fetch mirrors
 * the BIOS AH=14h buffer form (spec/bios/spec-18-14.md). */
static uint8_t con_col, con_row;
static uint8_t con_esc, con_span, con_first, con_have_first;

static uint8_t text_attr = 0xe1;

void mdl_set_text_color(int colour)
{
    int fg;
    uint8_t attr;
    if (colour == 4) { text_attr = 0xE5; return; } /* NEC-BASIC for PC98 text reverse white */
    fg = colour & 7;
    attr = (uint8_t)(((fg ? fg : 7) << 5) | 0x01);
    if (colour & 8)  attr |= 0x02; /* blink */
    if (colour & 16) attr |= 0x04; /* reverse */
    text_attr = attr;
}

static void text_cell(uint16_t word)
{
    volatile uint8_t __far *chars = at(0xa000, 0);
    volatile uint8_t __far *attrs = at(0xa000, 0x2000);
    uint16_t cell = (uint16_t)con_row * 80 + con_col;
    chars[cell * 2] = (uint8_t)word;
    chars[cell * 2 + 1] = (uint8_t)(word >> 8);
    attrs[cell * 2] = text_attr;
    if (++con_col >= 80) {
        con_col = 0;
        if (con_row < 24) con_row++;
    }
}

static void emit_byte(uint8_t c)
{
    if (c == '\n') {
        con_col = 0; if (con_row < 24) con_row++;
        return;
    }
    if (c == '\r') {
        con_col = 0;
        return;
    }
    if (c == '\b') {
        if (con_col) con_col--;
        return;
    }
    if (c == '\a') return;
    text_cell(c);
}

static void emit_pair(uint8_t ku, uint8_t ten)
{
    uint16_t word = (uint16_t)(((uint16_t)ten << 8) | (uint8_t)(ku - 0x20));
    text_cell(word);
    if (!(ku >= 0x29 && ku <= 0x2B))
        text_cell((uint16_t)(word | 0x80u)); /* the right-half cell */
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
        emit_pair(con_first, c);
        return;
    }
    emit_byte(c);
}

void mdl_putc(int c)
{
    volatile uint8_t __far *mem = at(0xc000, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    mem[0x10 + n] = (uint8_t)c;
    *(volatile uint16_t __far *)mem = n + 1;
    display_putc((uint8_t)c);
}

void mdl_cls(void)
{
    volatile uint8_t __far *chars = at(0xa000, 0);
    volatile uint8_t __far *attrs = at(0xa000, 0x2000);
    int i;
    *(volatile uint16_t __far *)at(0xc000, 0) = 0;
    for (i = 0; i < 2000; i++) {
        chars[i * 2] = 0x20;
        chars[i * 2 + 1] = 0;
        attrs[i * 2] = 0xe1;
    }
    text_attr = 0xe1;
    con_col = 0;
    con_row = 0;
}

void mdl_set_cursor(int x, int y)
{
    if (x >= 0 && x < 80) con_col = x;
    if (y >= 0 && y < 25) con_row = y;
}

#ifdef __WATCOMC__
void h_outb(uint16_t port, uint8_t val);
#pragma aux h_outb = "out dx, al" parm [dx] [al] modify exact [];
#else
static inline void h_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}
#endif

void mdl_gfx_write_pixel(int x, int y, int colour)
{
    uint16_t off;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return;
    h_outb(0x7c, 0xc8);
    h_outb(0x7e, (colour & 1) ? 0xff : 0);
    h_outb(0x7e, (colour & 2) ? 0xff : 0);
    h_outb(0x7e, (colour & 4) ? 0xff : 0);
    h_outb(0x7e, 0);
    off = (uint16_t)(y * 80 + (x >> 3));
    *at(0xa800, off) = (uint8_t)(0x80U >> (x & 7));
    h_outb(0x7c, 0);
}

int mdl_gfx_read_pixel(int x, int y)
{
    int plane, colour = 0;
    if (x < 0 || x >= 640 || y < 0 || y >= 400) return -1;
    for (plane = 0; plane < 3; plane++) {
        uint16_t off = (uint16_t)(y * 80 + (x >> 3));
        volatile uint8_t __far *p = at((uint16_t)(0xa800 + plane * 0x800), off);
        if (*p & (0x80U >> (x & 7))) colour |= 1 << plane;
    }
    return colour;
}

int mdl_gfx_clear_rect(int x1, int y1, int x2, int y2, int inset_border)
{
    struct mdl_clear_request request;
    if (!resident_available) return -2;
    request.x1 = (int16_t)x1; request.y1 = (int16_t)y1;
    request.x2 = (int16_t)x2; request.y2 = (int16_t)y2;
    request.inset_border = (uint16_t)inset_border;
    return mdl_clear_rect_ext((struct mdl_clear_request __far *)basic_near_far(&request));
}

void mdl_gfx_set_mode(int mode, int display_switch)
{
    (void)display_switch;
    *at(0xc000, 2) = (uint8_t)mode;
    /* Console output stays on the text path across all SCREEN modes
       (kanji-display.md, measured on genuine ROM). */
}

void mdl_gfx_set_foreground(int colour)
{
    (void)colour;
}

void mdl_gfx_set_border(int colour)
{
    (void)colour;
}

void mdl_gfx_set_palette(int index, int colour)
{
    (void)index; (void)colour;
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
#ifdef __WATCOMC__
    uint16_t write_off = (uint16_t)(void __near *)paint_write_callback;
#else
    uint16_t write_off;
    __asm__ volatile ("mov $paint_write_callback,%0" : "=r" (write_off));
#endif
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
    return service((struct mdl_fill_request __far *)basic_near_far(&request));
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

int mdl_getkey(void)
{
    volatile uint8_t __far *mem = at(0xc800, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint8_t c = mem[0x10 + n];
    if (!c) return 0x0d;
    *(volatile uint16_t __far *)mem = n + 1;
    return c;
}

int mdl_inkey(void)
{
    volatile uint8_t __far *mem = at(0xc800, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint8_t c = mem[0x10 + n];
    if (!c || c == 3) return -1;
    *(volatile uint16_t __far *)mem = n + 1;
    return c;
}

void mdl_text_mode(int columns, int rows)
{
    (void)columns;
    (void)rows;
}

void mdl_gfx_show_existing(void) { }
void mdl_show_function_keys(int show) { (void)show; }
uint8_t mdl_port_read(uint16_t port)
{
    (void)port;
    return 0xFF;
}

void mdl_port_write(uint16_t port, uint8_t value)
{
    (void)port;
    (void)value;
}

int mdl_check_break(void)
{
    volatile uint8_t __far *mem = at(0xc800, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    if (mem[0x10 + n] == 0x03) {
        *(volatile uint16_t __far *)mem = n + 1;
        return 1;
    }
    return 0;
}

void mdl_get_cursor(int *x, int *y)
{
    *x = con_col;
    *y = con_row;
}

int mdl_cmt_open(int rate)
{
    (void)rate;
    *(volatile uint16_t __far *)at(0xca00, 0) = 0;
    return 0;
}

int mdl_cmt_getc(void)
{
    volatile uint8_t __far *mem = at(0xca00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint16_t len = *(volatile uint16_t __far *)(mem + 2);
    if (n >= len) return -1;
    *(volatile uint16_t __far *)mem = n + 1;
    return mem[0x10 + n];
}

void mdl_cmt_close(void) { }

int mdl_com_open(void)
{
    *(volatile uint16_t __far *)at(0xcc00, 0) = 0;
    *(volatile uint16_t __far *)at(0xce00, 0) = 0;
    return 0;
}

void mdl_com_putc(int c)
{
    volatile uint8_t __far *mem = at(0xcc00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    mem[0x10 + n] = (uint8_t)c;
    *(volatile uint16_t __far *)mem = n + 1;
}

int mdl_com_getc(void)
{
    volatile uint8_t __far *mem = at(0xce00, 0);
    uint16_t n = *(volatile uint16_t __far *)mem;
    uint16_t len = *(volatile uint16_t __far *)(mem + 2);
    if (n >= len) return -1;
    *(volatile uint16_t __far *)mem = n + 1;
    return mem[0x10 + n];
}

void mdl_com_close(void) { }

typedef int __far (*basic_num_gate_fn)(int, void __far *);

int mdl_bank_call(int service, void __far *request)
{
#ifdef __WATCOMC__
    return ow_gate_0000(service, request);
#else
    /* The harness pre-maps the module image at F8000h (the
       flat model has no paging), so the gate is called
       directly; the QEMU path pages the bank in first. */
    basic_num_gate_fn gate =
        (basic_num_gate_fn)(void __far *)0xF8000000UL;
    return gate(service, request);
#endif
}

void mdl_halt(void)
{
    for (;;) { }
}
