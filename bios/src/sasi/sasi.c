/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * sasi.c -- C-Bus SASI fixed-disk option ROM (D000:0000).
 * Services INT 1Bh classes 0 (LBA) and 8 (CHS) for SASI unit 0
 * via ports 0080h (data) and 0082h (control/status).
 */

#include <stdint.h>
#include "bios.h"

#define WA_SASI_GEOM_C  0x05F0
#define WA_SASI_GEOM_H  0x05F2
#define WA_SASI_GEOM_S  0x05F4
#define WA_SASI_BPS     0x05F6
#define WA_CLASS0_SEG   0x04B0
#define SASI_ROM_SEG    0xD000

#define SASI_DATA       0x0080
#define SASI_CTRL       0x0082
#define SASI_STAT       0x0082

#define SASI_SPIN       0xFFFFu

static int sasi_wait_req(uint8_t __far *out_st)
{
    uint16_t i;
    for (i = 0; i < SASI_SPIN; i++) {
        uint8_t st = inb(SASI_STAT);
        if (!(st & 0x04u))
            return 0;
        if (st & 0x80u) {
            *out_st = st;
            return 1;
        }
    }
    return 0;
}

#ifdef __WATCOMC__
static void sasi_rep_insb(uint16_t port, uint16_t seg, uint16_t off, uint16_t count);
#pragma aux sasi_rep_insb = \
    "push es" \
    "mov es, bx" \
    "cld" \
    "db 0F3h, 06Ch" \
    "pop es" \
    parm [dx] [bx] [di] [cx] \
    modify [di cx];

static void sasi_rep_outsb(uint16_t port, uint16_t seg, uint16_t off, uint16_t count);
#pragma aux sasi_rep_outsb = \
    "push ds" \
    "mov ds, bx" \
    "cld" \
    "db 0F3h, 06Eh" \
    "pop ds" \
    parm [dx] [bx] [si] [cx] \
    modify [si cx];
#endif

static int sasi_exec(const uint8_t __far *cdb, uint8_t cdb_len,
                     uint8_t __far *buf, uint32_t buf_len, int is_write)
{
    uint8_t st = 0;
    uint8_t i;
    uint32_t pos = 0;

    outb(SASI_DATA, 0x01); /* target 0 */
    outb(SASI_CTRL, 0x20); /* SEL */
    if (!sasi_wait_req(&st) || (st & 0x38u) != 0x10u)
        return -1;

    for (i = 0; i < cdb_len; i++) {
        if (!sasi_wait_req(&st) || (st & 0x38u) != 0x10u)
            return -1;
        outb(SASI_DATA, cdb[i]);
    }

    if (!sasi_wait_req(&st))
        return -1;

    if ((st & 0x38u) == 0x20u && !is_write) {
#ifdef __WATCOMC__
        uint32_t base = ((uint32_t)((uint16_t)((uint32_t)buf >> 16)) << 4) +
                        (uint16_t)(uint32_t)buf;
        while (pos < buf_len) {
            uint32_t lin = base + pos;
            uint16_t chunk = (uint16_t)((buf_len - pos) > 32768u ? 32768u : (buf_len - pos));
            sasi_rep_insb(SASI_DATA, (uint16_t)(lin >> 4), (uint16_t)(lin & 0x0Fu), chunk);
            pos += chunk;
        }
#else
        while (pos < buf_len) {
            if (!sasi_wait_req(&st) || (st & 0x38u) != 0x20u)
                break;
            buf[pos++] = inb(SASI_DATA);
        }
#endif
        if (!sasi_wait_req(&st))
            return -1;
    } else if ((st & 0x38u) == 0x00u && is_write) {
#ifdef __WATCOMC__
        uint32_t base = ((uint32_t)((uint16_t)((uint32_t)buf >> 16)) << 4) +
                        (uint16_t)(uint32_t)buf;
        while (pos < buf_len) {
            uint32_t lin = base + pos;
            uint16_t chunk = (uint16_t)((buf_len - pos) > 32768u ? 32768u : (buf_len - pos));
            sasi_rep_outsb(SASI_DATA, (uint16_t)(lin >> 4), (uint16_t)(lin & 0x0Fu), chunk);
            pos += chunk;
        }
#else
        while (pos < buf_len) {
            if (!sasi_wait_req(&st) || (st & 0x38u) != 0x00u)
                break;
            outb(SASI_DATA, buf[pos++]);
        }
#endif
        if (!sasi_wait_req(&st))
            return -1;
    }

    if ((st & 0x38u) != 0x30u)
        return -1;
    st = inb(SASI_DATA); /* status byte */
    {
        uint8_t msg_st = 0;
        if (sasi_wait_req(&msg_st) && (msg_st & 0x38u) == 0x38u)
            (void)inb(SASI_DATA); /* message byte */
    }
    return (st == 0x00) ? 0 : -1;
}

