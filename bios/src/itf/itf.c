/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * itf.c -- the clean-room ITF (spec/itf/spec-itf.md): the
 * 32 KiB bank that sits in the F8000h window out of reset on
 * the 9821 generation.  It runs the earliest machine
 * bring-up -- PIC pair, the memory check with its count-up
 * screen, work-area publication, the IDE probe latch -- and
 * hands over to the main BIOS through the bank-flip
 * trampoline it plants at 0000:04F8.
 *
 * The image is linked at bank offset 4000h (itf.ld): the
 * reset vector pack.py plants at bank offset 7FF0h far-jumps
 * to F800:4000, the entry the reference firmwares also use.
 * All mutable state lives in the work area (segment 0); the
 * ROM is not writable.  Constant strings are read through CS
 * (the post_puts_cs pattern of the BIOS's post.c).
 */

#include <stdint.h>
#include "bios.h"

/* ---- work-area cells this stage owns (spec-itf.md) ---- */
#define ITF_WA_EXPMMSZ   0x0401  /* byte: 128 KiB units above 1 MiB,
                                    capped at the 16 MiB line */
#define ITF_WA_PRINTER   0x0458  /* bits 1-2 clear */
#define ITF_WA_KEYBOARD  0x0481  /* bit 6 set */
#define ITF_WA_BOOTREQ   0x04D0  /* project cell: boot menu choice
                                    (0 auto, 1 FD only, 2 IDE only) */
#define ITF_WA_TABSEEN   0x04D1  /* project cell: TAB make seen
                                    during the check (the boot
                                    menu trigger); cleared by
                                    itf_main before the first
                                    poll, set by itf_poll_tab */
#define ITF_WA_CLOCK     0x0501  /* BIOS_FLAG1 */
#define ITF_WA_DISK_EQUIP 0x055C /* word: bits 8/9 primary m/s */
#define ITF_WA_DISK_MASK 0x055D  /* dense fixed-disk mask, low nibble */
#define ITF_WA_IDE_PROBE 0x05BA  /* physical fixed-disk mask, low nibble */
#define ITF_WA_EXPANSION 0x05B3  /* bits 5-7 clear */
#define ITF_WA_CRT_BIOS  0x0597  /* 84h on this machine class */
#define ITF_WA_EXTMEM_HI 0x0594  /* word: MiB above the 16 MiB line */

/* ---- entry ----
 * Two arrivals are possible (spec-itf.md section 1): a cold
 * start (system 8255 port C bit 7 set) runs the phase; a
 * CPU-only reset (bit 7 clear, the 80286 protected-mode
 * exit) resumes through the stack pointer the BIOS parked
 * at [0406h]:[0404h].  The cold path establishes the POST
 * stack just under the work area (SS = 0, SP = 0400h) and
 * calls itf_main with the image segment as its argument. */
#ifndef __WATCOMC__
__asm__(
    ".section .text.entry,\"ax\"\n"
    ".globl itf_entry\n"
    "itf_entry:\n"
    "  cli\n"
    "  cld\n"
    "  xor %ax, %ax\n"
    "  mov %ax, %ds\n"
    "  in $0x35, %al\n"          /* system 8255 port C */
    "  test $0x80, %al\n"
    "  jnz 1f\n"
    "  mov 0x0406, %ax\n"        /* resume: parked SS:SP */
    "  mov %ax, %ss\n"
    "  mov 0x0404, %sp\n"
    "  lret\n"
    "1:\n"
    "  xor %ax, %ax\n"
    "  mov %ax, %es\n"
    "  mov %ax, %ss\n"
    "  mov $0x0400, %sp\n"       /* POST stack at 0000:0400 */
    "  push %cs\n"               /* arg: the image segment */
    "  call itf_main\n"
    "  hlt\n"                    /* itf_main never returns */
    ".previous\n"
);
#endif

void itf_main(uint16_t seg);

/* ---- text output ----
 * The check screen is written straight into text VRAM, in
 * the same form the BIOS's POST banner uses: character
 * words at A000:0000, attribute words (E1h) at A200:0000,
 * positions as row * 80 + column.  Strings live in this
 * image and are read through CS. */

#ifdef __WATCOMC__
uint8_t cs_rd8(const char *s);
#pragma aux cs_rd8 = \
    "mov al, cs:[bx]" \
    parm [bx] \
    value [al] \
    modify exact [al];
#endif

static uint16_t itf_puts_cs(uint16_t pos, const char *s)
{
    uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
    uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
    for (;;) {
        uint8_t c;
#ifdef __WATCOMC__
        c = cs_rd8(s);
#else
        __asm__ volatile ("movb %%cs:(%%bx), %0" : "=q"(c) : "b"(s));
#endif
        if (!c)
            break;
        tvram[pos] = c;
        attr[pos] = 0xE1;
        pos++;
        s++;
    }
    return pos;
}

/* Divide by 10 without the 32-bit libcall this toolchain
 * does not provide here: two divw steps (the high word,
 * then remainder:low), exact for every uint32_t. */
#ifdef __WATCOMC__
uint32_t ow_div10_step(uint16_t dx_in, uint16_t ax_in);
#pragma aux ow_div10_step = \
    "mov cx, 10" \
    "div cx" \
    parm [dx] [ax] \
    value [dx ax] \
    modify exact [ax cx dx];

static uint32_t itf_div10(uint32_t v, uint16_t __far *rem)
{
    uint16_t hi = (uint16_t)(v >> 16);
    uint16_t lo = (uint16_t)v;
    uint32_t s1 = ow_div10_step(0, hi);
    uint16_t q1 = (uint16_t)s1;
    uint16_t r1 = (uint16_t)(s1 >> 16);
    uint32_t s2 = ow_div10_step(r1, lo);
    uint16_t q2 = (uint16_t)s2;
    *rem = (uint16_t)(s2 >> 16);
    return ((uint32_t)q1 << 16) | q2;
}
#else
static uint32_t itf_div10(uint32_t v, uint16_t __far *rem)
{
    uint16_t hi = (uint16_t)(v >> 16);
    uint16_t lo = (uint16_t)v;
    uint16_t q1, r1, q2, r2;
    __asm__ ("divw %[d]" : "=a"(q1), "=d"(r1)
             : "a"(hi), "d"(0), [d]"r"(10));
    __asm__ ("divw %[d]" : "=a"(q2), "=d"(r2)
             : "a"(lo), "d"(r1), [d]"r"(10));
    *rem = r2;
    return ((uint32_t)q1 << 16) | q2;
}
#endif

static uint16_t itf_putdec(uint16_t pos, uint32_t val)
{
    uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
    uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
    char digits[6];
    int n = 0;
    if (!val)
        digits[n++] = '0';
    while (val) {
        uint16_t r;
        val = itf_div10(val, &r);
        digits[n++] = (char)('0' + (uint8_t)r);
    }
    while (n) {
        n--;
        tvram[pos] = (uint8_t)digits[n];
        attr[pos] = 0xE1;
        pos++;
    }
    return pos;
}

static void itf_clear_screen(void)
{
    volatile uint16_t __far *charp =
        (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attrp =
        (volatile uint16_t __far *)0xA0002000UL;
    volatile uint8_t __far *memsw =
        (volatile uint8_t __far *)0xA0002000UL;
    uint8_t saved[8];
    int i;
    for (i = 0; i < 8; i++)
        saved[i] = memsw[0x1FE2 + 4 * i];
    for (i = 0; i < 4096; i++) {
        charp[i] = 0x20;
        attrp[i] = 0xE1;
    }
    for (i = 0; i < 8; i++)
        memsw[0x1FE2 + 4 * i] = saved[i];
}

/* ---- text GDC bring-up ----
 * The minimum of the BIOS display core's mode set
 * (src/bios/display.c, AL = 08h form): reset, the 80-column
 * SYNC block, pitch 80, cursor form, display start -- plus
 * the early-display jobs that are this stage's by decision
 * (spec-itf.md section 5): the full four-partition PRAM
 * load, without which the text GDC has no display area to
 * scan, and the mode flip-flop set the genuine bring-up
 * leaves behind -- DISP off while programming (68h <- 0Eh),
 * ATRSEL on (01h), GRAPHIC off (02h), FONTSEL on (07h:
 * register 3 selects the 8x16 ANK glyph bank; left clear,
 * the display device renders the 8x8 bank in the top half
 * of each 16-line cell and the text looks squashed and
 * foreign -- measured against the genuine set, whose own
 * check screen already shows full-cell glyphs), 200LINE
 * on (09h: the graphics plane's line-doubling default,
 * which programs that select a 200-line graphics mode
 * themselves inherit; left clear, a 200-line playfield
 * scans out twice in the 400-line frame), and finally
 * the DISP master enable (0Fh), without which the
 * display device scans out nothing at all and the machine
 * boots to a black screen however correct VRAM is.  The
 * main BIOS reprogrammes the GDC fully in its own POST;
 * the flip-flop enables are not repeated there. */

#define GDC_PARAM 0x60
#define GDC_STAT  0x60
#define GDC_CMD   0x62
#define GDC_MODE1 0x68
#define GDC_MODE2 0x6A

static void gdc_cmd(uint8_t cmd)
{
    while ((inb(GDC_STAT) & 0x04) == 0)
        ;
    outb(GDC_CMD, cmd);
}

static void gdc_param(uint8_t v)
{
    outb(GDC_PARAM, v);
}

static const uint8_t itf_sync_80[8] =
    { 0x10, 0x4E, 0x07, 0x25, 0x07, 0x07, 0x90, 0x65 };

/* The four text display partitions (start, length) the NEC
 * firmware programs for an 80x25 screen. */
static const uint8_t itf_pram[16] =
    { 0x00, 0x00, 0xF0, 0x3F,
      0x00, 0x00, 0x10, 0x00,
      0x00, 0x00, 0x10, 0x00,
      0x00, 0x00, 0x10, 0x04 };

static void itf_text_init(uint16_t seg)
{
    const uint8_t __far *syncp = IMG_PTR(seg, itf_sync_80, const uint8_t);
    int i;
    outb(GDC_MODE1, 0x0E);              /* DISP off while programming */
    gdc_cmd(0x00);                      /* RESET */
    gdc_cmd(0x0E);                      /* SYNC */
    for (i = 0; i < 8; i++)
        gdc_param(syncp[i]);
    gdc_cmd(0x0D);                      /* VSYNC MASTER */
    gdc_cmd(0x47);                      /* PITCH */
    gdc_param(80);
    outb(GDC_MODE1, 0x0A);              /* code access mode */
    {
        const uint8_t __far *pram = IMG_PTR(seg, itf_pram, const uint8_t);
        gdc_cmd(0x70);                  /* PRAM: all 4 partitions */
        for (i = 0; i < 16; i++)
            gdc_param(pram[i]);
    }
    gdc_cmd(0x4B);                      /* CSRFORM: 8-line cells, */
    gdc_param(0x87);                    /* cursor on */
    gdc_param(0x80);
    gdc_param(0x3B);
    gdc_cmd(0x49);                      /* CURS: home */
    gdc_param(0);
    gdc_param(0);
    gdc_param(0);
    gdc_cmd(0x6B);                      /* START */
    /* Default 8-colour digital palette (identity map), the
     * same values the BIOS POST loads. */
    outb(0xA8, 0x37);
    outb(0xAA, 0x15);
    outb(0xAC, 0x26);
    outb(0xAE, 0x04);
    /* The mode flip-flop set, in the genuine bring-up's
     * order (spec-itf.md section 5): attribute select on,
     * graphic off (text only), font select on -- the 8x16
     * ANK glyph bank -- 200-line graphics doubling on, and
     * the DISP master enable last.  Nothing else switches
     * scanout on. */
    outb(GDC_MODE1, 0x01);              /* ATRSEL on */
    outb(GDC_MODE1, 0x02);              /* GRAPHIC off */
    outb(GDC_MODE1, 0x07);              /* FONTSEL on: 8x16 glyphs */
    outb(GDC_MODE1, 0x09);              /* 200LINE on: gfx doubling */
    outb(GDC_MODE2, 0x41);              /* TXTSHIFT on: align text plane */
    outb(GDC_MODE1, 0x0F);              /* DISP on */
    itf_clear_screen();
}

/* ---- PIC pair ----
 * The architectural form (spec-itf.md section 3 step 2):
 * master base 08h with the slave cascaded on IR7, slave
 * base 10h, every source masked except the cascade line.
 * The main BIOS assumes the pair is already initialised. */
static void itf_pic_init(void)
{
    outb(0x00, 0x11);   /* master ICW1 */
    outb(0x02, 0x08);   /* ICW2: base 08h */
    outb(0x02, 0x80);   /* ICW3: slave on IR7 */
    outb(0x02, 0x1D);   /* ICW4: 8086, buffered master */
    outb(0x08, 0x11);   /* slave ICW1 */
    outb(0x0A, 0x10);   /* ICW2: base 10h */
    outb(0x0A, 0x07);   /* ICW3: cascade identity 7 */
    outb(0x0A, 0x09);   /* ICW4: 8086, buffered slave */
    outb(0x02, 0x7F);   /* master mask: cascade only */
    outb(0x0A, 0xFF);   /* slave mask: all */
}

/* ---- interval timer ----
 * Program the 8253 to its known power-up state -- channel
 * 0 mode 0 with a full count, channel 1 mode 3 with the
 * 1229 count, channel 2 mode 3 -- the end state the stock
 * firmware's command stream reaches (spec-itf.md section
 * 3).  Left unprogrammed the counters free-run from their
 * reset state and delay loops built on them finish at
 * unpredictable points or effectively never.  The
 * calendar clock's periodic tick is likewise restarted at
 * its 1/32 s power-up rate (port 128h), which also zeroes
 * its counter and drops any pending request, so the first
 * timed wait of the boot starts from a known phase. */
static void itf_pit_init(void)
{
    outb(0x77, 0x30);           /* ch0: lo/hi, mode 0 */
    outb(0x71, 0x00);
    outb(0x71, 0x00);           /* count 0 = 65536 */
    outb(0x77, 0x76);           /* ch1: lo/hi, mode 3 */
    outb(0x73, 0xCD);
    outb(0x73, 0x04);           /* count 1229 */
    outb(0x77, 0xB6);           /* ch2: lo/hi, mode 3 */
    outb(0x128, 0x01);          /* calendar tick: 1/32 s */
}

/* ---- keyboard polling ----
 * The boot key check reads make codes straight off the
 * 8251 (ports 41h/43h), the same device the BIOS keyboard
 * core initialises (src/bios/keyboard.c): the reset dance
 * and the asynchronous mode byte, then poll RXRDY.  No
 * interrupt handler exists at this stage. */

#define KBD_DATA 0x41
#define KBD_CMD  0x43
#define KST_RXRDY 0x02

#define MAKE_ESC  0x00
#define MAKE_1    0x01
#define MAKE_2    0x02
#define MAKE_3    0x03
#define MAKE_TAB  0x0F

static void itf_kbd_init(void)
{
    outb(KBD_CMD, 0x00);
    outb(KBD_CMD, 0x00);
    outb(KBD_CMD, 0x00);
    outb(KBD_CMD, 0x40);
    outb(KBD_CMD, 0x6E);
    outb(KBD_CMD, 0x15);
}

/* One pending make code, or -1.  Break codes are drained
 * and reported as their make code with bit 7 set in the
 * returned value's high byte lane: callers compare the low
 * byte and test bit 0x80 themselves. */
static int itf_key_poll(void)
{
    if ((inb(KBD_CMD) & KST_RXRDY) == 0)
        return -1;
    return inb(KBD_DATA);
}

/* ---- memory check ----
 * The probe machinery is the BIOS POST's (src/bios/post.c):
 * conventional memory in 16 KiB blocks below A0000h, and
 * extended memory through the unreal-mode flat segment the
 * 386 helpers in src/bios/extmem.S provide (compiled into
 * this image as well; the GDT is built in work-area slack
 * at 0600h exactly as POST builds it).  The ITF form adds
 * the two things the generation requires (spec-itf.md
 * section 4): the 15-16 MiB system-space hole is disabled
 * first (port 43Bh), and if a host gives the probe no such
 * control the window span at F00000h is counted as present
 * when the probe reaches it, so the published size is the
 * full installed RAM either way. */

extern uint16_t ext_rd16(uint32_t addr);
extern void ext_wr16(uint32_t addr, uint16_t v);
extern void extmem_enter(void);

static void itf_extmem_setup(void)
{
    uint16_t i;
    wa_wr16(0x0600, 0x0017);
    wa_wr16(0x0602, 0x0608);
    wa_wr16(0x0604, 0x0000);
    for (i = 0; i < 16; i++)
        wa_wr8((uint16_t)(0x0608 + i), 0);
    wa_wr16(0x0610, 0xFFFF);
    wa_wr8(0x0615, 0x93);
    wa_wr8(0x0616, 0xCF);
    extmem_enter();
}

/* The TAB-seen flag lives in the work area ([04D1h]), not
 * in a C static.  This image's entry leaves DS = 0, so a
 * static is addressed at segment 0 plus its link offset --
 * free RAM whose power-on contents belong to the host, not
 * to this image.  Fork-measured 2026-12-09: with an IDE
 * disk described by 9637/8/17 geometry globals the aliased
 * cell read 1E75h at itf_main entry with zero keyboard
 * bytes delivered, and the menu opened uninvited; the same
 * aliasing fired the menu in kaz's launcher session.  The
 * work-area cell goes through the explicit far-pointer
 * helpers like every other cell this phase owns, and
 * itf_main clears it before the first poll. */
static void itf_poll_tab(void)
{
    int k = itf_key_poll();
    if (k >= 0 && (k & 0x7F) == MAKE_TAB && !(k & 0x80))
        wa_wr8(ITF_WA_TABSEEN, 1);
}

/* Test one 128 KiB block at addr with two inverse pattern
 * pairs at two points 64 KiB apart (originals restored).
 * Returns 1 when the block holds both patterns. */
static int itf_block_ok(uint32_t addr)
{
    uint16_t s1 = ext_rd16(addr);
    uint16_t s2 = ext_rd16(addr + 0x10000);
    int ok;
    ext_wr16(addr, 0x55AA);
    ext_wr16(addr + 0x10000, 0xAA55);
    ok = ext_rd16(addr) == 0x55AA &&
         ext_rd16(addr + 0x10000) == 0xAA55;
    if (ok) {
        ext_wr16(addr, 0xAA55);
        ext_wr16(addr + 0x10000, 0x55AA);
        ok = ext_rd16(addr) == 0xAA55 &&
             ext_rd16(addr + 0x10000) == 0x55AA;
    }
    ext_wr16(addr, s1);
    ext_wr16(addr + 0x10000, s2);
    return ok;
}

/* Extended sizing.  Returns the total in 128 KiB units
 * above 1 MiB and stores the at-or-below-16 MiB part in
 * *below16 (the F00000h window span included).  The count
 * display on row 2 is updated as the scan proceeds. */
static uint32_t itf_probe_ext(uint16_t __far *below16)
{
    uint32_t addr;
    uint32_t total = 0;
    uint16_t below = 0;
    uint16_t save0, w;
    /* The A20 state found at entry (port F6h bit 0 set =
     * masked), restored before returning: the reference
     * ITF puts the line back the way it was found, since
     * the BIOS drives it itself later. */
    uint8_t a20_masked = (uint8_t)(inb(0xF6) & 0x01);

    outb(0xF2, 0);          /* A20 gate, PC-98 form */
    outb(0xF6, 0x02);       /* A20 gate, IA32-class form */
    itf_extmem_setup();

    /* Wrap check: with A20 still masked, the word at
     * 100000h aliases physical 0 and no extended memory
     * may be claimed. */
    save0 = wa_rd16(0x0000);
    w = ext_rd16(0x100000);
    ext_wr16(0x100000, 0xA55A);
    if (wa_rd16(0x0000) != save0) {
        wa_wr16(0x0000, save0);
        *below16 = 0;
        if (a20_masked)
            outb(0xF6, 0x03);
        return 0;
    }
    ext_wr16(0x100000, w);

    for (addr = 0x100000; ; addr += 0x20000) {
        if (!itf_block_ok(addr)) {
            if (addr == 0xF00000) {
                /* The ROM window span: with the 43Bh hole
                 * disabled this block already tested as RAM
                 * and we never get here; on a host without
                 * the control, count the span as present
                 * (the genuine check counts the full RAM)
                 * and continue above it. */
                total += 8;
                below = (uint16_t)total;
                {
                    uint16_t pos = itf_putdec(415, total * 128u);
                    itf_puts_cs(pos, "KB OK");
                }
                addr = 0x1000000 - 0x20000;
                continue;
            }
            break;
        }
        total++;
        if (addr < 0x1000000)
            below = (uint16_t)total;
        {
            uint16_t pos = itf_putdec(415, total * 128u);
            itf_puts_cs(pos, "KB OK");
        }
        itf_poll_tab();
        if (total >= 2040)
            break;
    }
    *below16 = below;
    if (a20_masked)
        outb(0xF6, 0x03);   /* restore the entry A20 state */
    return total;
}

/* The memory check proper: conventional count-up on row 1,
 * extended count-up on row 2, then publication. */
static void itf_memory_check(void)
{
    uint16_t seg;
    uint16_t blocks = 0;
    uint16_t below16 = 0;
    uint32_t total_units;
    uint32_t ext_kb;

    itf_puts_cs(160, "CPU MODE  High");
    itf_puts_cs(240, "DISPLAY: TEXT GDC 80X25, PRAM LOADED, FONTSEL ON, DISP ON");
    itf_puts_cs(320, "MEMORY ");

    for (seg = 0x1000; seg < 0xA000; seg += 0x0400) {
        volatile uint16_t __far *p =
            (volatile uint16_t __far *)((uint32_t)seg << 16);
        uint16_t save = *p;
        *p = 0x55AA;
        if (*p != 0x55AA) {
            *p = save;
            break;
        }
        *p = 0xAA55;
        if (*p != 0xAA55) {
            *p = save;
            break;
        }
        *p = save;
        blocks++;
        if ((blocks & 3) == 0) {
            uint16_t pos = itf_putdec(327, (uint32_t)(blocks + 4u) * 16u);
            itf_puts_cs(pos, "KB");
        }
        itf_poll_tab();
    }
    {
        uint16_t pos = itf_putdec(327, (uint32_t)(blocks + 4u) * 16u);
        itf_puts_cs(pos, "KB OK");
    }

    /* Disable the 15-16 MiB system-space hole before the
     * extended scan (spec-itf.md section 3 step 3). */
    outb(0x43B, 0x04);

    itf_puts_cs(400 + 13, "+ ");
    total_units = itf_probe_ext(&below16);
    ext_kb = total_units * 128u;
    if (!total_units)
        itf_puts_cs(400 + 13, "+ 0KB OK");

    /* Publication (spec-itf.md section 4). */
    wa_wr8(ITF_WA_EXPMMSZ, (uint8_t)(below16 > 0xFF ? 0xFF : below16));
    {
        uint16_t mib = (uint16_t)(ext_kb / 1024u);
        wa_wr16(ITF_WA_EXTMEM_HI,
                (uint16_t)(mib >= 15 ? mib - 15 : 0));
    }
    {
        uint16_t units = (uint16_t)((blocks + 4u) / 8u);
        uint8_t n = units ? (uint8_t)((units - 1u) & 0x07u) : 0;
        wa_wr8(ITF_WA_CLOCK, (uint8_t)(0x20u | n));
    }
    wa_wr8(ITF_WA_KEYBOARD, (uint8_t)(wa_rd8(ITF_WA_KEYBOARD) | 0x40));
    wa_wr8(ITF_WA_PRINTER, (uint8_t)(wa_rd8(ITF_WA_PRINTER) & ~0x06));
    wa_wr8(ITF_WA_EXPANSION, (uint8_t)(wa_rd8(ITF_WA_EXPANSION) & ~0xE0));
    wa_wr8(ITF_WA_CRT_BIOS, 0x84);

    /* The verbose results line (spec-itf.md section 5):
     * what was published, in decimal. */
    {
        uint16_t pos = itf_puts_cs(480, "PUBLISH: EXPMMSZ ");
        pos = itf_putdec(pos, below16);
        pos = itf_puts_cs(pos, "  EXT-HI ");
        itf_putdec(pos, (uint32_t)wa_rd16(ITF_WA_EXTMEM_HI));
    }
}

/* ---- IDE candidate publication and the probe latch ----
 * The division of labour the reference firmwares use
 * (spec-itf.md section 6): the ITF publishes its candidate
 * mask -- [05BAh] and the provisional [055Dh] both carry
 * the drive-0 candidate bit, the genuine seed values --
 * and writes the same candidate into the F8E90h latch; the
 * chipset narrows the latch to the populated slots, and
 * the real IDENTIFY probing is the disk stage's (this
 * project's POST probes for itself).  An ITF-side IDENTIFY
 * here would also disturb the simple device models the
 * test harness uses, for no contract gain. */

extern uint32_t pci_cfg_read32(uint8_t off);
extern void pci_cfg_write32(uint8_t off, uint32_t v);

/* The F8E90h probe latch (spec-itf.md section 6): open the
 * host-bridge gate (config byte 69h bit 4), write the
 * candidate mask, close the gate.  Skipped when no PCI
 * host bridge answers. */
static int itf_probe_latch(uint8_t candidate)
{
    uint32_t saved;
    if (pci_cfg_read32(0x00) == 0xFFFFFFFFu)
        return 0;
    saved = pci_cfg_read32(0x68);
    pci_cfg_write32(0x68, saved | 0x1000u);
    *((volatile uint8_t __far *)0xF800E90UL) = candidate;
    pci_cfg_write32(0x68, saved);
    return 1;
}

static void itf_drive_probe(void)
{
    int latched;
    wa_wr8(ITF_WA_IDE_PROBE,
           (uint8_t)((wa_rd8(ITF_WA_IDE_PROBE) & 0xF0) | 0x01));
    wa_wr8(ITF_WA_DISK_MASK,
           (uint8_t)((wa_rd8(ITF_WA_DISK_MASK) & 0xF0) | 0x01));
    latched = itf_probe_latch(0x01);
    itf_puts_cs(560, latched
                     ? "IDE: CANDIDATE MASK 01h, PROBE LATCH SET AT F8E90h"
                     : "IDE: CANDIDATE MASK 01h (NO PCI HOST BRIDGE)");
}

/* ---- boot menu (spec-itf.md section 8) ---- */

static void itf_boot_menu(void)
{
    itf_clear_screen();
    itf_puts_cs(0, "BOOT MENU");
    itf_puts_cs(160, "1  AUTO BOOT");
    itf_puts_cs(240, "2  FLOPPY BOOT ONLY");
    itf_puts_cs(320, "3  IDE BOOT ONLY");
    itf_puts_cs(480, "SELECT (1-3):");
    for (;;) {
        int k = itf_key_poll();
        uint8_t make;
        if (k < 0)
            continue;
        if (k & 0x80)
            continue;               /* break code */
        make = (uint8_t)k;
        if (make == MAKE_1 || make == MAKE_ESC) {
            wa_wr8(ITF_WA_BOOTREQ, 0);
            return;
        }
        if (make == MAKE_2) {
            wa_wr8(ITF_WA_BOOTREQ, 1);
            return;
        }
        if (make == MAKE_3) {
            wa_wr8(ITF_WA_BOOTREQ, 2);
            return;
        }
    }
}

/* ---- hand-over ----
 * Plant the bank-flip trampoline at 0000:04F8 (the stub
 * other ROMs jump to with AL = the 43Dh value and DX =
 * 043Dh; spec-itf.md section 2) and take it ourselves:
 * AL = 12h pages the top BIOS bank in, and the stub's far
 * jump enters this project's BIOS at F800:0000.  The flip
 * cannot run from this bank, which is why the stub lives in
 * low RAM. */
#ifndef __WATCOMC__
__asm__(
    ".text\n"
    ".globl itf_handover\n"
    "itf_handover:\n"
    "  mov $0x04F8, %di\n"
    "  xor %ax, %ax\n"
    "  mov %ax, %es\n"
    "  movb $0xEE, %es:(%di)\n"        /* out dx, al */
    "  movb $0xEA, %es:1(%di)\n"       /* ljmp ... */
    "  movw $0x0000, %es:2(%di)\n"
    "  movw $0xF800, %es:4(%di)\n"
    "  mov $0x12, %al\n"
    "  mov $0x043D, %dx\n"
    "  ljmp $0x0000, $0x04F8\n"
    ".previous\n"
);
#endif

extern void itf_handover(void);

/* ---- the phase ---- */

void itf_main(uint16_t seg)
{
    int i;

    itf_pic_init();
    itf_pit_init();
    itf_kbd_init();

    /* The menu trigger starts clear: [04D1h] is ordinary
     * RAM and its power-on contents are not ours to trust. */
    wa_wr8(ITF_WA_TABSEEN, 0);

    /* An opening key poll before anything is on screen:
     * TAB held from power-on is caught here or during the
     * memory check below. */
    for (i = 0; i < 64; i++)
        itf_poll_tab();

    itf_text_init(seg);
    /* The verbose screen (kaz's direction, 2026-12-09;
     * spec-itf.md section 5): one line per item as the
     * phase proceeds. */
    itf_puts_cs(0, "PC-98 Clean-Room ITF  Ver 0.1.20");
    itf_puts_cs(80, "Copyright (C) 2026 @saitamanistan");
    itf_memory_check();

    itf_drive_probe();

    if (wa_rd8(ITF_WA_TABSEEN))
        itf_boot_menu();

    itf_puts_cs(640, "HANDOFF: -> BIOS POST (BANK 7)");
    itf_handover();
    for (;;)
        ;
}
