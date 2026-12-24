/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Extended FILES formatter for Clean-Room DISK-BASIC.
 * Linked into FEPBLK.BIN (floppy side; zero ROM bytes used).
 *
 * Reads directory sectors R=1..2 and FAT sector R=3 on cylinder 35
 * via INT 1Bh, formats matching entries with their KB size
 * (1 sector = 1 KiB; M26FEP.DIC uses its header file_size), and
 * appends a free-slots/KB summary to 0060:3D00h.
 */
#include <stdint.h>

#define OUT_BUF     0x00603D00UL
#define SCRATCH     0x00602400UL
#define PAT_ADDR    0x0060152CUL
#define DRV_CELL    0x0060152BUL
#define OUT_MAX     1000

static int bios_read_sec(uint8_t dev, uint8_t cyl, uint8_t sec)
{
    uint16_t err = 0;
    __asm {
        push bx
        push cx
        push dx
        push si
        push di
        push bp
        push es
        mov al, dev
        mov cl, cyl
        mov ch, 03h
        mov dh, 0
        mov dl, sec
        mov bx, 1024
        mov si, 0060h
        mov es, si
        mov bp, 2400h
        mov ah, 56h
        int 1Bh
        sbb ax, ax
        mov err, ax
        pop es
        pop bp
        pop di
        pop si
        pop dx
        pop cx
        pop bx
    }
    return (int)err;
}

static uint16_t out_ch(uint16_t p, char c)
{
    if (p < OUT_MAX)
        *(volatile uint8_t __far *)(OUT_BUF + p) = (uint8_t)c;
    return (uint16_t)(p + 1);
}

static uint16_t out_rep(uint16_t p, char c, uint16_t n)
{
    while (n--)
        p = out_ch(p, c);
    return p;
}

static uint16_t out_sep(uint16_t p)
{
    p = out_rep(p, '-', 16);
    p = out_rep(p, ' ', 3);
    p = out_rep(p, '-', 16);
    return out_ch(p, 0x0A);
}

static uint16_t out_col_hdr(uint16_t p)
{
    p = out_ch(p, 'N'); p = out_ch(p, 'A'); p = out_ch(p, 'M'); p = out_ch(p, 'E');
    p = out_rep(p, ' ', 8);
    p = out_ch(p, 'S'); p = out_ch(p, 'I'); p = out_ch(p, 'Z'); p = out_ch(p, 'E');
    return p;
}

static uint16_t out_u16_pad(uint16_t p, uint16_t v, uint16_t width)
{
    char tmp[6];
    uint16_t n = 0;
    if (v == 0) {
        tmp[n++] = '0';
    } else {
        while (v > 0 && n < 5) {
            tmp[n++] = (char)('0' + (v % 10));
            v /= 10;
        }
    }
    while (n < width) {
        p = out_ch(p, ' ');
        width--;
    }
    while (n > 0)
        p = out_ch(p, tmp[--n]);
    return p;
}