int sasi_probe_ready(void)
{
    uint8_t cdb[6];
    cdb[0] = 0x00; cdb[1] = 0; cdb[2] = 0;
    cdb[3] = 0; cdb[4] = 0; cdb[5] = 0;
    return sasi_exec(cdb, 6, (uint8_t __far *)0, 0, 0) == 0 ? 1 : 0;
}

static int sasi_query_geom(uint16_t __far *cyls, uint16_t __far *heads,
                           uint16_t __far *sectors, uint16_t __far *bps)
{
    uint8_t cdb[6];
    uint8_t buf[8];
    uint8_t __far *fp = (uint8_t __far *)buf;
    cdb[0] = 0xC2; cdb[1] = 0; cdb[2] = 0;
    cdb[3] = 0; cdb[4] = 0; cdb[5] = 0;
    if (sasi_exec(cdb, 6, fp, 8, 0) != 0)
        return 0;
    *cyls = (uint16_t)(buf[0] | ((uint16_t)buf[1] << 8));
    *heads = buf[2];
    *sectors = buf[3];
    *bps = (uint16_t)(buf[4] | ((uint16_t)buf[5] << 8));
    if (*bps != 256 && *bps != 512)
        *bps = 256;
    return (*cyls && *heads && *sectors) ? 1 : 0;
}

static void sasi_publish(int found, uint16_t cyls, uint16_t heads,
                         uint16_t sectors, uint16_t bps)
{
    if (wa_rd16(WA_CLASS0_SEG) != SASI_ROM_SEG)
        return;
    {
        uint16_t equip = wa_rd16(WA_DISK_EQUIP);
        if (found)
            equip |= 0x0100u;
        else
            equip &= (uint16_t)~0x0100u;
        wa_wr16(WA_DISK_EQUIP, equip);
    }
    wa_wr16(WA_SASI_GEOM_C, found ? cyls : 0u);
    wa_wr16(WA_SASI_GEOM_H, found ? heads : 0u);
    wa_wr16(WA_SASI_GEOM_S, found ? sectors : 0u);
    wa_wr16(WA_SASI_BPS, found ? bps : 0u);
}

void sasi_initialise_body(void)
{
    uint16_t cyls = 0, heads = 0, sectors = 0, bps = 0;
    int found = sasi_query_geom(&cyls, &heads, &sectors, &bps);
    sasi_publish(found, cyls, heads, sectors, bps);
}

static void sasi_result(struct saved_regs __far *r, uint8_t ah)
{
    r->ax = (uint16_t)((r->ax & 0x00FFu) | ((uint16_t)ah << 8));
    if (ah >= 0x20u)
        ((uint16_t __far *)r)[11] |= 0x0001u;
    else
        ((uint16_t __far *)r)[11] &= 0xFFFEu;
}

