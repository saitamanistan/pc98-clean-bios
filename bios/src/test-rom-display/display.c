/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* test-rom-display -- INT 18h text-display subset, implemented in C
 * for the M0 size measurement (spec/bios/minimal-boot.md sections 4
 * and 8).
 *
 * Contracts implemented (NEC PC-9800 Technical Data Book, BIOS
 * volume, ch. 3 "CRT BIOS"; census phase 3 section 2.1;
 * spec/memory-map.md for the work-area cells):
 *
 *   AH=0Ah  CRT mode set:    AL is stored into the CRT status
 *                            table (work area CRT_MODE, 053Ch)
 *                            and the text GDC (master) plus the
 *                            line-counter mode are programmed
 *                            from AL and the system-defined
 *                            parameters.  All registers kept.
 *   AH=0Bh  CRT mode sense:  AL returns the byte stored by the
 *                            mode set.  All other registers kept.
 *   AH=0Ch  Display start:   display-start request to the text
 *                            GDC.  All registers kept.
 *   AH=0Dh  Display stop:    display-stop request.  All kept.
 *   AH=0Eh  Area set (one):  DX = start address (low 16 bits of
 *                            the text-VRAM CPU address).  All
 *                            registers except DX kept.
 *   AH=10h  Cursor type set: AL = 0 blink, 1 steady; issues
 *                            CSRFORM with the system-defined
 *                            cursor shape for the CRT type.
 *                            All registers kept.
 *   AH=11h  Cursor start:    show the cursor.  All kept.
 *   AH=12h  Cursor stop:     hide the cursor.  All kept.
 *   AH=13h  Cursor position: DX = cursor position as a text-
 *                            VRAM CPU byte address (low 16
 *                            bits).  All registers kept.
 *   AH=16h  Text VRAM init:  fill the whole text VRAM; DL is
 *                            the fill character for the display
 *                            (character-code) area, DH for the
 *                            attribute area; the odd byte of
 *                            every word is cleared to zero.
 *                            AH and DX are not preserved.
 *
 * GDC command numbers and parameter formats follow the
 * uPD7220 datasheet (CSRFORM = 4Bh is also the value the data
 * book names).  The SYNC parameter bytes below are in datasheet
 * format for the standard modes; the genuine ROMs exact bytes
 * are a measurement item (spec/bios/minimal-boot.md section 10), and
 * are constants of the same size in any faithful implementation.
 *
 * Port assignments: spec/io-map.md section 3 (text GDC
 * parameter 60h, command/status 62h, mode register 1 at 68h).
 * The KCG access writes to port 68h (0Ah = code access,
 * 0Bh = dot access) are the values the data book itself shows.
 */

#include <stdint.h>
#include "display.h"

/* ---- ports (spec/io-map.md) ---- */
#define PORT_GDC_PARAM   0x60
#define PORT_GDC_CMD     0x62
#define PORT_GDC_MODE1   0x68

/* ---- uPD7220 commands ---- */
#define GDC_RESET        0x00
#define GDC_VSYNC_MASTER 0x0D
#define GDC_SYNC         0x6F
#define GDC_START        0x6B
#define GDC_STOP         0x6D
#define GDC_PRAM         0x70   /* | word address 0..15 */
#define GDC_CSRFORM      0x4B
#define GDC_CURS         0x49

#define GDC_ST_FIFO_EMPTY 0x04  /* status bit: command FIFO empty */

/* ---- work-area cells (spec/memory-map.md) ---- */
#define WA_CRT_MODE      0x053C /* CRT_MODE status byte */
#define WA_CRT_AREA      0x0548 /* CRT_W_VRAMADR: area start word */

/* ---- text VRAM ---- */
#define TVRAM_WORDS      4096   /* per plane: A0000-A1FFF / A2000-A3FFF */

/* AL fields of AH=0Ah, normal mode (data book diagram):
 *   bit 0: columns per line (0 = 80, 1 = 40)
 *   bit 2: KCG access type (0 = code access, 1 = dot access)
 *   bit 3: CRT kind (0 = standard display, 1 = dedicated
 *          high-resolution display)
 * The remaining fields (attribute mode, the bit the data book
 * marks invalid on the PC-9801) do not change the programming
 * below beyond the mode-register write noted in the mode set. */
#define MODE_40COL       0x01
#define MODE_KCG_DOT     0x04
#define MODE_HIRES_CRT   0x08

/* Module state.  In the real BIOS these bytes live in the work
 * area / copied data segment; here they are image data so the
 * test-ROM measurement counts them. */
