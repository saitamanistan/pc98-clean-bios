/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * display.c -- INT 18h text-display subset (spec/bios/
 * minimal-boot.md section 4), grown from the standalone
 * test-ROM module (src/test-rom-display/) with state moved
 * from image data into the CRT work-area block: the ROM is
 * not writable on the target, so the work area carries the
 * area start (CRT_W_VRAMADR [0548h]), the lines-per-cell
 * value (CRT_RASTER [053Bh]) and the module's cursor/display
 * flags ([053Eh..0540h], the unnamed CRT work cells — the
 * named cells [054Ch..0555h] are the graphics extension
 * state, spec/memory-map.md).
 *
 * Contracts (NEC PC-9800 Technical Data Book, BIOS volume,
 * ch. 3; census phase 3 section 2.1; spec/memory-map.md):
 *
 *   AH=0Ah  CRT mode set:    AL stored at CRT_MODE [053Ch];
 *                            the text GDC and the mode
 *                            register are programmed from AL.
 *   AH=0Bh  CRT mode sense:  AL returns the stored byte.
 *   AH=0Ch  Display start / AH=0Dh display stop: the text
 *           GDC START / STOP requests.
 *   AH=0Eh  Area set (one):  DX = text-VRAM start address;
 *                            recorded at [0548h], area 0 is
 *                            reprogrammed, areas 1-3 emptied.
 *   AH=10h  Cursor type set: AL = 0 blink, 1 steady.
 *   AH=11h  Cursor start / AH=12h cursor stop: show / hide.
 *   AH=13h  Cursor position: DX = cursor position as a
 *           text-VRAM byte address.
 *   AH=16h  Text VRAM init:  fill both planes; DL = the
 *           character code, DH = the attribute; the odd byte
 *           of every word is cleared.  AH/DX not preserved.
 *
 * GDC command numbers and parameter formats follow the
 * uPD7220 datasheet.  Ports: spec/io-map.md section 3 (text
 * GDC parameter written at 60h, status read at 60h - bit 2
 * is FIFO empty; command written at 62h, FIFO data read at
 * 62h; mode register 1 at 68h; the KCG access values
 * 0Ah/0Bh are the data book's).
 * AH=06h/09h are keyboard functions and live in keyboard.c;
 * the display OUT set (0Fh, 14h, 15h, 17h-1Bh, 19h, 30h+,
 * LIO) is not implemented, per the minimal spec.
 */

#include <stdint.h>
#include "bios.h"

#define PORT_GDC_PARAM   0x60
#define PORT_GDC_STAT    0x60
#define PORT_GDC_CMD     0x62
#define PORT_GDC_MODE1   0x68

#define GDC_RESET        0x00
#define GDC_VSYNC_MASTER 0x0D
#define GDC_SYNC         0x6F
#define GDC_START        0x6B
#define GDC_STOP         0x6D
#define GDC_PRAM         0x70   /* | slot * 4 */
#define GDC_CSRFORM      0x4B
#define GDC_CURS         0x49

#define GDC_ST_FIFO_EMPTY 0x04

#define TVRAM_WORDS      4096   /* per plane: A0000-A1FFF / A2000-A3FFF */

#define MODE_40COL       0x01
#define MODE_KCG_DOT     0x04
#define MODE_HIRES_CRT   0x08

/* SYNC parameter blocks (uPD7220 format, 8 bytes) for the
 * two column modes of the standard text screen. */
static const uint8_t sync_80[8] =
    { 0x38, 0x4F, 0x5F, 0x0B, 0x63, 0x90, 0x64, 0x0C };
static const uint8_t sync_40[8] =
    { 0x38, 0x27, 0x37, 0x0B, 0x63, 0x90, 0x64, 0x0C };

/* Character-cell raster heights by screen line count
 * (data book, AH=10h table).  Indexed [hires][lines == 20];
 * the minimal set uses the 25-line column. */
static const uint8_t cell_table[2][2] = { { 8, 10 }, { 16, 20 } };

static void gdc_cmd(uint8_t cmd)
{
    while ((inb(PORT_GDC_STAT) & GDC_ST_FIFO_EMPTY) == 0)
        ;
    outb(PORT_GDC_CMD, cmd);
}

static void gdc_param(uint8_t v)
{
    outb(PORT_GDC_PARAM, v);
}

/* Load one display-area entry into the GDC parameter RAM. */
static void pram_load_area(uint8_t slot, uint16_t start_chars,
                           uint16_t lines_raster)
{
    gdc_cmd((uint8_t)(GDC_PRAM | (slot * 4)));
    gdc_param((uint8_t)(start_chars & 0xFF));
    gdc_param((uint8_t)(start_chars >> 8));
    gdc_param((uint8_t)(lines_raster & 0xFF));
    gdc_param((uint8_t)((lines_raster >> 8) | 0x10));
}

/* CSRFORM from the work-area state.  With the cursor off,
 * the top line is placed past the bottom line, which the
 * GDC renders as no cursor. */
static void csrform_apply(void)
{
    uint8_t top = 0;
    uint8_t bottom = (uint8_t)(wa_rd8(WA_CRT_LINES) - 1);
    if (!wa_rd8(WA_CRT_CURON))
        top = 0x1F;
    gdc_cmd(GDC_CSRFORM);
    gdc_param((uint8_t)(top | (wa_rd8(WA_CRT_BLINK) ? 0x40 : 0x20)));
    gdc_param((uint8_t)(bottom | (12 << 5)));
}

/* CURS from the work-area state: the GDC cursor address is
 * in character units, so the byte address is halved. */
static void curs_apply(void)
{
    uint16_t chars = (uint16_t)(wa_rd16(WA_CRT_CURAD) >> 1);
    gdc_cmd(GDC_CURS);
    gdc_param((uint8_t)(chars & 0xFF));
    gdc_param((uint8_t)(chars >> 8));
    gdc_param(0);   /* dot address within the cell row */
}

/* ---- cores (also called by POST) ---- */

void disp_mode_set(uint8_t al, uint16_t seg)
{
    const uint8_t __far *syncp;
    uint8_t hires = (al & MODE_HIRES_CRT) ? 1 : 0;
    int i;

    wa_wr8(WA_CRT_MODE, al);
    wa_wr8(WA_CRT_LINES,
           IMG_PTR(seg, &cell_table[hires][0], const uint8_t)[0]);

    if (al & MODE_40COL)
        syncp = IMG_PTR(seg, sync_40, const uint8_t);
    else
        syncp = IMG_PTR(seg, sync_80, const uint8_t);

    gdc_cmd(GDC_RESET);
    gdc_param(0x01);            /* character mode, no interlace */
    gdc_cmd(GDC_SYNC);
    for (i = 0; i < 8; i++)
        gdc_param(syncp[i]);
    gdc_cmd(GDC_VSYNC_MASTER);

    outb(PORT_GDC_MODE1, (al & MODE_KCG_DOT) ? 0x0B : 0x0A);

    pram_load_area(0, (uint16_t)(wa_rd16(WA_CRT_AREA) >> 1),
                   (uint16_t)(25 * wa_rd8(WA_CRT_LINES)));
    csrform_apply();
    curs_apply();
    if (wa_rd8(WA_CRT_DISPON))
        gdc_cmd(GDC_START);
}

void disp_vram_clear(uint8_t ch, uint8_t at)
{
    volatile uint16_t __far *charp =
        (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attrp =
        (volatile uint16_t __far *)0xA0002000UL;
    int i;
    for (i = 0; i < TVRAM_WORDS; i++)
        charp[i] = ch;
    for (i = 0; i < TVRAM_WORDS; i++)
        attrp[i] = at;
}

void disp_start(void)
{
    gdc_cmd(GDC_START);
    wa_wr8(WA_CRT_DISPON, 1);
}

void disp_cursor_start(void)
{
    wa_wr8(WA_CRT_CURON, 1);
    csrform_apply();
    curs_apply();
}

void disp_cursor_pos(uint16_t addr)
{
    wa_wr16(WA_CRT_CURAD, addr);
    curs_apply();
}

/* ---- INT 18h handlers ---- */

static void h_mode_sense(struct saved_regs __far *r)
{
    r->ax = (uint16_t)((r->ax & 0xFF00) | wa_rd8(WA_CRT_MODE));
}

static void h_display_stop(void)
{
    gdc_cmd(GDC_STOP);
    wa_wr8(WA_CRT_DISPON, 0);
}

static void h_area_set(struct saved_regs __far *r)
{
    wa_wr16(WA_CRT_AREA, r->dx);
    pram_load_area(0, (uint16_t)(r->dx >> 1),
                   (uint16_t)(25 * wa_rd8(WA_CRT_LINES)));
    pram_load_area(1, 0, 0);
    pram_load_area(2, 0, 0);
    pram_load_area(3, 0, 0);
}

static void h_cursor_type(struct saved_regs __far *r)
{
    wa_wr8(WA_CRT_BLINK, (uint8_t)((r->ax & 0xFF) == 0));
    csrform_apply();
}

static void h_cursor_stop(void)
{
    wa_wr8(WA_CRT_CURON, 0);
    csrform_apply();
}

int display_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x0A: disp_mode_set((uint8_t)(r->ax & 0xFF), seg); return 1;
    case 0x0B: h_mode_sense(r);                             return 1;
    case 0x0C: disp_start();                                return 1;
    case 0x0D: h_display_stop();                            return 1;
    case 0x0E: h_area_set(r);                               return 1;
    case 0x10: h_cursor_type(r);                            return 1;
    case 0x11: disp_cursor_start();                         return 1;
    case 0x12: h_cursor_stop();                             return 1;
    case 0x13: disp_cursor_pos(r->dx);                      return 1;
    case 0x16: disp_vram_clear((uint8_t)(r->dx & 0xFF),
                               (uint8_t)(r->dx >> 8));     return 1;
    default:                                                return 0;
    }
}
