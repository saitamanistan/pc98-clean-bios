/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * bios.h -- shared declarations for the minimal BIOS (M0,
 * spec/bios/minimal-boot.md).
 *
 * The image is linked flat at offset 0 and always executes
 * from segment E800h (the always-mapped window, banks 5-7).
 * All mutable state lives in the system work area (segment
 * 0), never in the image: the ROM is not writable.  Constant
 * tables in the image are reached through far pointers
 * formed from the executing code segment, so no handler
 * depends on the caller's DS (the pattern established by
 * src/test-rom-display/).
 */
#ifndef BIOS_H
#define BIOS_H

#include <stdint.h>

/* BIOS version, displayed in the POST banner (post.c).
 * This macro is the single place to bump when the
 * version changes; the harness case CORE-POST-BANNER
 * pins the banner text built from it. */
#define BIOS_VERSION "0.1.32"

/* Saved-register frame built by the interrupt entry stubs:
 * ES lowest, AX highest (push order AX..ES).  Handlers return
 * documented outputs by writing through the frame. */
struct saved_regs {
    uint16_t es, ds, bp, di, si, dx, cx, bx, ax;
};

/* ---- port I/O ----
 * The value is moved through AL explicitly: with "a" alone,
 * gcc-ia16 can allocate a byte constant to AH when packing
 * constants into AX, and OUT/IN only accept AL. */
#ifdef __WATCOMC__
void outb(uint16_t port, uint8_t v);
#pragma aux outb = \
    "out dx, al" \
    parm [dx] [al] \
    modify exact [];

uint8_t inb(uint16_t port);
#pragma aux inb = \
    "in al, dx" \
    parm [dx] \
    value [al] \
    modify exact [al];

uint16_t inw(uint16_t port);
#pragma aux inw = \
    "in ax, dx" \
    parm [dx] \
    value [ax] \
    modify exact [ax];

void outw(uint16_t port, uint16_t v);
#pragma aux outw = \
    "out dx, ax" \
    parm [dx] [ax] \
    modify exact [];

uint8_t cs_rd8(const char *s);
#pragma aux cs_rd8 = \
    "mov al, cs:[bx]" \
    parm [bx] \
    value [al] \
    modify exact [al];

void ow_cli(void);
#pragma aux ow_cli = "cli" modify exact [];

void ow_sti(void);
#pragma aux ow_sti = "sti" modify exact [];

void ow_hlt(void);
#pragma aux ow_hlt = "hlt" modify exact [];

void ow_sti_hlt(void);
#pragma aux ow_sti_hlt = "sti" "hlt" modify exact [];
#else
static inline void outb(uint16_t port, uint8_t v)
{
    __asm__ volatile ("mov %1, %%al\n\toutb %%al, %0"
                      :: "Nd" (port), "q" (v) : "ax");
}

static inline uint8_t inb(uint16_t port)
{
    uint8_t v;
    __asm__ volatile ("inb %1, %%al\n\tmov %%al, %0"
                      : "=q" (v) : "Nd" (port) : "ax");
    return v;
}

static inline uint16_t inw(uint16_t port)
{
    uint16_t v;
    __asm__ volatile ("inw %1, %%ax\n\tmov %%ax, %0"
                      : "=r" (v) : "Nd" (port) : "ax");
    return v;
}

static inline void outw(uint16_t port, uint16_t v)
{
    __asm__ volatile ("mov %1, %%ax\n\toutw %%ax, %0"
                      :: "Nd" (port), "r" (v) : "ax");
}
#endif

/* ---- work-area access (segment 0) ---- */
#if defined(__WATCOMC__) && defined(BIOS_EXTERN_WA)
uint8_t wa_rd8(uint16_t off);
void wa_wr8(uint16_t off, uint8_t v);
uint16_t wa_rd16(uint16_t off);
void wa_wr16(uint16_t off, uint16_t v);
#else
static inline uint8_t wa_rd8(uint16_t off)
{
    return ((volatile uint8_t __far *)0)[off];
}

static inline void wa_wr8(uint16_t off, uint8_t v)
{
    ((volatile uint8_t __far *)0)[off] = v;
}

static inline uint16_t wa_rd16(uint16_t off)
{
    return ((volatile uint16_t __far *)0)[off >> 1];
}

static inline void wa_wr16(uint16_t off, uint16_t v)
{
    ((volatile uint16_t __far *)0)[off >> 1] = v;
}
#endif

/* Far pointer into this image (tables) from its segment. */
#ifdef __WATCOMC__
#define IMG_PTR(seg, sym, type) \
    ((type __far *)(((__segment)(seg)) :> ((void __near *)(sym))))