struct disp_state {
    uint16_t cursor_addr;  /* text-VRAM byte address (AH=13h form) */
    uint8_t  cursor_on;
    uint8_t  cursor_blink;
    uint8_t  display_on;
    uint8_t  cell_lines;   /* raster lines per character row */
};
static struct disp_state st = { 0, 1, 1, 0, 8 };

/* SYNC parameter blocks (uPD7220 format, 8 bytes) for the two
 * column modes of the standard text screen. */
static const uint8_t sync_80[8] =
    { 0x38, 0x4F, 0x5F, 0x0B, 0x63, 0x90, 0x64, 0x0C };
static const uint8_t sync_40[8] =
    { 0x38, 0x27, 0x37, 0x0B, 0x63, 0x90, 0x64, 0x0C };

/* Character-cell raster heights by screen line count
 * (data book, AH=10h table: standard CRT 25 lines -> 8,
 * 20 lines -> 10; dedicated high-resolution 25 -> 16,
 * 20 -> 20).  Indexed [hires][lines == 20]. */
static const uint8_t cell_table[2][2] = { { 8, 10 }, { 16, 20 } };

/* ---- small shared helpers ---- */

static inline void outb(uint16_t port, uint8_t v)
{
    __asm__ volatile ("outb %0, %1" :: "a" (v), "Nd" (port));
}

static inline uint8_t inb(uint16_t port)
{
    uint8_t v;
    __asm__ volatile ("inb %1, %0" : "=a" (v) : "Nd" (port));
    return v;
}

static uint8_t wa_rd8(uint16_t off)
{
    return ((volatile uint8_t __far *)0)[off];
}

static void wa_wr8(uint16_t off, uint8_t v)
{
    ((volatile uint8_t __far *)0)[off] = v;
}

static void wa_wr16(uint16_t off, uint16_t v)
{
    ((volatile uint16_t __far *)0)[off >> 1] = v;
}

/* Far pointer into this image (tables, state) from its segment. */
#define IMG_PTR(seg, sym, type)     ((type __far *)(((uint32_t)(seg) << 16) | (uint16_t)(sym)))

static void gdc_cmd(uint8_t cmd)
{
    while ((inb(PORT_GDC_CMD) & GDC_ST_FIFO_EMPTY) == 0)
        ;
    outb(PORT_GDC_CMD, cmd);
}

static void gdc_param(uint8_t v)
{
    outb(PORT_GDC_PARAM, v);
}

/* Load one display-area entry into the GDC parameter RAM:
 * slot (0..3), start in character units, length in raster
 * lines.  PRAM word layout per the uPD7220: two words per
 * area -- start address (18 bits across the pair) and the
 * line count with the area-valid flag in the high word. */
static void pram_load_area(uint8_t slot, uint16_t start_chars,
                           uint16_t lines_raster)
{
    uint8_t base = (uint8_t)(GDC_PRAM | (slot * 4));
    gdc_cmd(base);
    gdc_param((uint8_t)(start_chars & 0xFF));
    gdc_param((uint8_t)(start_chars >> 8));
    gdc_param((uint8_t)(lines_raster & 0xFF));
    gdc_param((uint8_t)((lines_raster >> 8) | 0x10));
}

/* Issue CSRFORM from the module state.  When the cursor is
 * off, the top line is placed past the bottom line, which the
 * GDC renders as no cursor. */
static void csrform_apply(uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    uint8_t top = 0;
    uint8_t bottom = (uint8_t)(s->cell_lines - 1);
    if (!s->cursor_on)
        top = 0x1F;
    gdc_cmd(GDC_CSRFORM);
    /* byte 1: cursor top (bits 0-4), blink-rate high bits,
       steady flag in bit 5 when not blinking */
    gdc_param((uint8_t)(top | (s->cursor_blink ? 0x40 : 0x20)));
    /* byte 2: cursor bottom (bits 0-4), blink rate 12 in the
       rate field (system-defined rate, data book AH=10h) */
    gdc_param((uint8_t)(bottom | (12 << 5)));
}

/* Issue CURS from the module state: the GDC cursor address is
 * in character units, so the byte address is halved. */
static void curs_apply(uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    uint16_t chars = (uint16_t)(s->cursor_addr >> 1);
    gdc_cmd(GDC_CURS);
    gdc_param((uint8_t)(chars & 0xFF));
    gdc_param((uint8_t)(chars >> 8));
    gdc_param(0);   /* dot address within the cell row */
}

/* ---- the handlers ---- */

__attribute__((noinline))
static void h_mode_sense(struct saved_regs __far *r, uint16_t seg)
{
    (void)seg;
    r->ax = (uint16_t)((r->ax & 0xFF00) | wa_rd8(WA_CRT_MODE));
}