int __far fep_files_fmt(void)
{
    uint8_t dir[512];
    uint8_t fat[256];
    uint8_t dev = (uint8_t)(*(volatile uint8_t __far *)DRV_CELL + 0x8Fu);
    uint16_t p = 0, used = 0, shown = 0;
    uint16_t r, e, i;

    /* Read directory sectors R=1..2 (first 256 bytes of each = 16 entries). */
    for (r = 0; r < 2; r++) {
        if (bios_read_sec(dev, 35, (uint8_t)(r + 1)) != 0)
            return -1;
        for (i = 0; i < 256; i++)
            dir[r * 256 + i] = *(volatile uint8_t __far *)(SCRATCH + i);
    }
    /* Read FAT sector R=3. */
    if (bios_read_sec(dev, 35, 3) != 0)
        return -1;
    for (i = 0; i < 256; i++)
        fat[i] = *(volatile uint8_t __far *)(SCRATCH + i);

    /* Two-column header (DS = 0060h on entry, so avoid CONST2 literals). */
    p = out_col_hdr(p);
    p = out_rep(p, ' ', 3);
    p = out_col_hdr(p);
    p = out_ch(p, 0x0A);
    p = out_sep(p);

    for (e = 0; e < 32; e++) {
        const uint8_t *ent = dir + e * 16;
        uint8_t b0 = ent[0];
        uint16_t match = 1;
        uint16_t kb = 0;
        uint8_t cl;

        if (b0 == 0xFF)
            break;
        if (b0 == 0x00)
            continue;
        used++;

        for (i = 0; i < 9; i++) {
            uint8_t pat = *(volatile uint8_t __far *)(PAT_ADDR + i);
            if (pat != '?' && pat != ent[i]) {
                match = 0;
                break;
            }
        }
        if (!match)
            continue;

        cl = ent[10];
        /* M26FEP.DIC uses reserved chained slots; read real file_size from header. */
        if (ent[0] == 'M' && ent[1] == '2' && ent[2] == '6' &&
            ent[3] == 'F' && ent[4] == 'E' && ent[5] == 'P' &&
            ent[6] == 'D' && ent[7] == 'I' && ent[8] == 'C') {
            if (bios_read_sec(dev, cl, 1) == 0) {
                uint32_t sz = (uint32_t)*(volatile uint8_t __far *)(SCRATCH + 24)
                    | ((uint32_t)*(volatile uint8_t __far *)(SCRATCH + 25) << 8)
                    | ((uint32_t)*(volatile uint8_t __far *)(SCRATCH + 26) << 16)
                    | ((uint32_t)*(volatile uint8_t __far *)(SCRATCH + 27) << 24);
                kb = (uint16_t)((sz + 1023UL) >> 10);
            }
        } else {
            uint16_t guard;
            for (guard = 0; guard < 32 && cl != 0; guard++) {
                uint8_t f = fat[cl];
                if (f >= 0xC1 && f <= 0xCF) {
                    kb = (uint16_t)(kb + (f & 0x0Fu));
                    break;
                }
                if (f == 0xFF || f == 0xFE) {
                    kb = (uint16_t)(kb + 4);
                    break;
                }
                kb = (uint16_t)(kb + 4);
                cl = f;
            }
        }

        for (i = 0; i < 6; i++)
            p = out_ch(p, (char)ent[i]);
        p = out_ch(p, '.');
        for (i = 6; i < 9; i++)
            p = out_ch(p, (char)ent[i]);
        p = out_u16_pad(p, kb, 4);
        p = out_ch(p, 'K');
        p = out_ch(p, 'B');
        shown++;
        if ((shown & 1u) == 0)
            p = out_ch(p, 0x0A);
        else
            p = out_rep(p, ' ', 3);
    }

    if (shown & 1u)
        p = out_ch(p, 0x0A);

    p = out_sep(p);
    {
        uint16_t free_slots = (used < 32) ? (uint16_t)(32 - used) : 0;
        p = out_u16_pad(p, used, 0);
        p = out_ch(p, ' '); p = out_ch(p, 'f'); p = out_ch(p, 'i');
        p = out_ch(p, 'l'); p = out_ch(p, 'e'); p = out_ch(p, 's');
        p = out_ch(p, ','); p = out_ch(p, ' ');
        p = out_u16_pad(p, free_slots, 0);
        p = out_ch(p, ' '); p = out_ch(p, 'f'); p = out_ch(p, 'r');
        p = out_ch(p, 'e'); p = out_ch(p, 'e'); p = out_ch(p, ' ');
        p = out_ch(p, '(');
        p = out_u16_pad(p, (uint16_t)(free_slots * 4), 0);
        p = out_ch(p, 'K'); p = out_ch(p, 'B'); p = out_ch(p, ')');
        p = out_ch(p, 0x0A);
    }
    if (p >= OUT_MAX)
        p = OUT_MAX - 1;
    *(volatile uint8_t __far *)(OUT_BUF + p) = 0;
    return 0;
}
