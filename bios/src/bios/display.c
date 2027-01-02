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
 *                            the text GDC and mode register 1
 *                            are programmed from AL.  Mode byte
 *                            (normal mode): bit 0 = 20 lines
 *                            (clear = 25), bit 1 = 40 columns
 *                            (clear = 80), bit 2 = ATRSEL
 *                            (set = simple graphic, clear =
 *                            vertical-line attribute), bit 3 =
 *                            KCG dot access (clear = code
 *                            access); bit 7 is the CRT type.
 *                            The mode-1 update is part of the
 *                            call, not a POST-only act: the
 *                            ITF phase leaves ATRSEL set, and
 *                            every AH=0Ah rewrites it from
 *                            bit 2, so the DOS text mode runs
 *                            with the value the mode byte
 *                            carries (data book ch. 3; NP21W
 *                            bios0x18_0a does the same).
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
 *   AH=14h  Font pattern read (spec-18-14.md): BX:CX =
 *           buffer, DX = code; the size word and the pattern
 *           are written to the buffer, registers preserved.
 *           Patterns are fetched through the CG port window
 *           (A1h/A3h code, A5h line/half, A9h data); the KCG
 *           mode port (68h) selects the ANK area per form
 *           (0Ah code access = the 8x8 set for DH=00h, 0Bh
 *           dot access = the 8x16 set for DH=80h).
 *   AH=1Ah  Gaiji definition (spec-18-1a.md): the 32-byte
 *           pattern at BX:CX + 2 is stored through the CG
 *           window for JIS rows 76h/77h only; any other row
 *           is ignored.
 *
 * GDC command numbers and parameter formats follow the
 * uPD7220 datasheet.  Ports: spec/io-map.md section 3 (text
 * GDC parameter written at 60h, status read at 60h - bit 2
 * is FIFO empty; command written at 62h, FIFO data read at
 * 62h; mode register 1 at 68h; the KCG access values
 * 0Ah/0Bh are the data book's).
 *   AH=15h  Light-pen position read (TDB BIOS ch. 3): no
 *           light pen exists in this implementation, so AH
 *           returns 1 (not pressed).  DX is defined only for
 *           the pressed state and is left unchanged; every
 *           other register is preserved.
 *   AH=17h  Buzzer start (spec-18-17.md): BSR value 06h to
 *           the system PPI control port (37h) clears port C
 *           bit 3, the active-low buzzer gate.  AH=18h
 *           Buzzer stop (spec-18-18.md): BSR value 07h sets
 *           the bit again.  Registers preserved.
 *   AH=19h  Light-pen state init (TDB BIOS ch. 3): this
 *           implementation keeps no light-pen state, so the
 *           call is claimed as a no-op.
 *   AH=1Bh  KCG access mode (spec-18-1b.md): AL = 0 selects
 *           code access (CRT_MODE bit 3 cleared, 0Ah written
 *           to port 68h), AL = 1 dot access (bit 3 set, 0Bh
 *           written); any other AL is ignored.  All
 *           registers, AX included, are preserved.
 *
 * AH=06h/09h are keyboard functions and live in keyboard.c.
 * AH=30h and up belong to the graphics module (graphics.c).
 * Still unimplemented on the text side: AH=1Ch-1Fh and
 * AH=20h-24h (CRT init / display width / cursor type /
 * 24-dot font read and define / memory-switch read and
 * write / buzzer pitch -- all defined in TDB BIOS ch. 3 but
 * without a project spec or test pair yet).
 */

#include <stdint.h>
#include "bios.h"

#define PORT_GDC_PARAM   0x60
#define PORT_GDC_STAT    0x60
#define PORT_GDC_CMD     0x62
#define PORT_GDC_MODE1   0x68
#define PORT_PPI_CTRL    0x37   /* system PPI control (BSR) */

/* CG (character generator) window, spec/io-map.md: the code
 * register takes the text-RAM code word split across two
 * ports - A1h the high byte (the JIS cell, ten), A3h the low
 * byte (the JIS row, ku, minus 20h; for ANK the code itself
 * with A1h = 0).  A5h selects the pattern line (bits 0-4)
 * and the glyph half (bit 5 set = left half, clear = right
 * half).  A9h reads the pattern byte; writing A9h stores a
 * gaiji pattern byte (rows 76h/77h only, hardware-gated). */
#define PORT_CG_CODE_HI  0xA1
#define PORT_CG_CODE_LO  0xA3
#define PORT_CG_LINE     0xA5
#define PORT_CG_DATA     0xA9

#define GDC_RESET        0x00
#define GDC_VSYNC_MASTER 0x0D
#define GDC_SYNC         0x0E
#define GDC_START        0x6B
#define GDC_STOP         0x6D
#define GDC_PRAM         0x70   /* | slot * 4 */
#define GDC_CSRFORM      0x4B
#define GDC_CURS         0x49

#define GDC_ST_FIFO_EMPTY 0x04

#define TVRAM_WORDS      4096   /* per plane: A0000-A1FFF / A2000-A3FFF */

#define MODE_20LINES     0x01
#define MODE_40COL       0x02
#define MODE_ATRSEL      0x04
#define MODE_KCG_DOT     0x08

/* SYNC parameter blocks (uPD7220 format, 8 bytes) for the
 * two column modes of the standard text screen. */
static const uint8_t sync_80[8] =
    { 0x10, 0x4E, 0x07, 0x25, 0x07, 0x07, 0x90, 0x65 };
static const uint8_t sync_40[8] =
    { 0x10, 0x26, 0x07, 0x25, 0x07, 0x07, 0x90, 0x65 };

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
    uint16_t len = (uint16_t)(lines_raster << 4);
    gdc_cmd((uint8_t)(GDC_PRAM | (slot * 4)));
    gdc_param((uint8_t)(start_chars & 0xFF));
    gdc_param((uint8_t)(start_chars >> 8));
    gdc_param((uint8_t)(len & 0xFF));
    gdc_param((uint8_t)((len >> 8) | 0x40));
}

