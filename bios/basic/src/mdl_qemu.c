/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Hardware MDL. BIOS service calls remain small inline interrupt gates. */
#include <stdint.h>
#include "mdl.h"
#include "basic_internal.h"
#include "cold_using.h"

#define FAR_AT(seg, off, type) ((type __far *)(((uint32_t)(seg) << 16) | (off)))
#define PAINT_TABLE_OFF 0x2d00
static uint8_t resident_available;
extern uint8_t __paint_workspace;

#ifdef __WATCOMC__
#ifndef __attribute__
#define __attribute__(x)
#endif
uint16_t current_cs(void);
#pragma aux current_cs = "mov ax, cs" value [ax] modify exact [ax];
void q_gfx_outb(uint16_t port, uint8_t val);
#pragma aux q_gfx_outb = "out dx, al" parm [dx] [al] modify exact [];
void q_outb(uint16_t port, uint8_t val);
#pragma aux q_outb = "out dx, al" parm [dx] [al] modify exact [];
uint8_t q_inb(uint16_t port);
#pragma aux q_inb = "in al, dx" parm [dx] value [al] modify exact [al];
void int18_abc(uint16_t ax, uint16_t bx, uint16_t cx);
#pragma aux int18_abc = "int 18h" parm [ax] [bx] [cx] modify [ax bx cx];
void int18_es_ds(uint16_t ax, uint16_t bx, uint16_t cx);
#pragma aux int18_es_ds = "push es" "push ds" "pop es" "int 18h" "pop es" parm [ax] [bx] [cx] modify [ax bx cx];
void int18_a(uint16_t ax);
#pragma aux int18_a = "int 18h" parm [ax] modify [ax];
void int18_ad(uint16_t ax, uint16_t dx);
#pragma aux int18_ad = "int 18h" parm [ax] [dx] modify [ax dx];
uint16_t int18_getkey(void);
#pragma aux int18_getkey = "xor ax, ax" "int 18h" value [ax] modify exact [ax];
uint32_t int18_poll_key(uint16_t ax);
#pragma aux int18_poll_key = "xor bx, bx" "int 18h" "mov dx, bx" parm [ax] value [dx ax] modify exact [ax bx dx];
uint16_t int1a_ax(uint16_t ax);
#pragma aux int1a_ax = "int 1Ah" parm [ax] value [ax] modify [ax];
void inta3_bx(uint16_t bx);
#pragma aux inta3_bx = "int 0A3h" parm [bx] modify [ax];
uint16_t ow_pushf_cli(void);
#pragma aux ow_pushf_cli = "pushf" "pop ax" "cli" value [ax] modify exact [ax];
void ow_popf(uint16_t f);
#pragma aux ow_popf = "push ax" "popf" parm [ax] modify exact [];
void ow_cli_hlt(void);
#pragma aux ow_cli_hlt = "cli" "hlt_lp: hlt" "jmp hlt_lp" aborts;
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

static uint16_t g_cursor_row;
static uint16_t g_cursor_col;

static volatile uint16_t __far *cursor_row(void)
{ return (volatile uint16_t __far *)&g_cursor_row; }

static volatile uint16_t __far *cursor_col(void)
{ return (volatile uint16_t __far *)&g_cursor_col; }

static uint8_t gfx_ucw[0x50];
static uint8_t digital_palette[8] = {0, 1, 2, 3, 4, 5, 6, 7};
static uint8_t gfx_pattern;
static uint8_t gfx_read[3];

static uint8_t con_esc, con_span, con_first, con_have_first;
static uint8_t text_attr = 0xe1;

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
#ifdef __WATCOMC__
    int18_abc(ax, bx, cx);
    ax = display_switch < 2 ? 0x4000 : 0x4100;
    int18_abc(ax, bx, cx);
#else
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
    ax = display_switch < 2 ? 0x4000 : 0x4100;
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
#endif
}

void mdl_gfx_set_foreground(int colour)
{
    /* GCOLOR1 (INT A3h): the parameter list at DS:BX is
     * +0 unused, +1 background, +2 border, +3 foreground,
     * +5 palette mode; FFh leaves a field unchanged, so only
     * the foreground field carries a value here.  The BIOS
     * side publishes it in the graph-LIO state cell, where
     * the LIO drawing services pick it up as their default
     * colour. */
    static uint8_t lio_color1[6] = { 0, 0xFF, 0xFF, 0, 0, 0xFF };
    uint16_t bx;
    lio_color1[3] = (uint8_t)colour;
    bx = (uint16_t)(unsigned long)lio_color1;
#ifdef __WATCOMC__
    inta3_bx(bx);
#else
    __asm__ volatile ("int $0xa3" : : "b" (bx) : "cc", "memory");
#endif
}

