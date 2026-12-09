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

uint16_t post_puts_cs(uint16_t pos, const char *s)
{
    uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
    uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
    for (;;) {
        uint8_t c;
        __asm__ volatile ("movb %%cs:(%%bx), %0" : "=q"(c) : "b"(s));
        if (!c)
            break;
        tvram[pos] = c;
        attr[pos] = 0xE1;
        pos++;
        s++;
    }
    return pos;
}

uint16_t post_puthex(uint16_t pos, uint16_t val, uint8_t digits)
{
    uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
    uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
    while (digits--) {
        uint8_t n = (uint8_t)((val >> (digits * 4)) & 0xF);
        tvram[pos] = (uint8_t)(n < 10 ? ('0' + n) : ('A' + n - 10));
        attr[pos] = 0xE1;
        pos++;
    }
    return pos;
}

uint16_t post_putdec(uint16_t pos, uint32_t val)
{
    uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
    uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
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
        tvram[pos] = (uint8_t)digits[n];
        attr[pos] = 0xE1;
        pos++;
    }
    return pos;
}

static void post_blank_row(uint16_t row)
{
    uint16_t __far *tvram = (uint16_t __far *)((uint32_t)0xA000 << 16);
    uint16_t __far *attr  = (uint16_t __far *)((uint32_t)0xA200 << 16);
    uint16_t base = (uint16_t)(row * 80);
    uint16_t i;
    for (i = 0; i < 80; i++) {
        tvram[base + i] = 0x20;
        attr[base + i] = 0xE1;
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
 * map behind DISK_EQUIP, the IDE IDENTIFY geometry and
 * size in MiB when a disk answered, and the DIP switches
 * as read from ports 841Eh/851Eh/861Eh. */
void post_verbose_lines(uint16_t conv_blocks, uint16_t equip,
                        uint16_t ide_c, uint16_t ide_h, uint16_t ide_s,
                        uint16_t memsw01, uint16_t memsw23,
                        uint16_t memsw45, uint16_t memsw67)
{
    const uint16_t memsw_p[4] =
        { memsw01, memsw23, memsw45, memsw67 };
    uint16_t pos;
    uint16_t i;

    /* size_memory() probes from segment 1000h (64 KiB)
     * upward, so its block count omits the first four
     * 16 KiB blocks; the line shows the conventional
     * total. */
    pos = post_puts_cs(400, "MEM: ");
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

    pos = post_puts_cs(480, "FD: ");
    for (i = 0; i < 4; i++) {
        pos = post_putdec(pos, i);
        pos = post_puts_cs(pos, (equip & (1u << i)) ? ":ATT " : ":--- ");
    }
    pos = post_puts_cs(pos, " IDE: ");
    if (equip & 0x0100) {
        pos = post_putdec(pos, ide_c);
        pos = post_puts_cs(pos, "C/");
        pos = post_putdec(pos, ide_h);
        pos = post_puts_cs(pos, "H/");
        pos = post_putdec(pos, ide_s);
        pos = post_puts_cs(pos, "S ");
        pos = post_putdec(pos,
            ((uint32_t)ide_c * ide_h * ide_s) / 2048u);
        pos = post_puts_cs(pos, "MB");
    } else {
        pos = post_puts_cs(pos, "NONE");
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
static const char *fd_rc_text(int rc)
{
    if (rc == -1)
        return "NOT READY";
    if (rc == -2)
        return "SPECIFY ERR";
    if (rc == -3)
        return "RECAL ERR";
    if (rc == -4)
        return "READ ID ERR";
    if (rc == -5)
        return "BAD SEC SIZE";
    if (rc == -6)
        return "XFER ERR";
    return "ERR";
}

/* Rewrite the BOOT row (row 4) after both IPL attempts
 * fell through: the outcome and the reasons, ahead of the
 * BASIC fallback.  ide_try_ipl() reports every failure as
 * -1; with no IDE device published in DISK_EQUIP it never
 * ran at all, which the text keeps distinct. */
void post_boot_outcome(int fd_rc, int ide_rc, uint16_t equip)
{
    uint16_t pos;

    post_blank_row(4);
    pos = post_puts_cs(320, "BOOT: FD ");
    if (fd_rc < 0) {
        pos = post_puts_cs(pos, "-");
        pos = post_puthex(pos, (uint16_t)(-fd_rc), 2);
        pos = post_puts_cs(pos, " ");
        pos = post_puts_cs(pos, fd_rc_text(fd_rc));
    } else {
        pos = post_puts_cs(pos, "OK");
    }
    pos = post_puts_cs(pos, "  IDE ");
    if (!(equip & 0x0100)) {
        pos = post_puts_cs(pos, "NONE (NO DEVICE)");
    } else if (ide_rc < 0) {
        pos = post_puts_cs(pos, "-");
        pos = post_puthex(pos, (uint16_t)(-ide_rc), 2);
        pos = post_puts_cs(pos, " READ/SIG ERR");
    } else {
        pos = post_puts_cs(pos, "OK");
    }
    post_puts_cs(pos, "  => BASIC");
}