/* CSRFORM from the work-area state (uPD7220 3-byte form):
 *   byte 0: DC (bit 7) | LR (lines per row - 1, bits 4..0)
 *   byte 1: BL/BR (bits 7..5) | SC (cursor top line, bits 4..0)
 *   byte 2: EC (cursor bottom line, bits 7..3) | BR (bits 2..0) */
static void csrform_apply(void)
{
    uint8_t lines = wa_rd8(WA_CRT_LINES);
    uint8_t lr = (uint8_t)((lines > 0 ? lines - 1 : 15) & 0x1F);
    uint8_t dc = wa_rd8(WA_CRT_CURON) ? 0x80 : 0x00;
    uint8_t bl = (uint8_t)((wa_rd8(WA_CRT_BLINK) ? 0x80 : 0x00) | ((12 & 3) << 5));
    gdc_cmd(GDC_CSRFORM);
    gdc_param((uint8_t)(dc | lr));
    gdc_param((uint8_t)(bl | 0));
    gdc_param((uint8_t)((lr << 3) | (12 >> 2)));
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
    uint8_t lines20 = (al & MODE_20LINES) ? 1 : 0;
    int i;

    wa_wr8(WA_CRT_MODE,
           (uint8_t)((wa_rd8(WA_CRT_MODE) & 0x80u) | (al & 0x7Fu)));
    wa_wr8(WA_CRT_LINES,
           IMG_PTR(seg, &cell_table[1][lines20], const uint8_t)[0]);

    if (al & MODE_40COL)
        syncp = IMG_PTR(seg, sync_40, const uint8_t);
    else
        syncp = IMG_PTR(seg, sync_80, const uint8_t);

    gdc_cmd(GDC_RESET);
    gdc_cmd(GDC_SYNC);
    for (i = 0; i < 8; i++)
        gdc_param(syncp[i]);
    gdc_cmd(GDC_VSYNC_MASTER);
    gdc_cmd(0x47);  /* GDC_PITCH */
    gdc_param((al & MODE_40COL) ? 40 : 80);

    /* Mode register 1 follows the mode byte (the port is
     * bit-addressed: value = register * 2 + bit).  ATRSEL
     * (register 0) selects what the text attribute's
     * vertical-line bit means; left set from the ITF phase
     * it turns frame rules into simple-graphic mosaics, so
     * it is rewritten on every mode set, together with
     * COLUMN (register 2) and the KCG access mode
     * (register 5). */
    outb(PORT_GDC_MODE1, (al & MODE_ATRSEL) ? 0x01 : 0x00);
    outb(PORT_GDC_MODE1, (al & MODE_40COL) ? 0x05 : 0x04);
    outb(PORT_GDC_MODE1, (al & MODE_KCG_DOT) ? 0x0B : 0x0A);

    pram_load_area(0, (uint16_t)(wa_rd16(WA_CRT_AREA) >> 1),
                   (uint16_t)(25 * wa_rd8(WA_CRT_LINES)));
    csrform_apply();
    curs_apply();
    if (wa_rd8(WA_CRT_DISPON))
        gdc_cmd(GDC_START);
}