#else
#define IMG_PTR(seg, sym, type) \
    ((type __far *)(((uint32_t)(seg) << 16) | (uint16_t)(sym)))
#endif

/* ---- work-area cells (spec/memory-map.md) ---- */
#define WA_KB_HEAD    0x0524  /* key buffer head offset word */
#define WA_KB_TAIL    0x0526  /* key buffer tail offset word */
#define WA_KB_COUNT   0x0528  /* queued key count, byte */
#define WA_KB_XFERQ   0x0529  /* plain-XFER queue opt-in (DISK-BASIC FEP) */
#define WA_KB_GROUP   0x052A  /* AH=04h group state table */
#define WA_SHIFT_STS  0x053A  /* shift state byte (AH=02h) */
#define WA_CRT_MODE   0x053C  /* CRT_MODE */
#define WA_CRT_AREA   0x0548  /* CRT_W_VRAMADR: area start word */
#define WA_CRT_CURAD  0x054A  /* cursor byte address (module state) */
#define WA_CRT_LINES  0x053B  /* CRT_RASTER: raster lines per cell */
#define WA_CRT_CURON  0x053E  /* cursor visible flag (module state) */
#define WA_CRT_BLINK  0x053F  /* cursor blink flag (module state) */
#define WA_CRT_DISPON 0x0540  /* display started flag (module state) */
#define WA_PRXCRT     0x054C  /* PRXCRT: CRT extension state */
#define WA_PRXDUPD    0x054D  /* PRXDUPD: drawing/mode state */
#define WA_PRXGLS     0x054E  /* PRXGLS: pattern work (8 bytes) */
#define WA_DISK_BOOT  0x0584  /* DISK_BOOT: 00h when no disk boot */
#define WA_FD_STK_TOP 0x0586  /* project cell: offset in SS of the
                               * INT 1Bh FD caller's frame top (its
                               * SP at the interrupt); the FD transfer
                               * path guards that frame against its
                               * own DMA (spec-1b-fdd.md, Transfers).
                               * Zero when no INT 1Bh call is in
                               * flight (the POST IPL path). */
#define WA_CA_TIM_CNT 0x058A  /* CA_TIM_CNT: the INT 1Ch interval
                               * timer count (spec-1c-02.md) */
#define WA_DISK_EQUIP 0x055C  /* DISK_EQUIP: fixed-disk presence bit */
#define WA_EXPMMSZ    0x0401  /* EXPMMSZ byte: memory above 1 MiB in
                               * 128 KiB units (spec/memory-map.md) */
#define WA_EXTMEM_HI  0x0594  /* word: MiB above the 16 MiB line
                               * (spec/memory-map.md) */
#define WA_DEV_FLAG1  0x0458  /* device-present flag: bit 1 (INT 1Ah bank) */
#define WA_DEV_FLAG2  0x05B3  /* device-present flag: bit 7 (INT 1Ah bank) */

/* ---- graph-LIO state cells (project-defined, work-area slack
 * at 05D0h; spec/basic/graphics-lio.md).  The graph-LIO
 * services (INT A0h-A8h, lio.c) keep their session state here:
 * GINIT resets the block to the documented defaults and POST
 * publishes the same defaults before any LIO call. ---- */
#define WA_LIO_FG     0x05D0  /* foreground palette number (def 7) */
#define WA_LIO_BG     0x05D1  /* background palette number (def 0) */
#define WA_LIO_BORDER 0x05D2  /* border display colour code (def 0) */
#define WA_LIO_PALMODE 0x05D3 /* palette mode 0/1/2 (def 0) */
#define WA_LIO_MODE   0x05D4  /* GSCREEN screen mode (def 0) */
#define WA_LIO_SWITCH 0x05D5  /* GSCREEN screen switch (def 0) */
#define WA_LIO_ACTIVE 0x05D6  /* GSCREEN active page (def 0) */
#define WA_LIO_DISPLAY 0x05D7 /* GSCREEN display page (def 1) */
#define WA_LIO_VX1    0x05D8  /* viewport left (def 0) */
#define WA_LIO_VY1    0x05DA  /* viewport top (def 0) */
#define WA_LIO_VX2    0x05DC  /* viewport right (def 639) */
#define WA_LIO_VY2    0x05DE  /* viewport bottom (def 399) */

