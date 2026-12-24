/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * post_verbose.c -- the POST screen printers and the
 * verbose POST detail lines.
 *
 * Bank 7 layout (src/pack.py, bios/bios.ld): the BIOS main
 * image owns F800:0000..3FFF, the BASIC cold path owns
 * F800:4000..79FF, and this file's code and strings live in
 * the tail section at F800:7A00..7FEF, ahead of the reset
 * vector.  The split exists because the main image is
 * nearly full: the verbose screen (kaz's direction
 * 2026-12-09 - as much true state on screen as fits, for
 * looks and for debugging) did not fit below 4000h.
 *
 * The printers write the text plane directly (char plane
 * A000h, attribute plane A200h, attribute E1h), the same
 * planes POST's banner uses.
 */

#include <stdint.h>
#include "bios.h"

#ifdef __WATCOMC__
void tvram_put(uint16_t pos, uint16_t ch);
#endif

uint16_t post_puts_cs(uint16_t pos, const char *s)
{
#ifndef __WATCOMC__
    volatile uint16_t __far *tvram = (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attr  = (volatile uint16_t __far *)0xA2000000UL;
#endif
    for (;;) {
        uint8_t c;
#ifdef __WATCOMC__
        c = cs_rd8(s);
#else
        __asm__ volatile ("movb %%cs:(%%bx), %0" : "=q"(c) : "b"(s));
#endif
        if (!c)
            break;
#ifdef __WATCOMC__
        tvram_put(pos, c);
#else
        tvram[pos] = c;
        attr[pos] = 0xE1;
#endif
        pos++;
        s++;
    }
    return pos;
}

uint16_t post_puthex(uint16_t pos, uint16_t val, uint8_t digits)
{
#ifndef __WATCOMC__
    volatile uint16_t __far *tvram = (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attr  = (volatile uint16_t __far *)0xA2000000UL;
#endif
    while (digits--) {
        uint8_t n = (uint8_t)((val >> (digits * 4)) & 0xF);
        uint8_t ch = (uint8_t)(n < 10 ? ('0' + n) : ('A' + n - 10));
#ifdef __WATCOMC__
        tvram_put(pos, ch);
#else
        tvram[pos] = ch;
        attr[pos] = 0xE1;
#endif
        pos++;
    }
    return pos;
}

uint16_t post_putdec(uint16_t pos, uint32_t val)
{
#ifndef __WATCOMC__
    volatile uint16_t __far *tvram = (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attr  = (volatile uint16_t __far *)0xA2000000UL;
#endif
    char digits[6];
    int n = 0;
    /* Least-significant digit first, using division only:
     * the BIOS links __udivsi3 but no 32-bit modulo helper
     * (div32.c), so the remainder comes from a shift/add
     * multiply-by-10. */
    if (!val)
        digits[n++] = '0';
    while (val) {
        uint32_t q = val / 10;
        uint32_t r = val - ((q << 3) + (q << 1));
        digits[n++] = (char)('0' + (uint8_t)r);
        val = q;
    }
    while (n) {
        n--;
#ifdef __WATCOMC__
        tvram_put(pos, (uint8_t)digits[n]);
#else
        tvram[pos] = (uint8_t)digits[n];
        attr[pos] = 0xE1;
#endif
        pos++;
    }
    return pos;
}

static void post_blank_row(uint16_t row)
{
#ifndef __WATCOMC__
    volatile uint16_t __far *tvram = (volatile uint16_t __far *)0xA0000000UL;
    volatile uint16_t __far *attr  = (volatile uint16_t __far *)0xA2000000UL;
#endif
    uint16_t base = (uint16_t)(row * 80);
    uint16_t i;
    for (i = 0; i < 80; i++) {
#ifdef __WATCOMC__
        tvram_put((uint16_t)(base + i), 0x20);
#else
        tvram[base + i] = 0x20;
        attr[base + i] = 0xE1;
#endif
    }
}

/* Rows 5 and 6 of the POST screen.
 * Row 5 (memory detail): the conventional-memory total
 * (the probe counts 16 KiB blocks from 64 KiB upward, so
 * four blocks are implicit), the published EXPMMSZ byte
 * [0594h] word read back from the work area, and the
 * memory-switch bytes POST captured at entry (packed two
 * to a word, lowest byte first).
 * Row 6 (devices and switches): the per-unit FD attachment
 * map behind DISK_EQUIP, and the DIP switches as read
 * from ports 841Eh/851Eh/861Eh.  (The IDE geometry that
 * used to share this row moved out with the IDE service:
 * spec/option-rom/spec-ide-rom.md -- POST prints no IDE
 * line; the ROM publishes the geometry to the work-area
 * cache instead.) */
void post_verbose_lines(uint16_t conv_blocks, uint16_t equip,
                        uint16_t memsw01, uint16_t memsw23,
                        uint16_t memsw45, uint16_t memsw67)
{
    uint16_t memsw_p[4];
    uint16_t pos;
    uint16_t i;
    memsw_p[0] = memsw01;
    memsw_p[1] = memsw23;
    memsw_p[2] = memsw45;
    memsw_p[3] = memsw67;

    /* size_memory() probes from segment 1000h (64 KiB)
     * upward, so its block count omits the first four
     * 16 KiB blocks; the line shows the conventional
     * total. */
    pos = post_puts_cs(1120, "MEM: ");
    pos = post_putdec(pos, (uint32_t)(conv_blocks + 4) * 16u);
    pos = post_puts_cs(pos, "KB (");
    pos = post_putdec(pos, conv_blocks + 4);
    pos = post_puts_cs(pos, "x16K)  EXPMMSZ: ");
    pos = post_puthex(pos, wa_rd8(WA_EXPMMSZ), 2);
    pos = post_puts_cs(pos, "h  EXT-HI: ");
    pos = post_puthex(pos, wa_rd16(WA_EXTMEM_HI), 4);
    pos = post_puts_cs(pos, "h  MEMSW: ");
    for (i = 0; i < 8; i++) {
        pos = post_puthex(pos,
                          (uint16_t)(memsw_p[i >> 1] >> ((i & 1) * 8)), 2);
        if (i != 7)
            pos = post_puts_cs(pos, " ");
    }

    pos = post_puts_cs(1200, "FD: ");
    for (i = 0; i < 4; i++) {
        pos = post_putdec(pos, i);
        pos = post_puts_cs(pos, (equip & (1u << i)) ? ":ATT " : ":--- ");
    }
    pos = post_puts_cs(pos, "  DIPSW: ");
    pos = post_puthex(pos, inb(0x841E), 2);
    pos = post_puts_cs(pos, " ");
    pos = post_puthex(pos, inb(0x851E), 2);
    pos = post_puts_cs(pos, " ");
    post_puthex(pos, inb(0x861E), 2);
}

/* fd_try_ipl() failure codes (fd.c) as screen text.
 * Written as comparisons, not a switch: a switch over
 * string results makes the compiler build a table of
 * pointers in .rodata, and compiled code reads such a
 * table through DS - but POST runs with DS = 0 and this
 * file's data lives in ROM under CS, so the table reads
 * would land in low RAM.  (The literals themselves are
 * safe: post_puts_cs reads them through CS.) */
#ifdef __WATCOMC__
extern const char s_nr[];
extern const char s_sp[];
extern const char s_rc[];
extern const char s_ri[];
#endif

static const char *fd_rc_text(int rc)
{
#ifdef __WATCOMC__
    if (rc == -1)
        return s_nr;
    if (rc == -2)
        return s_sp;
    if (rc == -3)
        return s_rc;
    if (rc == -4)
        return s_ri;
#else
    if (rc == -1)
        return "NOT READY";
    if (rc == -2)
        return "SPECIFY ERR";
    if (rc == -3)
        return "RECAL ERR";
    if (rc == -4)
        return "READ ID ERR";
#endif
    if (rc == -5)
        return "BAD SEC SIZE";
    if (rc == -6)
        return "XFER ERR";
    return "ERR";
}

/* Rewrite the BOOT row (row 4) after the IPL attempts
 * fell through: the FD outcome and its reason, ahead of
 * the BASIC fallback.  The IDE ROM's boot entry reports
 * no result code (the disk-ROM ABI has none), so the row
 * carries no IDE segment -- a disk's own boot detail is
 * its ROM's business, not POST's display's. */
void post_boot_outcome(int fd_rc)
{
    uint16_t pos;

    post_blank_row(13);
    pos = post_puts_cs(1040, "BOOT: FD ");
    if (fd_rc < 0) {
        pos = post_puts_cs(pos, "-");
        pos = post_puthex(pos, (uint16_t)(-fd_rc), 2);
        pos = post_puts_cs(pos, " ");
        pos = post_puts_cs(pos, fd_rc_text(fd_rc));
    } else {
        pos = post_puts_cs(pos, "OK");
    }
    post_puts_cs(pos, "  => BASIC");
}