void disp_vram_clear_n(uint8_t ch, uint8_t at, uint16_t words)
{
    volatile uint16_t __far *charp =
        (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attrp =
        (volatile uint16_t __far *)0xA0002000UL;
    uint16_t i;
    for (i = 0; i < words; i++) {
        charp[i] = ch;
        /* The last 16 words contain the published memory switches in
         * every other low byte.  DOS reads these after boot menus clear
         * the screen, so preserve them while clearing the other bytes. */
        if (i >= 4081 && (i & 1))
            attrp[i] = (uint8_t)attrp[i];
        else
            attrp[i] = at;
    }
}

void disp_vram_clear(uint8_t ch, uint8_t at)
{
    disp_vram_clear_n(ch, at, TVRAM_WORDS);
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

static void h_area_set_multi(struct saved_regs __far *r)
{
    uint8_t dh = (uint8_t)(r->dx >> 8);
    uint8_t dl = (uint8_t)(r->dx & 0xFF);
    const uint16_t __far *tbl =
        (const uint16_t __far *)(((uint32_t)r->bx << 16) | r->cx);
    uint8_t cell = wa_rd8(WA_CRT_LINES);
    uint8_t i;

    wa_wr16(0x053E, r->cx);
    wa_wr16(0x0540, r->bx);
    wa_wr8(0x0547, dh);
    wa_wr8(0x053D, dl);

    for (i = 0; i < dl && (uint8_t)(dh + i) < 4; i++) {
        uint16_t start_bytes = tbl[i * 2];
        uint16_t lines = tbl[i * 2 + 1];
        pram_load_area((uint8_t)(dh + i), (uint16_t)(start_bytes >> 1),
                       (uint16_t)(lines * cell));
    }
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

/* ---- font access (spec-18-14.md / spec-18-1a.md) ---- */

static uint8_t cg_fetch(uint8_t code_hi, uint8_t code_lo,
                        uint8_t line, int right)
{
    outb(PORT_CG_CODE_HI, code_hi);
    outb(PORT_CG_CODE_LO, code_lo);
    outb(PORT_CG_LINE, (uint8_t)((line & 0x1F) | (right ? 0x00 : 0x20)));
    return inb(PORT_CG_DATA);
}

static void cg_store(uint8_t code_hi, uint8_t code_lo,
                     uint8_t line, int right, uint8_t v)
{
    outb(PORT_CG_CODE_HI, code_hi);
    outb(PORT_CG_CODE_LO, code_lo);
    outb(PORT_CG_LINE, (uint8_t)((line & 0x1F) | (right ? 0x00 : 0x20)));
    outb(PORT_CG_DATA, v);
}

static volatile uint8_t __far *font_buffer(struct saved_regs __far *r)
{
    return (volatile uint8_t __far *)(((uint32_t)r->bx << 16) |
                                      (uint16_t)r->cx);
}

static void h_font_read(struct saved_regs __far *r)
{
    uint8_t dh = (uint8_t)(r->dx >> 8);
    uint8_t dl = (uint8_t)(r->dx & 0xFF);
    volatile uint8_t __far *buf = font_buffer(r);
    int i;

    if (dh == 0x00 || dh == 0x80) {         /* ANK 8x8 / ANK 8x16 */
        /* The KCG mode selects which ANK area the window
         * serves: code access (0Ah) the 8x8 set, dot access
         * (0Bh) the 8x16 set.  The mode is left selected;
         * whether the genuine handler restores it is
         * UNVERIFIED (spec-18-14.md). */
        outb(PORT_GDC_MODE1, dh == 0x00 ? 0x0A : 0x0B);
        buf[0] = dh == 0x00 ? 0x01 : 0x02;  /* size word low: height */
        buf[1] = 0x01;                      /* size word high: width */
        for (i = 0; i < (dh == 0x00 ? 8 : 16); i++)
            buf[2 + i] = cg_fetch(0, dl, (uint8_t)i, 0);
        return;
    }
    if (dh >= 0x29 && dh <= 0x2B) {         /* half-width kanji 8x16 */
        buf[0] = 0x02;
        buf[1] = 0x01;
        for (i = 0; i < 16; i++)
            buf[2 + i] = cg_fetch(dl, (uint8_t)(dh - 0x20),
                                  (uint8_t)i, 0);
        return;
    }
    /* Full-width kanji 16x16: the buffer order is
     * row-interleaved (left, right per row); the CG window
     * serves one half at a time, so fetch per row. */
    buf[0] = 0x02;
    buf[1] = 0x02;
    for (i = 0; i < 16; i++) {
        buf[2 + 2 * i] = cg_fetch(dl, (uint8_t)(dh - 0x20),
                                  (uint8_t)i, 0);
        buf[2 + 2 * i + 1] = cg_fetch(dl, (uint8_t)(dh - 0x20),
                                      (uint8_t)i, 1);
    }
}

static void h_gaiji_define(struct saved_regs __far *r)
{
    uint8_t dh = (uint8_t)(r->dx >> 8);
    uint8_t dl = (uint8_t)(r->dx & 0xFF);
    volatile uint8_t __far *buf = font_buffer(r);
    int i;

    if (dh != 0x76 && dh != 0x77)
        return;                     /* only the gaiji rows take effect */
    for (i = 0; i < 16; i++) {
        cg_store(dl, (uint8_t)(dh - 0x20), (uint8_t)i, 0,
                 buf[2 + 2 * i]);
        cg_store(dl, (uint8_t)(dh - 0x20), (uint8_t)i, 1,
                 buf[2 + 2 * i + 1]);
    }
}

/* AH=15h: light-pen position read.  No light pen is attached,
 * so the state is always "not pressed" (AH = 1); DX carries a
 * position only in the pressed state and is left alone. */
static void h_lightpen_read(struct saved_regs __far *r)
{
    r->ax = (uint16_t)((r->ax & 0x00FFu) | 0x0100u);
}

/* AH=17h / AH=18h: buzzer start / stop (spec-18-17.md,
 * spec-18-18.md).  One BSR write to the PPI control port
 * clears / sets port C bit 3, the active-low buzzer gate;
 * the buzzer frequency itself is not programmed here.
 * AH=19h (light-pen press-state init) keeps no state and is
 * claimed as a bare no-op in the dispatch below. */
static void h_buzzer_bsr(uint8_t v)
{
    outb(PORT_PPI_CTRL, v);
}

/* AH=1Bh: KCG access mode (spec-18-1b.md). */
static void h_kcg_mode(struct saved_regs __far *r)
{
    uint8_t al = (uint8_t)(r->ax & 0xFF);
    if (al == 0) {
        wa_wr8(WA_CRT_MODE, (uint8_t)(wa_rd8(WA_CRT_MODE) & ~0x08u));
        outb(PORT_GDC_MODE1, 0x0A);
    } else if (al == 1) {
        wa_wr8(WA_CRT_MODE, (uint8_t)(wa_rd8(WA_CRT_MODE) | 0x08u));
        outb(PORT_GDC_MODE1, 0x0B);
    }
}

int display_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x0A: disp_mode_set((uint8_t)(r->ax & 0xFF), seg); return 1;
    case 0x0B: h_mode_sense(r);                             return 1;
    case 0x0C: disp_start();                                return 1;
    case 0x0D: h_display_stop();                            return 1;
    case 0x0E: h_area_set(r);                               return 1;
    case 0x0F: h_area_set_multi(r);                         return 1;
    case 0x10: h_cursor_type(r);                            return 1;
    case 0x11: disp_cursor_start();                         return 1;
    case 0x12: h_cursor_stop();                             return 1;
    case 0x13: disp_cursor_pos(r->dx);                      return 1;
    case 0x14: h_font_read(r);                              return 1;
    case 0x16: disp_vram_clear((uint8_t)(r->dx & 0xFF),
                               (uint8_t)(r->dx >> 8));     return 1;
    case 0x15: h_lightpen_read(r);                          return 1;
    case 0x17: h_buzzer_bsr(0x06);                          return 1;
    case 0x18: h_buzzer_bsr(0x07);                          return 1;
    case 0x19:                                              return 1;
    case 0x1A: h_gaiji_define(r);                           return 1;
    case 0x1B: h_kcg_mode(r);                               return 1;
    default:                                                return 0;
    }
}
