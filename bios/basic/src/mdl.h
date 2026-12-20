/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef MDL_H
#define MDL_H
#include <stdint.h>
#ifdef __WATCOMC__
#ifndef __attribute__
#define __attribute__(x)
#endif
#endif
struct mdl_gcircle {
    int16_t cx, cy, rx, ry;
    uint8_t colour, flags;
    int16_t sx, sy, ex, ey;
    uint8_t fill_colour;
};
typedef int __far (*mdl_paint_read_fn)(int, int);
typedef void __far (*mdl_paint_write_fn)(int, int, int);
/* Resident fill request (spec/bios/resident-library.md, entries 1-2):
   corners, palette, inclusive clip bounds, and the write callback. */
struct mdl_fill_request {
    int16_t x1, y1, x2, y2;
    uint16_t colour;
    int16_t clip_left, clip_right, clip_top, clip_bottom;
    mdl_paint_write_fn write_pixel;
};
/* Resident clear request (entry 3): corners and the inset flag. */
struct mdl_clear_request {
    int16_t x1, y1, x2, y2;
    uint16_t inset_border;
};
struct mdl_paint_request {
    int16_t sx, sy;
    uint16_t fill, border;
    int16_t left, right, top, bottom;
    uint16_t __far *workspace;
    mdl_paint_read_fn read_pixel;
    mdl_paint_write_fn write_pixel;
};
/* Machine-dependent layer: the ONLY code allowed to touch hardware
   (or, in the harness build, the stub surface).  See spec section 4. */
void mdl_init(void);
void mdl_putc(int c);
void mdl_cls(void);  /* clear the 80x25 text screen and home its cursor */
void mdl_set_cursor(int x, int y); /* x/y < 0 keeps current coordinate */
void mdl_set_text_color(int colour);
void mdl_gfx_write_pixel(int x, int y, int colour);
int  mdl_gfx_read_pixel(int x, int y);
int  mdl_gfx_paint_fill(int sx, int sy, int fill, int border,
                        int left, int right, int top, int bottom);
void mdl_gfx_draw(int x1, int y1, int x2, int y2, int colour,
                  int rectangle, unsigned int pattern,
                  int clip_x1, int clip_y1, int clip_x2, int clip_y2);
/* The fill/clear group calls the BIOS resident library
   (spec/bios/resident-library.md); each returns 0, or -2 when the
   resident table did not validate at cold start. */
int mdl_gfx_fill_rect(int x1, int y1, int x2, int y2, int colour,
                      int clip_x1, int clip_y1, int clip_x2, int clip_y2);
int mdl_gfx_fill_area(int x1, int y1, int x2, int y2, int colour);
int mdl_gfx_clear_rect(int x1, int y1, int x2, int y2, int inset_border);
void mdl_gfx_set_mode(int mode, int display_switch);
void mdl_gfx_set_border(int colour);
void mdl_gfx_set_palette(int index, int colour);
void mdl_gfx_set_foreground(int colour);
int  mdl_com_open(void);
void mdl_com_putc(int c);
int  mdl_com_getc(void); /* received byte 0..255, or -1 on error/end */
void mdl_com_close(void);
int  mdl_getkey(void); /* blocking key read: ASCII code of the key */
int  mdl_inkey(void); /* nonblocking: -1 if no character is pending */
void mdl_text_mode(int columns, int rows);
void mdl_gfx_show_existing(void);
void mdl_port_write(uint16_t port, uint8_t value);
uint8_t mdl_port_read(uint16_t port);
void mdl_show_function_keys(int show);
int  mdl_check_break(void); /* 0: none, 1: CTRL+C, 2: STOP key */
void mdl_get_cursor(int *x, int *y); /* the current text cursor cell */
/* Banked numeric extension module (ROM bank 2): call a
   module service through its gate at F800:0000 (services and
   request structs: cold_using.h, BASIC_NUM_SVC_*).  The QEMU
   path pages bank 2 into the F8000h window via port 043Fh
   with interrupts masked for the duration of the call and
   restores bank 7 after; the harness path calls the
   pre-mapped image directly.  Module services are short pure
   computations: while bank 2 is paged in, bank 7 (BIOS, cold
   gates) is not visible. */
int mdl_bank_call(int service, void __far *request);
void mdl_halt(void);   /* never returns */
/* Cassette byte stream (spec/bios/spec-1a-cmt.md): on the
   QEMU path these are the INT 1Ah group; on the harness
   path, a supplied buffer.  rate: 1 = CAS1: (1200 bit/s),
   2 = CAS2: (600 bit/s). */
int  mdl_cmt_open(int rate);  /* 0 = ready, nonzero = error */
int  mdl_cmt_getc(void);      /* byte 0..255, or -1 on error/end */
void mdl_cmt_close(void);
#endif