/* ---- entry points (inline-asm stubs) ---- */
extern void bios_entry(void);    /* E800:0000, the POST entry */
extern void int18_entry(void);   /* INT 18h */
extern void int1b_entry(void);   /* INT 1Bh */
extern void int1a_entry(void);   /* INT 1Ah */
extern void int1c_entry(void);   /* INT 1Ch */
extern void timer_isr_entry(void); /* INT 08h, the timer IRQ */
extern void int19_entry(void);   /* INT 19h RS-232C */
extern void int1f_entry(void);   /* INT 1Fh hook + AH=90h block move */
extern void kbd_isr_entry(void); /* INT 09h, the keyboard IRQ */
extern void iret_stub(void);     /* bare IRET for unserved vectors */
extern void slave_eoi_stub(void); /* slave PIC EOI + IRET for INT 10h-17h */
extern void int08_entry(void);   /* INT 08h, the interval-timer IRQ */
extern void int0a_entry(void);   /* INT 0Ah, CRT VSYNC IRQ */

/* The INT 1Ch interval-timer services (timer.c and
 * int08.S, in the bank-7 tail section .text.timer):
 * AH=02h arms the timer, AH=03h continues it. */
void timer_set(struct saved_regs __far *r);
void timer_continue_hw(void);
void timer_arm_freerun(void);

/* ---- POST (post.c) ---- */
void post_main(uint16_t seg);

/* ---- display module (display.c) ---- */
int  display_dispatch(struct saved_regs __far *r, uint16_t seg);
void disp_mode_set(uint8_t al, uint16_t seg);
void disp_vram_clear(uint8_t ch, uint8_t at);
void disp_vram_clear_n(uint8_t ch, uint8_t at, uint16_t words);
void disp_start(void);
void disp_cursor_start(void);
void disp_cursor_pos(uint16_t addr);

/* ---- graphics module (graphics.c) ---- */
int  graphics_dispatch(struct saved_regs __far *r, uint16_t seg);
void graphics_lio_pixel(int x, int y, uint8_t colour);
void lio_circle_entry(void);
void lio_circle_dispatch(struct saved_regs __far *r);
void lio_paint1_entry(void);
void lio_paint1_dispatch(struct saved_regs __far *r);
void lio_paint2_entry(void);
void lio_paint2_dispatch(struct saved_regs __far *r);
void lio_gget_entry(void);
void lio_gget_dispatch(struct saved_regs __far *r);
void lio_gput1_entry(void);
void lio_gput1_dispatch(struct saved_regs __far *r);
void lio_groll_entry(void);
void lio_groll_dispatch(struct saved_regs __far *r);
void lio_gpoint2_entry(void);
void lio_gpoint2_dispatch(struct saved_regs __far *r);
void lio_init_state(void);
void lio_init_entry(void);
void lio_view_entry(void);
void lio_color1_entry(void);
void lio_color2_entry(void);
void lio_cls_entry(void);
void lio_pset_entry(void);
void lio_line_entry(void);
void lio_gput2_entry(void);
void lio_gscreen_entry(void);
void lio_init_dispatch(struct saved_regs __far *r);
void lio_view_dispatch(struct saved_regs __far *r);
void lio_color1_dispatch(struct saved_regs __far *r);
void lio_color2_dispatch(struct saved_regs __far *r);
void lio_cls_dispatch(struct saved_regs __far *r);
void lio_pset_dispatch(struct saved_regs __far *r);
void lio_line_dispatch(struct saved_regs __far *r);
void lio_gput2_dispatch(struct saved_regs __far *r);

/* ---- keyboard module (keyboard.c) ---- */
int  kbd_dispatch(struct saved_regs __far *r, uint16_t seg);
void kbd_init(void);
void kbd_isr_c(struct saved_regs __far *r, uint16_t seg);

/* ---- INT 1Ah cassette group (int1a.c) ---- */
void int1a_dispatch(struct saved_regs __far *r, uint16_t seg);
void pp1284_probe(void);
uint16_t int1f_dispatch(struct saved_regs __far *r, uint16_t seg);

/* ---- INT 1Bh router (int1b.c): asm only, no C entry ---- */

/* ---- FD class (fd.c) ---- */
int  fd_try_ipl(void);
void fd_probe_units(void);
#ifdef __WATCOMC__
void fd_dispatch(struct saved_regs __far *r, uint16_t seg, uint16_t guard);
#else
void fd_dispatch(struct saved_regs __far *r, uint16_t seg);
#endif
void fd_entry(void);

/* ---- POST screen printing (post_verbose.c) ---- */
uint16_t post_puts_cs(uint16_t pos, const char *s);
uint16_t post_puthex(uint16_t pos, uint16_t val, uint8_t digits);
uint16_t post_putdec(uint16_t pos, uint32_t val);
void post_verbose_lines(uint16_t conv_blocks, uint16_t equip,
                        uint16_t memsw01, uint16_t memsw23,
                        uint16_t memsw45, uint16_t memsw67);
void post_boot_outcome(int fd_rc);

#endif