void mdl_gfx_set_border(int colour)
{
    uint16_t ax = 0x4400;
    uint16_t bx = (uint16_t)(unsigned long)gfx_ucw;
    uint16_t cx = 0xb000;
    gfx_ucw[1] = (uint8_t)(colour & 7) << 4;
#ifdef __WATCOMC__
    int18_abc(ax, bx, cx);
#else
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
#endif
}

void mdl_gfx_set_palette(int index, int colour)
{
    uint16_t ax = 0x4300, bx = (uint16_t)(unsigned long)gfx_ucw, cx = 0;
    int i;
    digital_palette[index] = (uint8_t)colour;
    for (i = 0; i < 4; i++)
        gfx_ucw[4 + i] = (uint8_t)((digital_palette[6 - i * 2] << 4) |
                                    digital_palette[7 - i * 2]);
#ifdef __WATCOMC__
    int18_abc(ax, bx, cx);
#else
    __asm__ volatile ("int $0x18" : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
#endif
}

#ifndef __WATCOMC__
static inline void q_gfx_outb(uint16_t port, uint8_t val)
{
    uint16_t v = val;
    __asm__ volatile ("outb %%al, %%dx" : : "a" (v), "d" (port));
}
#endif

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
#ifdef __WATCOMC__
    int18_es_ds(ax, bx, cx);
#else
    __asm__ volatile ("push %%es\n\tpush %%ds\n\tpop %%es\n\t"
                      "int $0x18\n\tpop %%es"
                      : "+a" (ax), "+b" (bx), "+c" (cx)
                      : : "cc", "memory");
#endif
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
    return mdl_clear_rect_ext((struct mdl_clear_request __far *)basic_near_far(&request));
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

static uint8_t fkey_pos, fkey_rem;
static uint8_t fkey_hidden;

static int console_ext(int op)
{
    return mdl_console_ext(op);
}

static void draw_fkey_bar(void)
{
    if (!fkey_hidden) console_ext(0);
}

void mdl_show_function_keys(int show)
{
    volatile uint16_t __far *chars = FAR_AT(0xa000, 24 * 160, volatile uint16_t);
    volatile uint8_t __far *attrs = FAR_AT(0xa000, 0x2000 + 24 * 160, volatile uint8_t);
    uint16_t i;

    if (show == !fkey_hidden) return;
    fkey_hidden = (uint8_t)!show;
    if (show) {
        draw_fkey_bar();
        return;
    }
    for (i = 0; i < 80; ++i) {
        chars[i] = 0x0020;
        attrs[i * 2] = 0xe1;
    }
}

void mdl_init(void)
{
    *cursor_row() = 16;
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

static void scroll_up(void)
{
    console_ext(1);
}

static void text_cell(uint16_t word)
{
    uint16_t row = *cursor_row(), col = *cursor_col();
    int width40 = (*FAR_AT(0, 0x053c, volatile uint8_t) & 2) != 0;
    volatile uint16_t __far *chars = FAR_AT(0xa000, 0, volatile uint16_t);
    volatile uint8_t __far *attrs = FAR_AT(0xa000, 0x2000, volatile uint8_t);
    uint16_t cell = row * 80 + col * (width40 ? 2 : 1);
    chars[cell] = word;
    attrs[cell * 2] = text_attr;
    col++;
    *cursor_col() = col;
    if (col < (width40 ? 40 : 80)) return;
    *cursor_col() = 0;
    if (row < 23) *cursor_row() = row + 1;
    else scroll_up();
}

static void emit_byte(uint8_t c)
{
    if (c == '\n') {
        *cursor_col() = 0;
        if (*cursor_row() < 23) *cursor_row() = *cursor_row() + 1;
        else scroll_up();
        return;
    }
    if (c == '\r') {
        *cursor_col() = 0;
        return;
    }
    if (c == '\b') {
        if (*cursor_col()) *cursor_col() = *cursor_col() - 1;
        return;
    }
    if (c == '\a') return;
    text_cell(c);
}

static void emit_pair(uint8_t ku, uint8_t ten)
{
    uint16_t word = (uint16_t)(((uint16_t)ten << 8) | (uint8_t)(ku - 0x20));
    if (ku >= 0x29 && ku <= 0x2B) {
        text_cell(word);
        return;
    }
    text_cell(word);
    text_cell((uint16_t)(word | 0x80u));
}

static void display_putc(uint8_t c)
{
    if (con_esc) {
        con_esc = 0;
        if (c == 'K') { con_span = 1; con_have_first = 0; return; }
        if (c == 'H') { con_span = 0; con_have_first = 0; return; }
        emit_byte(0x1B);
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
    uint16_t dx = (uint16_t)((*cursor_row() * 80 + *cursor_col() *
        ((*FAR_AT(0, 0x053c, volatile uint8_t) & 2) ? 2 : 1)) * 2);
#ifdef __WATCOMC__
    int18_ad(ax, dx);
#else
    __asm__ volatile ("int $0x18" : "+a" (ax), "+d" (dx) : : "cc", "memory");
#endif
}

void mdl_putc(int c)
{
    display_putc((uint8_t)c);
    sync_cursor();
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
    text_attr = 0xe1;
    *cursor_row() = 0;
    *cursor_col() = 0;
    sync_cursor();
}

void mdl_set_text_color(int colour)
{
    int fg = colour & 7;
    uint8_t attr = (uint8_t)(((fg ? fg : 7) << 5) | 0x01);
    if (colour & 8)  attr |= 0x02; /* blink */
    if (colour & 16) attr |= 0x04; /* reverse */
    text_attr = attr;
}

void mdl_get_cursor(int *x, int *y)
{
    *y = (int)*cursor_row();
    *x = (int)*cursor_col();
}

void mdl_set_cursor(int x, int y)
{
    if (x >= 0 && x < 80) *cursor_col() = (uint16_t)x;
    if (y >= 0 && y < 25) *cursor_row() = (uint16_t)y;
    sync_cursor();
}

static int getkey_raw(void)
{
    uint16_t ax = 0;
    uint8_t ah;
    if (fkey_rem) {
        fkey_rem--;
        return console_ext(2 + fkey_pos++);
    }
#ifdef __WATCOMC__
    ax = int18_getkey();
#else
    __asm__ volatile ("int $0x18" : "+a" (ax) : : "cc", "memory");
#endif
    ah = (uint8_t)(ax >> 8);
    if ((uint8_t)(ah - 0x62) < 10) {
        if (*FAR_AT(0x0060, 0x1432, volatile uint16_t)) {
            uint16_t seg = *FAR_AT(0x0060, 0x1430, volatile uint16_t);
            uint16_t xoff = *FAR_AT(seg, 0x0014, volatile uint16_t);
            if (*FAR_AT(seg, xoff + 2, volatile uint8_t))
                return (int)(0x0200u | ah); /* FEP active: pass raw F1..F10 */
        }
        fkey_pos = (uint8_t)((ah - 0x62) * 6);
        fkey_rem = 5;
        return console_ext(2 + fkey_pos++);
    }
    if (!(ax & 0xff)) {
        if (ah == 0xB5) return 0x0E; /* CTRL+XFER -> FEP mode toggle */
        if (ah == 0x35) return 0x0F; /* XFER -> FEP convert/next candidate */
        if (ah == 0x38) return 0x12; /* INS -> toggle insert mode */
        if (ah == 0x39) return 0x7F; /* DEL */
        if ((uint8_t)(ah - 0x3a) < 4) {
            static const uint8_t arrow_codes[4] = { 0x1e, 0x1d, 0x1c, 0x1f };
            if ((*FAR_AT(0, 0x053a, volatile uint8_t) & 0x10) && (ah == 0x3b || ah == 0x3c))
                return ah == 0x3b ? 0x02 : 0x06; /* Ctrl+Left / Ctrl+Right word jump */
            return arrow_codes[ah - 0x3a];
        }
    }
    return ax & 0xff;
}

static void set_cursor_visible(int visible)
{
    uint16_t ax = visible ? 0x1100 : 0x1200;
#ifdef __WATCOMC__
    int18_a(ax);
#else
    __asm__ volatile ("int $0x18" : "+a" (ax) : : "cc", "memory");
#endif
}

int mdl_getkey(void)
{
    int key;
    const volatile uint8_t __far *visible = FAR_AT(0, 0x053e, const volatile uint8_t);
    if (fkey_rem || *visible) return getkey_raw();
    set_cursor_visible(1);
    key = getkey_raw();
    set_cursor_visible(0);
    return key;
}

static int bios_poll_key(uint16_t fn, uint16_t *ax_out)
{
    uint16_t ax = 0, bx = 0;
#ifdef __WATCOMC__
    uint32_t res = int18_poll_key(fn);
    ax = (uint16_t)(res & 0xffffu);
    bx = (uint16_t)(res >> 16);
#else
    __asm__ volatile ("xor %%bx, %%bx\nint $0x18"
                      : "=a" (ax), "=b" (bx)
                      : "0" (fn)
                      : "cc", "memory");
#endif
    if ((bx >> 8) == 0)
        return 0;
    if (ax_out)
        *ax_out = ax;
    return 1;
}

int mdl_inkey(void)
{
    uint16_t key;
    if (fkey_rem) return getkey_raw();
    if (!bios_poll_key(0x0100, &key)) return -1;
    if ((uint8_t)key == 3 || (key & 0xff00u) == 0x6000u) return -1;
    return getkey_raw();
}

void mdl_text_mode(int columns, int rows)
{
    volatile uint8_t __far *mode = FAR_AT(0, 0x053c, volatile uint8_t);
    uint16_t ax = (uint16_t)(0x0a00 | (*mode & 0xfc) |
                              (columns == 40 ? 2 : 0) |
                              (rows == 20 ? 1 : 0));
#ifdef __WATCOMC__
    int18_a(ax);
#else
    __asm__ volatile ("int $0x18" : "+a" (ax) : : "cc", "memory");
#endif
}

void mdl_gfx_show_existing(void)
{
#ifdef __WATCOMC__
    q_outb(0xa6, 0);
    q_outb(0xa2, 0x0d);
#else
    __asm__ volatile ("outb %%al,$0xa6\n\tmovb $0x0d,%%al\n\toutb %%al,$0xa2"
                      : : "a" (0) : "memory");
#endif
}

uint8_t mdl_port_read(uint16_t port)
{
#ifdef __WATCOMC__
    return q_inb(port);
#else
    uint8_t value;
    __asm__ volatile ("inb %1, %0" : "=a" (value) : "Nd" (port));
    return value;
#endif
}

void mdl_port_write(uint16_t port, uint8_t value)
{
#ifdef __WATCOMC__
    q_outb(port, value);
#else
    __asm__ volatile ("outb %0, %w1" : : "a" (value), "Nd" (port));
#endif
}

int mdl_check_break(void)
{
    uint16_t ax = 0;
    uint8_t al, ah;
    if (!bios_poll_key(0x0100, &ax))
        return 0;
    al = (uint8_t)(ax & 0xff);
    ah = (uint8_t)(ax >> 8);
    if (al == 0x03 || (al == 0x00 && ah == 0x60)) {
        while (bios_poll_key(0x0500, 0))
            ;
        return 2;
    }
    if (al == 0x00 && ah == 0x3F) {
        while (bios_poll_key(0x0500, 0))
            ;
        return 3;
    }
    return 0;
}

int mdl_cmt_open(int rate)
{
    uint16_t ax = (uint8_t)rate;
#ifdef __WATCOMC__
    ax = int1a_ax(ax);
#else
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
#endif
    return (ax >> 8) & 0xff;
}

int mdl_cmt_getc(void)
{
    uint16_t ax = 0x0100;
#ifdef __WATCOMC__
    ax = int1a_ax(ax);
#else
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
#endif
    return (ax & 0xff00) ? -1 : ax & 0xff;
}

void mdl_cmt_close(void)
{
    uint16_t ax = 0x0400;
#ifdef __WATCOMC__
    (void)int1a_ax(ax);
#else
    __asm__ volatile ("int $0x1a" : "+a" (ax) : : "cc", "memory");
#endif
}

#ifndef __WATCOMC__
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
#endif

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
    while ((q_inb(0x32) & 0x02) == 0) {
        if (mdl_check_break())
            return -1;
    }
    return q_inb(0x30);
}

void mdl_com_close(void)
{
    q_outb(0x32, 0x00);
}

#ifndef __WATCOMC__
typedef int __far (*basic_num_gate_fn)(int, void __far *);
#endif

int mdl_bank_call(int service, void __far *request)
{
#ifdef __WATCOMC__
    uint16_t f = ow_pushf_cli();
    int result;
    q_outb(0x043f, 0xe4);
    result = ow_gate_0000(service, request);
    q_outb(0x043f, 0xee);
    ow_popf(f);
    return result;
#else
    basic_num_gate_fn gate =
        (basic_num_gate_fn)(void __far *)0xF8000000UL;
    int result;
    __asm__ volatile ("pushf" ::: "memory");
    __asm__ volatile ("cli" ::: "memory");
    q_outb(0x043f, 0xe4);
    result = gate(service, request);
    q_outb(0x043f, 0xee);
    __asm__ volatile ("popf" ::: "memory");
    return result;
#endif
}

void mdl_halt(void)
{
#ifdef __WATCOMC__
    ow_cli_hlt();
#else
    __asm__ volatile ("cli");
    for (;;) __asm__ volatile ("hlt");
#endif
}