__attribute__((noinline))
static void h_mode_set(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    uint8_t al = (uint8_t)(r->ax & 0xFF);
    const uint8_t __far *syncp;
    uint8_t hires = (al & MODE_HIRES_CRT) ? 1 : 0;
    int i;

    /* The status table store: AH=0Bh reads this byte back. */
    wa_wr8(WA_CRT_MODE, al);

    s->cell_lines = IMG_PTR(seg, &cell_table[hires][0], const uint8_t)[0];

    if (al & MODE_40COL)
        syncp = IMG_PTR(seg, sync_40, const uint8_t);
    else
        syncp = IMG_PTR(seg, sync_80, const uint8_t);

    /* Reset the text GDC, then load the SYNC block for the
     * selected mode and make this GDC the sync master. */
    gdc_cmd(GDC_RESET);
    gdc_param(0x01);            /* character mode, no interlace */
    gdc_cmd(GDC_SYNC);
    for (i = 0; i < 8; i++)
        gdc_param(syncp[i]);
    gdc_cmd(GDC_VSYNC_MASTER);

    /* KCG access type through mode register 1 (data book
     * values: 0Ah code access, 0Bh dot access). */
    outb(PORT_GDC_MODE1, (al & MODE_KCG_DOT) ? 0x0B : 0x0A);

    /* Re-apply the display area (full screen from the saved
     * start), the cursor form and the cursor position, and
     * restart the display if it was on. */
    pram_load_area(0, (uint16_t)(wa_rd8(WA_CRT_AREA) |
                   ((uint16_t)wa_rd8(WA_CRT_AREA + 1) << 8)),
                   (uint16_t)(25 * s->cell_lines));
    csrform_apply(seg);
    curs_apply(seg);
    if (s->display_on)
        gdc_cmd(GDC_START);
}

__attribute__((noinline))
static void h_display_start(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    (void)r;
    gdc_cmd(GDC_START);
    s->display_on = 1;
}

__attribute__((noinline))
static void h_display_stop(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    (void)r;
    gdc_cmd(GDC_STOP);
    s->display_on = 0;
}

__attribute__((noinline))
static void h_area_set(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    uint16_t start = r->dx;
    wa_wr16(WA_CRT_AREA, start);
    pram_load_area(0, (uint16_t)(start >> 1),
                   (uint16_t)(25 * s->cell_lines));
    /* The remaining slots are emptied: one area only. */
    pram_load_area(1, 0, 0);
    pram_load_area(2, 0, 0);
    pram_load_area(3, 0, 0);
}

__attribute__((noinline))
static void h_cursor_type(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    s->cursor_blink = (uint8_t)((r->ax & 0xFF) == 0);
    csrform_apply(seg);
}

__attribute__((noinline))
static void h_cursor_start(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    (void)r;
    s->cursor_on = 1;
    csrform_apply(seg);
    curs_apply(seg);
}

__attribute__((noinline))
static void h_cursor_stop(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    (void)r;
    s->cursor_on = 0;
    csrform_apply(seg);
}

__attribute__((noinline))
static void h_cursor_pos(struct saved_regs __far *r, uint16_t seg)
{
    struct disp_state __far *s = IMG_PTR(seg, &st, struct disp_state);
    s->cursor_addr = r->dx;
    curs_apply(seg);
}

__attribute__((noinline))
static void h_vram_init(struct saved_regs __far *r, uint16_t seg)
{
    volatile uint16_t __far *charp =
        (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attrp =
        (volatile uint16_t __far *)0xA0002000UL;
    uint16_t cval = (uint8_t)(r->dx & 0xFF);        /* DL */
    uint16_t aval = (uint8_t)(r->dx >> 8);          /* DH */
    int i;
    (void)seg;
    for (i = 0; i < TVRAM_WORDS; i++)
        charp[i] = cval;
    for (i = 0; i < TVRAM_WORDS; i++)
        attrp[i] = aval;
}

/* Dispatcher glue used by int18.c: one entry per AH in the
 * display subset; returns 1 when the AH was served here. */
int display_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    switch ((uint8_t)(r->ax >> 8)) {
    case 0x0A: h_mode_set(r, seg);     return 1;
    case 0x0B: h_mode_sense(r, seg);   return 1;
    case 0x0C: h_display_start(r, seg); return 1;
    case 0x0D: h_display_stop(r, seg); return 1;
    case 0x0E: h_area_set(r, seg);     return 1;
    case 0x10: h_cursor_type(r, seg);  return 1;
    case 0x11: h_cursor_start(r, seg); return 1;
    case 0x12: h_cursor_stop(r, seg);  return 1;
    case 0x13: h_cursor_pos(r, seg);   return 1;
    case 0x16: h_vram_init(r, seg);    return 1;
    default:                           return 0;
    }
}