static uint8_t sasi_transfer(struct saved_regs __far *r, uint8_t al, int is_write)
{
    uint16_t cyls = 0, heads = 0, sectors = 0, bps = 256;
    uint32_t capacity, first, count, done = 0;
    uint8_t __far *buffer;

    if (!sasi_query_geom(&cyls, &heads, &sectors, &bps))
        return 0x60;
    if (!r->bx || (r->bx & (bps - 1u)))
        return 0x20;

    capacity = (uint32_t)cyls * heads * sectors;
    count = (uint32_t)(r->bx / bps);
    if (al & 0x80u) {
        uint16_t cyl = r->cx;
        uint8_t head = (uint8_t)(r->dx >> 8);
        uint8_t sec = (uint8_t)r->dx;
        if (cyl >= cyls || head >= heads || sec >= sectors)
            return 0xD0;
        first = ((uint32_t)cyl * heads + head) * sectors + sec;
    } else {
        first = ((uint32_t)(uint8_t)r->dx << 16) | r->cx;
    }
    if (first >= capacity || count > capacity - first)
        return 0xD0;

    buffer = (uint8_t __far *)(((uint32_t)r->es << 16) | r->bp);
    while (done < count) {
        uint32_t lba = first + done;
        uint8_t chunk = (uint8_t)((count - done) > 128u ? 128u : (count - done));
        uint8_t cdb[6];
        cdb[0] = is_write ? 0x0A : 0x08;
        cdb[1] = (uint8_t)((lba >> 16) & 0x1Fu);
        cdb[2] = (uint8_t)(lba >> 8);
        cdb[3] = (uint8_t)lba;
        cdb[4] = chunk;
        cdb[5] = 0;
        if (sasi_exec(cdb, 6, buffer + done * bps, (uint32_t)chunk * bps,
                      is_write) != 0)
            return 0xD0;
        done += chunk;
    }
    return 0x00;
}

static uint8_t sasi_verify(struct saved_regs __far *r)
{
    uint16_t cyls = 0, heads = 0, sectors = 0, bps = 256;
    uint32_t capacity, first, lba;
    uint8_t cdb[6];

    if (!sasi_query_geom(&cyls, &heads, &sectors, &bps))
        return 0x60;
    capacity = (uint32_t)cyls * heads * sectors;
    if ((uint8_t)r->ax & 0x80u) {
        uint16_t cyl = r->cx;
        uint8_t head = (uint8_t)(r->dx >> 8);
        uint8_t sec = (uint8_t)r->dx;
        if (cyl >= cyls || head >= heads || sec >= sectors)
            return 0xD0;
        first = ((uint32_t)cyl * heads + head) * sectors + sec;
    } else {
        lba = ((uint32_t)(uint8_t)r->dx << 16) | r->cx;
        if (lba >= capacity)
            return 0xD0;
        first = (lba / sectors) * sectors;
    }
    cdb[0] = 0x0B;
    cdb[1] = (uint8_t)((first >> 16) & 0x1Fu);
    cdb[2] = (uint8_t)(first >> 8);
    cdb[3] = (uint8_t)first;
    cdb[4] = 0;
    cdb[5] = 0;
    return (sasi_exec(cdb, 6, (uint8_t __far *)0, 0, 0) == 0) ? 0x00 : 0xD0;
}

static uint8_t sasi_format(struct saved_regs __far *r, uint8_t ah)
{
    uint16_t cyls = 0, heads = 0, sectors = 0, bps = 256;
    uint32_t capacity, first, lba;
    uint8_t al = (uint8_t)r->ax;
    uint8_t cdb[6];

    if (ah & 0x80u)
        return 0xD0;
    if (!(al & 0x80u) && (uint8_t)r->dx)
        return 0x30;
    if (!sasi_query_geom(&cyls, &heads, &sectors, &bps))
        return 0x60;
    capacity = (uint32_t)cyls * heads * sectors;
    if (al & 0x80u) {
        uint16_t cyl = r->cx;
        uint8_t head = (uint8_t)(r->dx >> 8);
        uint8_t sec = (uint8_t)r->dx;
        if (cyl >= cyls || head >= heads || sec >= sectors)
            return 0xD0;
        first = ((uint32_t)cyl * heads + head) * sectors;
    } else {
        lba = r->cx;
        if (lba >= capacity)
            return 0xD0;
        first = (lba / sectors) * sectors;
    }
    cdb[0] = 0x06;
    cdb[1] = (uint8_t)((first >> 16) & 0x1Fu);
    cdb[2] = (uint8_t)(first >> 8);
    cdb[3] = (uint8_t)first;
    cdb[4] = 0;
    cdb[5] = 0;
    return (sasi_exec(cdb, 6, (uint8_t __far *)0, 0, 0) == 0) ? 0x00 : 0xD0;
}

void sasi_dispatch(struct saved_regs __far *r, uint16_t seg)
{
    uint8_t ah = (uint8_t)(r->ax >> 8);
    uint8_t al = (uint8_t)r->ax;
    uint8_t command = (uint8_t)(ah & 0x0Fu);
    (void)seg;

    if (command == 0x03) {
        uint16_t cyls = 0, heads = 0, sectors = 0, bps = 0;
        int found = sasi_query_geom(&cyls, &heads, &sectors, &bps);
        sasi_publish(found, cyls, heads, sectors, bps);
        sasi_result(r, 0x00);
        return;
    }

    if ((al & 0x0Fu) != 0 || !(wa_rd16(WA_DISK_EQUIP) & 0x0100u)) {
        sasi_result(r, 0x60);
        return;
    }

    if (ah == 0x04) {
        sasi_result(r, 0x01); /* SASI 10MB/generic media type */
        return;
    }
    if (ah == 0x84) {
        uint16_t cyls = 0, heads = 0, sectors = 0, bps = 256;
        if (!sasi_query_geom(&cyls, &heads, &sectors, &bps)) {
            sasi_result(r, 0x60);
            return;
        }
        r->bx = bps;
        r->cx = cyls;
        r->dx = (uint16_t)((heads << 8) | sectors);
        sasi_result(r, 0x01);
        return;
    }

    if (ah == 0x05 || ah == 0x06) {
        sasi_result(r, sasi_transfer(r, al, ah == 0x05));
        return;
    }
    if (ah == 0x01 || ah == 0x21) {
        sasi_result(r, sasi_verify(r));
        return;
    }
    if (ah == 0x0D || ah == 0x8D) {
        sasi_result(r, sasi_format(r, ah));
        return;
    }
    sasi_result(r, 0x40);
}

#ifdef __WATCOMC__
void sasi_jump_ipl(void);
#pragma aux sasi_jump_ipl = \
    "cli" \
    "xor ax, ax" \
    "mov ds, ax" \
    "mov es, ax" \
    "mov bp, ax" \
    "sti" \
    "db 0EAh, 00h, 00h, 0C0h, 1Fh" \
    aborts;
#endif

void sasi_boot_body(void)
{
    uint16_t cyls = 0, heads = 0, sectors = 0, bps = 256;
    uint8_t __far *dst = (uint8_t __far *)((uint32_t)0x1FC0 << 16);
    uint8_t count;
    uint8_t cdb[6];

    if (!wa_rd16(WA_SASI_GEOM_C) ||
        !sasi_query_geom(&cyls, &heads, &sectors, &bps))
        return;

    count = (uint8_t)(1024u / bps);
    cdb[0] = 0x08;
    cdb[1] = 0;
    cdb[2] = 0;
    cdb[3] = 0;
    cdb[4] = count;
    cdb[5] = 0;
    if (sasi_exec(cdb, 6, dst, 1024u, 0) != 0)
        return;
    if (dst[4] != 'I' || dst[5] != 'P' || dst[6] != 'L' || dst[7] != '1')
        return;

    wa_wr8(WA_DISK_BOOT, 0x80);
    sasi_jump_ipl();
}
