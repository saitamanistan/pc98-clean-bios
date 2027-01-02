/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * pc98_core.c: Unified C+Unicorn PC-98 machine core.
 */
#include "pc98_core.h"
#include "pc98_gfx.h"
#include "pc98_opna.h"
#include "pc98_sb16.h"

#include <ctype.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>

#include <unicorn/unicorn.h>
#include <unicorn/x86.h>

#define BANK_SIZE      32768u
#define N_BANKS        8
#define LOW_MEM_SIZE   0x100000u
#define A20_WIN_SIZE   0x10000u
#define GAIJI_SIZE     (2u * 0xC00u)
#define FONT_MAX_SIZE  0x100000u

/* ---- DMAC (uPD71071) ---------------------------------------- */
typedef struct {
    uint16_t base_addr;
    uint16_t base_count;
    uint32_t now_count;
    uint8_t mode;
    uint8_t page;
    uint8_t bank_wrap;
} dma_chan_t;

typedef struct {
    dma_chan_t chan[4];
    uint8_t status;
    uint8_t command;
    uint8_t mask;
    uint8_t flip_flop;
    /* Deferred TB cache invalidation range: calling uc_ctl_remove_cache()
     * from inside an active uc_emu_start() I/O or code hook can corrupt
     * Unicorn/QEMU TCG's code_gen_buffer (0xc0000005 in tcg_out_* on Win64).
     * Queue the dirty physical range here and flush it right after
     * uc_emu_start() returns. */
    uint32_t tb_inv_min;
    uint32_t tb_inv_max;
    int tb_inv_pending;
    uint32_t tb_inv_count;
} dmac_t;

static void dmac_queue_tb_inv(dmac_t *d, uint32_t lo, uint32_t hi)
{
    if (!d || lo >= hi)
        return;
    if (!d->tb_inv_pending) {
        d->tb_inv_min = lo;
        d->tb_inv_max = hi;
        d->tb_inv_pending = 1;
    } else {
        if (lo < d->tb_inv_min)
            d->tb_inv_min = lo;
        if (hi > d->tb_inv_max)
            d->tb_inv_max = hi;
    }
}

static void machine_queue_tb_inv(pc98_machine_t *m, uint32_t lo, uint32_t hi);

static void dmac_reset(dmac_t *d)
{
    int i;
    d->status = 0;
    d->command = 0;
    d->mask = 0xFF;
    d->flip_flop = 0;
    d->tb_inv_min = 0xFFFFFFFFu;
    d->tb_inv_max = 0;
    d->tb_inv_pending = 0;
    d->tb_inv_count = 0;
    for (i = 0; i < 4; i++)
        d->chan[i].now_count = 0;
}

static int dmac_ff(dmac_t *d)
{
    int ff = d->flip_flop;
    d->flip_flop ^= 1;
    return ff;
}

static int dma_dir(const dma_chan_t *ch)
{
    return (ch->mode & 0x20) ? -1 : 1;
}

static uint16_t dma_cur_addr(const dma_chan_t *ch)
{
    int32_t delta = (int32_t)ch->now_count * dma_dir(ch);
    return (uint16_t)((int32_t)ch->base_addr + delta);
}

static uint32_t dma_phys(const dma_chan_t *ch)
{
    return ((uint32_t)ch->page << 16) | dma_cur_addr(ch);
}

static void dmac_write_chan(dmac_t *d, int iport, uint8_t data)
{
    dma_chan_t *ch = &d->chan[(iport >> 1) & 3];
    if (iport & 1) {
        if (dmac_ff(d)) {
            ch->base_count = (uint16_t)((ch->base_count & 0x00FFu) | ((uint16_t)data << 8));
            ch->now_count = 0;
        } else {
            ch->base_count = (uint16_t)((ch->base_count & 0xFF00u) | data);
        }
    } else {
        if (dmac_ff(d)) {
            ch->base_addr = (uint16_t)((ch->base_addr & 0x00FFu) | ((uint16_t)data << 8));
            ch->now_count = 0;
        } else {
            ch->base_addr = (uint16_t)((ch->base_addr & 0xFF00u) | data);
        }
    }
}

static uint8_t dmac_read_chan(dmac_t *d, int iport)
{
    dma_chan_t *ch = &d->chan[(iport >> 1) & 3];
    uint16_t val = (iport & 1)
        ? (uint16_t)(ch->base_count - (uint16_t)ch->now_count)
        : dma_cur_addr(ch);
    int ff = dmac_ff(d);
    return (uint8_t)((val >> (ff << 3)) & 0xFFu);
}

static void dmac_write_cont(dmac_t *d, int iport, uint8_t data)
{
    switch (iport) {
    case 0: d->command = data; break;
    case 1:
        if (data & 4)
            d->status |= (uint8_t)(1u << ((data & 3) + 4));
        else
            d->status &= (uint8_t)~(1u << ((data & 3) + 4));
        d->status &= (uint8_t)~(1u << (data & 3));
        break;
    case 2:
        if (data & 4)
            d->mask |= (uint8_t)(1u << (data & 3));
        else
            d->mask &= (uint8_t)~(1u << (data & 3));
        break;
    case 3: d->chan[data & 3].mode = data; break;
    case 4: d->flip_flop = 0; break;
    case 5: dmac_reset(d); break;
    case 6: d->mask = 0; break;
    case 7: d->mask = data; break;
    default: break;
    }
}

static uint8_t dmac_read_cont(dmac_t *d, int iport)
{
    if (iport == 0) {
        uint8_t val = d->status;
        d->status &= 0xF0u;
        return val;
    }
    if (iport == 7)
        return d->mask;
    return 0;
}

static void dmac_step(dma_chan_t *ch)
{
    uint16_t before = dma_cur_addr(ch);
    ch->now_count++;
    if (ch->bank_wrap) {
        uint16_t after = dma_cur_addr(ch);
        int dir = dma_dir(ch);
        if (dir > 0 && after < before) {
            ch->page = (uint8_t)(((ch->page + 1) & ch->bank_wrap) |
                                 (ch->page & (uint8_t)~ch->bank_wrap));
        } else if (dir < 0 && after > before) {
            ch->page = (uint8_t)(((ch->page - 1) & ch->bank_wrap) |
                                 (ch->page & (uint8_t)~ch->bank_wrap));
        }
    }
}

static int dmac_phase(dmac_t *d, uc_engine *uc, int chan, uint32_t nbytes,
                      const uint8_t *in_buf, uint8_t *out_buf)
{
    dma_chan_t *ch = &d->chan[chan];
    uint32_t total;
    uint8_t ttype;
    uint32_t moved = 0;
    int expired = 0;
    uint32_t min_p = 0xFFFFFFFFu, max_p = 0;

    if (d->mask & (1u << chan))
        return -1;
    d->status |= (uint8_t)(1u << (chan + 4));
    total = (uint32_t)ch->base_count + 1u;
    ttype = ch->mode & 0x0Cu;
    while (moved < nbytes) {
        if (ch->now_count >= total) {
            expired = 1;
            if (ch->mode & 0x10u)
                ch->now_count = 0;
            else
                break;
        }
        if (ttype == 0x04u && in_buf) {
            uint32_t p = dma_phys(ch);
            uint8_t b = in_buf[moved];
            uc_mem_write(uc, p, &b, 1);
            if (p < min_p)
                min_p = p;
            if (p + 1u > max_p)
                max_p = p + 1u;
        } else if (ttype == 0x08u && out_buf) {
            uint8_t b = 0;
            uc_mem_read(uc, dma_phys(ch), &b, 1);
            out_buf[moved] = b;
        }
        dmac_step(ch);
        moved++;
        if (ch->now_count >= total)
            expired = 1;
    }
    if (min_p < max_p) {
        dmac_queue_tb_inv(d, min_p, max_p);
        uc_emu_stop(uc);
    }
    if (expired) {
        d->status |= (uint8_t)(1u << chan);
    }
    d->status &= (uint8_t)~(1u << (chan + 4));
    return (int)moved;
}

/* ---- FDC (1 MB interface) ----------------------------------- */
typedef struct {
    uint8_t c;
    uint8_t h;
    uint8_t r;
    uint8_t phys_track;
    uint16_t len;
    uint32_t img_offset;
    uint8_t *data;
} fd_sector_t;

typedef struct {
    int has_media;
    int write_protected;
    int dirty;
    char img_path[1024];
    uint8_t default_n;
    fd_sector_t *sectors;
    size_t n_sectors;
    size_t cap_sectors;
} fd_media_t;

typedef struct {
    fd_media_t media[4];
    uint32_t drives_mask;
    uint8_t mode;
    uint8_t ctrl;
    int ndma;
    int dma_stalled;
    int has_cmd;
    uint8_t cmd;
    uint8_t params[8];
    int nparams;
    int need;

    uint8_t *data_out;
    size_t data_out_len;
    size_t data_out_pos;

    uint8_t *data_in;
    size_t data_in_len;
    size_t data_in_need;
    int data_in_kind; /* 1=write, 2=format */
    uint8_t in_c, in_h, in_r, in_n;
    uint8_t in_unit;
    uint8_t in_spt, in_fill;

    uint8_t result[8];
    int res_len;
    int res_pos;
    uint8_t cyl[4];
    uint8_t last_cyl[4];
    uint16_t read_id_idx[4];
    uint8_t last_unit;
    int seek_done;
    int irq_pending;
    int latency_enabled;
    uint64_t ready_ns;
} fdc_t;

static uint64_t fdc_clock_ns(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return 0;
    return (uint64_t)now.tv_sec * 1000000000ULL + (uint64_t)now.tv_nsec;
}

static void fdc_add_latency_ns(fdc_t *f, uint64_t delay_ns)
{
    uint64_t now;
    if (!f->latency_enabled || delay_ns == 0)
        return;
    now = fdc_clock_ns();
    if (f->ready_ns < now)
        f->ready_ns = now;
    f->ready_ns += delay_ns;
}

static uint8_t sector_n_from_len(uint32_t len)
{
    uint8_t n = 0;
    uint32_t s = 128u;
    while (s < len && n < 7) {
        s <<= 1;
        n++;
    }
    return n;
}

static void fd_media_clear(fd_media_t *f)
{
    size_t i;
    for (i = 0; i < f->n_sectors; i++)
        free(f->sectors[i].data);
    free(f->sectors);
    f->sectors = NULL;
    f->n_sectors = 0;
    f->cap_sectors = 0;
    f->has_media = 0;
    f->write_protected = 0;
    f->dirty = 0;
    f->img_path[0] = '\0';
    f->default_n = 3;
}

static void fdc_clear_media(fdc_t *f)
{
    unsigned i;
    for (i = 0; i < 4; i++)
        fd_media_clear(&f->media[i]);
}

static fd_sector_t *fdc_find_sector_on_track(const fd_media_t *f,
                                             uint8_t phys_track,
                                             uint8_t c, uint8_t h, uint8_t r)
{
    size_t i;
    for (i = 0; i < f->n_sectors; i++) {
        if (f->sectors[i].phys_track == phys_track &&
            f->sectors[i].c == c && f->sectors[i].h == h &&
            f->sectors[i].r == r)
            return &f->sectors[i];
    }
    return NULL;
}

static fd_sector_t *fdc_find_sector(const fd_media_t *f, uint8_t c, uint8_t h,
                                    uint8_t r)
{
    size_t i;
    for (i = 0; i < f->n_sectors; i++) {
        if (f->sectors[i].c == c && f->sectors[i].h == h &&
            f->sectors[i].r == r)
            return &f->sectors[i];
    }
    return NULL;
}

/* Full-ID variants: the sector's length must also decode to
 * the requested N.  Some images record one physical track in
 * two table entries, one per sector-size view (a 256-byte
 * view and a 1024-byte view of the same (C,H)); the (C,H,R)
 * search above stops at the first view and the transfer then
 * fails on the N check, so READ resolves the complete
 * (C,H,R,N) ID -- within the addressed track only (see the
 * READ DATA case in fdc_execute for the slot rule). */
static fd_sector_t *fdc_find_sector_on_track_id(const fd_media_t *f,
                                                uint8_t phys_track,
                                                uint8_t c, uint8_t h,
                                                uint8_t r, uint8_t n)
{
    size_t i;
    for (i = 0; i < f->n_sectors; i++) {
        if (f->sectors[i].phys_track == phys_track &&
            f->sectors[i].c == c && f->sectors[i].h == h &&
            f->sectors[i].r == r &&
            sector_n_from_len(f->sectors[i].len) == n)
            return &f->sectors[i];
    }
    return NULL;
}

static int fdc_put_sector_track_at(fd_media_t *f, uint8_t phys_track,
                                   uint8_t c, uint8_t h, uint8_t r,
                                   const uint8_t *data, uint16_t len,
                                   uint32_t img_offset)
{
    fd_sector_t *s = fdc_find_sector_on_track(f, phys_track, c, h, r);
    uint8_t *copy = malloc(len);
    if (!copy)
        return -1;
    memcpy(copy, data, len);
    if (s) {
        free(s->data);
        s->data = copy;
        s->len = len;
        if (img_offset != 0xFFFFFFFFu)
            s->img_offset = img_offset;
        f->has_media = 1;
        return 0;
    }
    if (f->n_sectors == f->cap_sectors) {
        size_t ncap = f->cap_sectors ? f->cap_sectors * 2 : 256;
        fd_sector_t *arr = realloc(f->sectors, ncap * sizeof(*arr));
        if (!arr) {
            free(copy);
            return -1;
        }
        f->sectors = arr;
        f->cap_sectors = ncap;
    }
    f->sectors[f->n_sectors].c = c;
    f->sectors[f->n_sectors].h = h;
    f->sectors[f->n_sectors].r = r;
    f->sectors[f->n_sectors].phys_track = phys_track;
    f->sectors[f->n_sectors].len = len;
    f->sectors[f->n_sectors].img_offset = img_offset;
    f->sectors[f->n_sectors].data = copy;
    f->n_sectors++;
    f->has_media = 1;
    return 0;
}

static int fdc_put_sector(fd_media_t *f, uint8_t c, uint8_t h, uint8_t r,
                          const uint8_t *data, uint16_t len)
{
    return fdc_put_sector_track_at(f, (uint8_t)(c * 2u + h), c, h, r, data,
                                   len, 0xFFFFFFFFu);
}

static int fdc_put_sector_at(fd_media_t *f, uint8_t c, uint8_t h, uint8_t r,
                             const uint8_t *data, uint16_t len,
                             uint32_t img_offset)
{
    return fdc_put_sector_track_at(f, (uint8_t)(c * 2u + h), c, h, r, data,
                                   len, img_offset);
}

static void fdc_reset(fdc_t *f)
{
    f->ndma = 0;
    f->dma_stalled = 0;
    f->has_cmd = 0;
    f->nparams = 0;
    f->need = 0;
    free(f->data_out);
    f->data_out = NULL;
    f->data_out_len = 0;
    f->data_out_pos = 0;
    free(f->data_in);
    f->data_in = NULL;
    f->data_in_len = 0;
    f->data_in_need = 0;
    f->data_in_kind = 0;
    f->res_len = 0;
    f->res_pos = 0;
    memset(f->cyl, 0, sizeof(f->cyl));
    memset(f->last_cyl, 0, sizeof(f->last_cyl));
    f->last_unit = 0;
    f->seek_done = 0;
    f->irq_pending = 0;
    f->ready_ns = 0;
}

static void fdc_set_result(fdc_t *f, const uint8_t *bytes, int n)
{
    memcpy(f->result, bytes, (size_t)n);
    f->res_len = n;
    f->res_pos = 0;
    if (n == 7)
        f->irq_pending = 1;
}

static int fdc_need_params(uint8_t cmd)
{
    switch (cmd) {
    case 0x03: return 2;
    case 0x04: return 1;
    case 0x07: return 1;
    case 0x0F: return 2;
    case 0x08: return 0;
    case 0x0A: case 0x4A: return 1;
    case 0x06: case 0x46: return 8;
    case 0x05: case 0x45: return 8;
    case 0x0D: case 0x4D: return 5;
    default: return 0;
    }
}

static uint8_t fdc_msr(const fdc_t *f)
{
    if (!(f->mode & 1u))
        return 0xFF;
    if (f->dma_stalled)
        return 0x10;
    if (f->latency_enabled && f->ready_ns > 0) {
        if (fdc_clock_ns() < f->ready_ns)
            return 0x10; /* BUSY / RQM=0; cb_in yields so BGM/VSYNC keep running */
        ((fdc_t *)f)->ready_ns = 0;
    }
    if (f->data_out_pos < f->data_out_len)
        return 0xF0;
    if (f->res_pos < f->res_len)
        return 0xD0;
    if (f->data_in_need)
        return 0xB0;
    return 0x80;
}

static void fdc_finish_data_in(fdc_t *f)
{
    int kind = f->data_in_kind;
    uint8_t *buf = f->data_in;
    fd_media_t *m = &f->media[f->in_unit & 3u];
    f->data_in = NULL;
    f->data_in_len = 0;
    f->data_in_need = 0;
    f->data_in_kind = 0;
    if (kind == 1) {
        if (!m->has_media) {
            uint8_t err[7] = {0x40, 0x01, 0, f->in_c, f->in_h, f->in_r, f->in_n};
            fdc_set_result(f, err, 7);
        } else if (m->write_protected) {
            uint8_t err[7] = {0x40, 0x02, 0, f->in_c, f->in_h, f->in_r, f->in_n};
            fdc_set_result(f, err, 7);
        } else {
            uint16_t sz = (uint16_t)(128u << f->in_n);
            fdc_put_sector(m, f->in_c, f->in_h, f->in_r, buf, sz);
            m->dirty = 1;
            uint8_t ok[7] = {0, 0, 0, f->in_c, f->in_h, f->in_r, f->in_n};
            fdc_set_result(f, ok, 7);
        }
    } else if (kind == 2) {
        if (!m->has_media) {
            uint8_t err[7] = {0x40, 0x01, 0, 0, 0, 0, 0};
            fdc_set_result(f, err, 7);
        } else if (m->write_protected) {
            uint8_t err[7] = {0x40, 0x02, 0, 0, 0, 0, 0};
            fdc_set_result(f, err, 7);
        } else {
            uint8_t i;
            uint8_t lc = 0, lh = 0, lr = 0, ln = 0;
            uint8_t *fill_buf = NULL;
            for (i = 0; i < f->in_spt; i++) {
                uint8_t c = buf[i * 4 + 0];
                uint8_t h = buf[i * 4 + 1];
                uint8_t r = buf[i * 4 + 2];
                uint8_t n = buf[i * 4 + 3];
                uint16_t sz = (uint16_t)(128u << n);
                fill_buf = malloc(sz);
                if (fill_buf) {
                    memset(fill_buf, f->in_fill, sz);
                    fdc_put_sector(m, c, h, r, fill_buf, sz);
                    free(fill_buf);
                }
                lc = c; lh = h; lr = r; ln = n;
            }
            m->dirty = 1;
            uint8_t ok[7] = {0, 0, 0, lc, lh, lr, ln};
            fdc_set_result(f, ok, 7);
        }
    }
    free(buf);
}

static void fdc_execute(fdc_t *f, dmac_t *dma, uc_engine *uc, uint8_t cmd,
                        const uint8_t *p)
{
    uint8_t unit = 0;
    fd_media_t *m;
    if (cmd == 0x04 || cmd == 0x07 || cmd == 0x0F || cmd == 0x0A ||
        cmd == 0x4A || cmd == 0x06 || cmd == 0x46 || cmd == 0x05 ||
        cmd == 0x45 || cmd == 0x0D || cmd == 0x4D) {
        unit = p[0] & 3u;
        f->last_unit = unit;
    }
    m = &f->media[unit];
    if (cmd == 0x03) {
        f->ndma = (p[1] & 0x01) != 0;
        return;
    }
    if (cmd == 0x04) {
        uint8_t st3 = (uint8_t)(0x08u | unit);
        if (!(f->drives_mask & (1u << unit)))
            st3 |= 0x80u;
        else if (m->has_media)
            st3 |= 0x20u;
        if (m->write_protected)
            st3 |= 0x40u;
        fdc_set_result(f, &st3, 1);
        return;
    }
    if (cmd == 0x07) {
        uint8_t diff = f->cyl[unit];
        f->cyl[unit] = 0;
        f->read_id_idx[unit] = 0;
        f->seek_done = 1;
        f->irq_pending = 1;
        if (diff > 0) {
            uint64_t ms = (uint64_t)diff * 3u + 6u;
            if (ms > 60u) ms = 60u;
            fdc_add_latency_ns(f, ms * 1000000ULL);
        }
        return;
    }
    if (cmd == 0x0F) {
        uint8_t old_cyl = f->cyl[unit];
        uint8_t new_cyl = p[1];
        uint8_t diff = (new_cyl > old_cyl) ? (uint8_t)(new_cyl - old_cyl)
                                           : (uint8_t)(old_cyl - new_cyl);
        if (old_cyl != new_cyl)
            f->read_id_idx[unit] = 0;
        f->cyl[unit] = new_cyl;
        f->last_cyl[unit] = f->cyl[unit];
        f->seek_done = 1;
        f->irq_pending = 1;
        if (diff > 0) {
            uint64_t ms = (uint64_t)diff * 3u + 6u;
            if (ms > 60u) ms = 60u;
            fdc_add_latency_ns(f, ms * 1000000ULL);
        }
        return;
    }
    if (cmd == 0x0A || cmd == 0x4A) {
        uint8_t head, cur_c;
        size_t i;
        if (!m->has_media) {
            uint8_t err[7] = {0x40, 0x01, 0, 0, 0, 0, 0};
            fdc_set_result(f, err, 7);
            return;
        }
        head = (p[0] >> 2) & 1u;
        cur_c = f->cyl[unit];
        {
            uint8_t pt = (uint8_t)(cur_c * 2u + head);
            size_t count = 0, target = 0, seen = 0;
            for (i = 0; i < m->n_sectors; i++) {
                if (m->sectors[i].phys_track == pt)
                    count++;
            }
            if (count > 0) {
                target = (size_t)(f->read_id_idx[unit] % count);
                f->read_id_idx[unit] =
                    (uint16_t)((target + 1u) % count);
                for (i = 0; i < m->n_sectors; i++) {
                    if (m->sectors[i].phys_track == pt) {
                        if (seen == target) {
                            uint8_t res[7] = {
                                0, 0, 0, m->sectors[i].c, m->sectors[i].h,
                                m->sectors[i].r,
                                sector_n_from_len(m->sectors[i].len)};
                            fdc_set_result(f, res, 7);
                            return;
                        }
                        seen++;
                    }
                }
            }
        }
        {
            size_t count = 0, target = 0, seen = 0;
            for (i = 0; i < m->n_sectors; i++) {
                if (m->sectors[i].c == cur_c && m->sectors[i].h == head)
                    count++;
            }
            if (count > 0) {
                target = (size_t)(f->read_id_idx[unit] % count);
                f->read_id_idx[unit] =
                    (uint16_t)((target + 1u) % count);
                for (i = 0; i < m->n_sectors; i++) {
                    if (m->sectors[i].c == cur_c && m->sectors[i].h == head) {
                        if (seen == target) {
                            uint8_t res[7] = {
                                0, 0, 0, m->sectors[i].c, m->sectors[i].h,
                                m->sectors[i].r,
                                sector_n_from_len(m->sectors[i].len)};
                            fdc_set_result(f, res, 7);
                            return;
                        }
                        seen++;
                    }
                }
            }
        }
        {
            uint8_t res[7] = {0, 0, 0, cur_c, head, 1, m->default_n};
            fdc_set_result(f, res, 7);
        }
        return;
    }
    if (cmd == 0x06 || cmd == 0x46) {
        uint8_t c = p[1], h = p[2], r = p[3], n = p[4];
        fd_sector_t *s;
        if (!m->has_media) {
            uint8_t err[7] = {0x40, 0x01, 0, 0, 0, 0, 0};
            fdc_set_result(f, err, 7);
            return;
        }
        {
            uint8_t pt;
            /* The searched track is the one the FDC is
             * positioned on: the last SEEK target plus this
             * command's head-select bit (the NP-line slot
             * model; the media loaders record one table
             * entry per such slot).  A position left stale
             * by RECALIBRATE -- last_cyl no longer matches --
             * re-syncs from the command's C before the
             * search, as the NP-line FDC does.  The full ID
             * is matched inside that track only: an ID held
             * by another recorded entry keeps the not-found
             * error, which is what lets a caller steer a
             * read between two entries carrying the same ID
             * by the head-select bit alone. */
            if (f->last_cyl[unit] != f->cyl[unit])
                f->cyl[unit] = c;
            pt = (uint8_t)(f->cyl[unit] * 2u + ((p[0] >> 2) & 1u));
            s = fdc_find_sector_on_track_id(m, pt, c, h, r, n);
        }
        if (!s) {
            uint8_t err[7] = {0x40, 0x04, 0, c, h, r, n};
            fdc_set_result(f, err, 7);
            return;
        }
        if (f->ndma) {
            free(f->data_out);
            f->data_out = malloc(s->len);
            if (f->data_out) {
                memcpy(f->data_out, s->data, s->len);
                f->data_out_len = s->len;
                f->data_out_pos = 0;
            }
        } else {
            if (!dma || dmac_phase(dma, uc, 2, s->len, s->data, NULL) < 0) {
                f->dma_stalled = 1;
                return;
            }
        }
        {
            uint8_t ok[7] = {0, 0, 0, c, h, r, n};
            fdc_add_latency_ns(f, (uint64_t)s->len * 20000ULL + 6000000ULL);
            fdc_set_result(f, ok, 7);
        }
        return;
    }
    if (cmd == 0x05 || cmd == 0x45) {
        uint8_t c = p[1], h = p[2], r = p[3], n = p[4];
        uint32_t sz = 128u << n;
        if (f->ndma) {
            free(f->data_in);
            f->data_in = malloc(sz);
            f->data_in_len = 0;
            f->data_in_need = sz;
            f->data_in_kind = 1;
            f->in_c = c; f->in_h = h; f->in_r = r; f->in_n = n;
            f->in_unit = unit;
            return;
        }
        if (!m->has_media) {
            uint8_t err[7] = {0x40, 0x01, 0, c, h, r, n};
            fdc_set_result(f, err, 7);
            return;
        }
        if (m->write_protected) {
            uint8_t err[7] = {0x40, 0x02, 0, c, h, r, n};
            fdc_set_result(f, err, 7);
            return;
        }
        {
            uint8_t *tmp = malloc(sz);
            int moved = dma ? dmac_phase(dma, uc, 2, sz, NULL, tmp) : -1;
            if (moved < 0) {
                free(tmp);
                f->dma_stalled = 1;
                return;
            }
            if ((uint32_t)moved != sz) {
                free(tmp);
                uint8_t err[7] = {0x40, 0x20, 0, c, h, r, n};
                fdc_set_result(f, err, 7);
                return;
            }
            fdc_put_sector(m, c, h, r, tmp, (uint16_t)sz);
            m->dirty = 1;
            free(tmp);
            {
                uint8_t ok[7] = {0, 0, 0, c, h, r, n};
                fdc_add_latency_ns(f, (uint64_t)sz * 20000ULL + 6000000ULL);
                fdc_set_result(f, ok, 7);
            }
        }
        return;
    }
    if (cmd == 0x0D || cmd == 0x4D) {
        uint8_t spt = p[2], fill = p[4];
        size_t need = 4u * spt;
        free(f->data_in);
        f->data_in = malloc(need ? need : 1);
        f->data_in_len = 0;
        f->data_in_need = need;
        f->data_in_kind = 2;
        f->in_unit = unit;
        f->in_spt = spt;
        f->in_fill = fill;
        return;
    }
}

static void fdc_write_data(fdc_t *f, dmac_t *dma, uc_engine *uc, uint8_t byte)
{
    if (!(f->mode & 1u) || f->dma_stalled)
        return;
    if (f->data_in_need) {
        if (f->data_in && f->data_in_len < f->data_in_need)
            f->data_in[f->data_in_len++] = byte;
        if (f->data_in_len >= f->data_in_need)
            fdc_finish_data_in(f);
        return;
    }
    if (!f->has_cmd) {
        f->cmd = byte;
        f->has_cmd = 1;
        f->nparams = 0;
        f->need = fdc_need_params(byte);
        if (byte == 0x08) {
            uint8_t u = f->last_unit;
            uint8_t res[2] = {(uint8_t)(0x20u | u), f->cyl[u]};
            f->irq_pending = 0;
            fdc_set_result(f, res, 2);
            f->has_cmd = 0;
        } else if (f->need == 0) {
            f->has_cmd = 0;
        }
        return;
    }
    if (f->nparams < 8)
        f->params[f->nparams] = byte;
    f->nparams++;
    if (f->nparams < f->need)
        return;
    f->has_cmd = 0;
    fdc_execute(f, dma, uc, f->cmd, f->params);
}

static uint8_t fdc_read_data(fdc_t *f)
{
    if (!(f->mode & 1u))
        return 0xFF;
    if (f->data_out_pos < f->data_out_len)
        return f->data_out[f->data_out_pos++];
    if (f->res_pos < f->res_len) {
        uint8_t b = f->result[f->res_pos++];
        if (f->res_pos >= f->res_len)
            f->irq_pending = 0;
        return b;
    }
    return 0xFF;
}

/* ---- CMT stub ----------------------------------------------- */
typedef struct {
    uint8_t *stream;
    uint32_t stream_len;
    uint32_t pos;
    uint8_t *tx;
    uint32_t tx_len;
    uint32_t tx_cap;
    uint8_t latch_lo;
    uint8_t latch_hi;
    uint8_t *latches;
    uint32_t latches_len;
    uint32_t latches_cap;
} cmt_t;

static uint8_t cmt_status(const cmt_t *c)
{
    uint8_t st = 0x05; /* TXRDY | TXEMPTY */
    if (!c->stream)
        return st;
    if (c->pos < c->stream_len)
        return (uint8_t)(st | 0x02u); /* RXRDY */
    return (uint8_t)(st | 0x20u);     /* FE */
}

static uint8_t cmt_read_data(cmt_t *c)
{
    if (c->stream && c->pos < c->stream_len)
        return c->stream[c->pos++];
    return 0x00;
}

static void cmt_write_data(cmt_t *c, uint8_t b)
{
    if (c->tx_len == c->tx_cap) {
        uint32_t ncap = c->tx_cap ? c->tx_cap * 2 : 64;
        uint8_t *p = realloc(c->tx, ncap);
        if (!p)
            return;
        c->tx = p;
        c->tx_cap = ncap;
    }
    c->tx[c->tx_len++] = b;
}

static void cmt_record_latch(cmt_t *c, uint8_t b)
{
    if (c->latches_len == c->latches_cap) {
        uint32_t ncap = c->latches_cap ? c->latches_cap * 2 : 64;
        uint8_t *p = realloc(c->latches, ncap);
        if (!p)
            return;
        c->latches = p;
        c->latches_cap = ncap;
    }
    c->latches[c->latches_len++] = b;
}

/* ---- IDE stub ----------------------------------------------- */
typedef struct {
    uint32_t lba;
    uint8_t data[512];
} ide_sector_t;

#define IDE_HASH_BUCKETS 4096u

/* One ATA drive on the primary IDE channel.  The controller's task
 * file registers are shared; bit 4 of the device/head register (64Ch)
 * selects master (0) or slave (1), and the selected drive owns its
 * status, IDENTIFY block and data phase. */
typedef struct {
    int present;
    uint8_t status;
    uint8_t command;
    uint16_t words[256];
    uint16_t pos;
    uint32_t transfer_lba;
    uint16_t transfer_pos;
    uint16_t transfer_rem;
    int transfer_write;
    uint8_t transfer_buf[512];
    FILE *img_fp;
    char *img_path;
    uint8_t *img_cache;
    uint32_t img_data_off;
    uint32_t img_total_lbas;
    ide_sector_t *sectors;
    int *hash_next;
    int hash_head[IDE_HASH_BUCKETS];
    size_t n_sectors;
    size_t cap_sectors;
} ide_drive_t;

typedef struct {
    ide_drive_t drive[2];      /* 0 = primary master, 1 = slave */
    uint8_t device;            /* 64Ch device/head register */
    uint8_t reg_644;
    uint8_t reg_646;
    uint8_t reg_648;
    uint8_t reg_64a;
    uint8_t bmdma_cmd;
    uint8_t bmdma_status;
    uint32_t bmdma_addr;
} ide_t;

static ide_drive_t *ide_selected(ide_t *ide)
{
    return &ide->drive[(ide->device >> 4) & 1u];
}

static const ide_drive_t *ide_selected_const(const ide_t *ide)
{
    return &ide->drive[(ide->device >> 4) & 1u];
}

static void ide_drive_close(ide_drive_t *d)
{
    if (d->img_fp) {
        fclose(d->img_fp);
        d->img_fp = NULL;
    }
    free(d->img_path);
    d->img_path = NULL;
    free(d->img_cache);
    d->img_cache = NULL;
    free(d->sectors);
    d->sectors = NULL;
    free(d->hash_next);
    d->hash_next = NULL;
    d->n_sectors = 0;
    d->cap_sectors = 0;
    d->img_data_off = 0;
    d->img_total_lbas = 0;
}

static void ide_drive_init(ide_drive_t *d, int present)
{
    size_t i;
    ide_drive_close(d);
    memset(d, 0, sizeof(*d));
    for (i = 0; i < IDE_HASH_BUCKETS; i++)
        d->hash_head[i] = -1;
    d->present = present;
    d->status = present ? 0x40 : 0x00;
    d->words[0] = 0x0040;
    d->words[1] = 1505;
    d->words[3] = 8;
    d->words[6] = 17;
}

static void ide_init(ide_t *ide, int present)
{
    ide_drive_close(&ide->drive[0]);
    ide_drive_close(&ide->drive[1]);
    memset(ide, 0, sizeof(*ide));
    ide_drive_init(&ide->drive[0], present);
    ide_drive_init(&ide->drive[1], 0);
    ide->reg_644 = 1;
    ide->reg_646 = 1;
}

static void ide_drive_eject(ide_t *ide, int slot)
{
    if (slot < 0 || slot > 1)
        return;
    ide_drive_init(&ide->drive[slot], 0);
    if (slot == 0)
        ide->device &= (uint8_t)~0x10u;
}

static int ide_load_file_slot(pc98_machine_t *m, int slot, const char *path);

static ide_sector_t *ide_find_sector(const ide_drive_t *d, uint32_t lba)
{
    uint32_t b = lba & (IDE_HASH_BUCKETS - 1u);
    int idx = d->hash_head[b];
    while (idx >= 0) {
        if (d->sectors[idx].lba == lba)
            return &d->sectors[idx];
        idx = d->hash_next[idx];
    }
    return NULL;
}

static int ide_read_sector_lba(ide_drive_t *d, uint32_t lba, uint8_t out[512])
{
    ide_sector_t *s = ide_find_sector(d, lba);
    if (s) {
        memcpy(out, s->data, 512);
        return 0;
    }
    if (d->img_cache && lba < d->img_total_lbas) {
        memcpy(out, d->img_cache + (size_t)lba * 512u, 512);
        return 0;
    }
    if (d->img_fp && lba < d->img_total_lbas) {
        long off = (long)d->img_data_off + (long)lba * 512L;
        if (fseek(d->img_fp, off, SEEK_SET) == 0 &&
            fread(out, 1, 512, d->img_fp) == 512)
            return 0;
    }
    return -1;
}

static int ide_write_sector_lba(ide_drive_t *d, uint32_t lba,
                                const uint8_t in[512])
{
    if (d->img_fp) {
        long off = (long)d->img_data_off + (long)lba * 512L;
        if (lba >= d->img_total_lbas ||
            fseek(d->img_fp, off, SEEK_SET) != 0 ||
            fwrite(in, 1, 512, d->img_fp) != 512 || fflush(d->img_fp) != 0)
            return -1;
        if (d->img_cache)
            memcpy(d->img_cache + (size_t)lba * 512u, in, 512);
        return 0;
    }
    ide_sector_t *s = ide_find_sector(d, lba);
    if (!s) {
        if (d->n_sectors == d->cap_sectors) {
            size_t ncap = d->cap_sectors ? d->cap_sectors * 2 : 64;
            ide_sector_t *arr = realloc(d->sectors, ncap * sizeof(*arr));
            int *nxt = arr ? realloc(d->hash_next, ncap * sizeof(*nxt)) : NULL;
            if (arr && nxt) {
                d->sectors = arr;
                d->hash_next = nxt;
                d->cap_sectors = ncap;
            } else {
                if (arr) d->sectors = arr;
                return -1;
            }
        }
        if (d->n_sectors < d->cap_sectors) {
            size_t idx = d->n_sectors++;
            uint32_t b = lba & (IDE_HASH_BUCKETS - 1u);
            s = &d->sectors[idx];
            s->lba = lba;
            d->hash_next[idx] = d->hash_head[b];
            d->hash_head[b] = (int)idx;
        }
    }
    if (s)
        memcpy(s->data, in, 512);
    return s ? 0 : -1;
}

static uint32_t ide_get_lba(const ide_t *ide)
{
    const ide_drive_t *d = ide_selected_const(ide);
    if (ide->device & 0x40) {
        return ((uint32_t)(ide->device & 0x0Fu) << 24) |
               ((uint32_t)ide->reg_64a << 16) |
               ((uint32_t)ide->reg_648 << 8) |
               ide->reg_646;
    } else {
        uint32_t cyl = ide->reg_648 | ((uint32_t)ide->reg_64a << 8);
        uint32_t head = ide->device & 0x0Fu;
        uint32_t sec = (uint32_t)(ide->reg_646 ? ide->reg_646 - 1 : 0);
        return (cyl * d->words[3] + head) * d->words[6] + sec;
    }
}

static int ide_next_prd(uc_engine *uc, uint32_t prd_phys, uint32_t *prd_idx,
                        uint32_t *buf_phys, uint32_t *rem, int *eot)
{
    uint8_t prd[8];
    uint32_t cnt_word;
    if (*eot || *prd_idx >= 64u)
        return 0;
    uc_mem_read(uc, prd_phys + (*prd_idx) * 8u, prd, 8);
    *buf_phys = (uint32_t)prd[0] | ((uint32_t)prd[1] << 8) |
                ((uint32_t)prd[2] << 16) | ((uint32_t)prd[3] << 24);
    cnt_word = (uint32_t)prd[4] | ((uint32_t)prd[5] << 8) |
               ((uint32_t)prd[6] << 16) | ((uint32_t)prd[7] << 24);
    *rem = cnt_word & 0xFFFFu;
    if (*rem == 0)
        *rem = 0x10000u;
    *eot = (cnt_word & 0x80000000u) != 0;
    (*prd_idx)++;
    return 1;
}

static void debug_record(pc98_machine_t *m, unsigned kind, uint32_t addr,
                         uint32_t val, uint32_t size, uint32_t aux);

static void ide_exec_dma(ide_t *ide, uc_engine *uc, int is_write, pc98_machine_t *m)
{
    ide_drive_t *d = ide_selected(ide);
    uint32_t lba = ide_get_lba(ide);
    uint32_t prd_phys = ide->bmdma_addr;
    uint32_t prd_idx = 0;
    uint32_t buf_phys = 0, rem = 0;
    int eot = 0;
    if (!uc || !d->present || !(ide->bmdma_cmd & 0x01u)) {
        d->status = 0x41;
        ide->bmdma_status |= 0x02u;
        return;
    }
    for (;;) {
        uint8_t sec[512];
        uint32_t off = 0;
        if (rem == 0 && !ide_next_prd(uc, prd_phys, &prd_idx, &buf_phys, &rem, &eot))
            break;
        if (!is_write && ide_read_sector_lba(d, lba, sec) != 0) {
            d->status = 0x41;
            ide->bmdma_status |= 0x06u;
            return;
        }
        while (off < 512u) {
            uint32_t take;
            if (rem == 0 && !ide_next_prd(uc, prd_phys, &prd_idx, &buf_phys, &rem, &eot)) {
                d->status = 0x41;
                ide->bmdma_status |= 0x06u;
                return;
            }
            take = 512u - off;
            if (take > rem)
                take = rem;
            if (is_write)
                uc_mem_read(uc, buf_phys, sec + off, take);
            else {
                uc_mem_write(uc, buf_phys, sec + off, take);
                machine_queue_tb_inv(m, buf_phys, buf_phys + take);
            }
            debug_record(m, DBG_IDE, buf_phys, d->command |
                         ((ide->device & 0x10u) << 4) | (off << 16), take, lba);
            buf_phys += take;
            rem -= take;
            off += take;
        }
        if (is_write && ide_write_sector_lba(d, lba, sec) != 0) {
            d->status = 0x41;
            ide->bmdma_status |= 0x06u;
            return;
        }
        lba++;
    }
    d->status = 0x40;
    ide->bmdma_status |= 0x04u;
    if (!is_write)
        uc_emu_stop(uc);
}

static void ide_write_reg(ide_t *ide, uc_engine *uc, uint32_t port, uint8_t value,
                          pc98_machine_t *m)
{
    if (port == 0x644) ide->reg_644 = value;
    else if (port == 0x646) ide->reg_646 = value;
    else if (port == 0x648) ide->reg_648 = value;
    else if (port == 0x64A) ide->reg_64a = value;
    else if (port == 0x64C) ide->device = value;
    else if (port == 0x64E) {
        ide_drive_t *d = ide_selected(ide);
        d->command = value;
        if (value == 0xEC && d->present) {
            d->pos = 0;
            d->status = 0x48;
        } else if (value == 0x40 && d->present) {
            uint32_t vlba, vcount, vcap;
            if (ide->device & 0x40) {
                vlba = ((uint32_t)(ide->device & 0x0Fu) << 24) |
                       ((uint32_t)ide->reg_64a << 16) |
                       ((uint32_t)ide->reg_648 << 8) |
                       ide->reg_646;
            } else {
                uint32_t cyl = ide->reg_648 | ((uint32_t)ide->reg_64a << 8);
                uint32_t head = ide->device & 0x0Fu;
                uint32_t sec = (uint32_t)(ide->reg_646 ? ide->reg_646 - 1 : 0);
                vlba = (cyl * d->words[3] + head) * d->words[6] + sec;
            }
            vcount = ide->reg_644 ? ide->reg_644 : 256u;
            vcap = d->img_total_lbas
                       ? d->img_total_lbas
                       : (uint32_t)d->words[1] * d->words[3] * d->words[6];
            d->status = (vlba + vcount <= vcap) ? 0x40 : 0x41;
        } else if ((value == 0x20 || value == 0x30) && d->present) {
            d->transfer_write = (value == 0x30);
            if (ide->device & 0x40) {
                d->transfer_lba = ((uint32_t)(ide->device & 0x0Fu) << 24) |
                                  ((uint32_t)ide->reg_64a << 16) |
                                  ((uint32_t)ide->reg_648 << 8) |
                                  ide->reg_646;
            } else {
                uint32_t cyl = ide->reg_648 | ((uint32_t)ide->reg_64a << 8);
                uint32_t head = ide->device & 0x0Fu;
                uint32_t sec = (uint32_t)(ide->reg_646 ? ide->reg_646 - 1 : 0);
                d->transfer_lba = (cyl * d->words[3] + head) * d->words[6] + sec;
            }
            d->transfer_pos = 0;
            d->transfer_rem = ide->reg_644 ? ide->reg_644 : 256u;
            if (d->transfer_write)
                d->status = 0x48;
            else
                d->status = (ide_read_sector_lba(d, d->transfer_lba,
                                                 d->transfer_buf) == 0)
                                ? 0x48
                                : 0x41;
        } else if ((value == 0xC8 || value == 0xCA) && d->present) {
            ide_exec_dma(ide, uc, value == 0xCA, m);
        } else {
            d->status = d->present ? 0x41 : 0x00;
        }
    }
}

static uint8_t ide_read_reg(const ide_t *ide, uint32_t port)
{
    const ide_drive_t *d = ide_selected_const(ide);
    if (port == 0x64E)
        return d->present ? d->status : 0xFFu;
    if (!d->present)
        return 0xFFu;
    if (port == 0x644) return ide->reg_644;
    if (port == 0x646) return ide->reg_646;
    if (port == 0x648) return ide->reg_648;
    if (port == 0x64A) return ide->reg_64a;
    if (port == 0x64C) return ide->device;
    return 0x00;
}

static uint16_t ide_read_data_word(ide_t *ide)
{
    ide_drive_t *d = ide_selected(ide);
    if (d->command == 0x20 && (d->status & 0x08)) {
        uint16_t off = (uint16_t)(d->transfer_pos * 2);
        uint16_t val = (uint16_t)(d->transfer_buf[off] |
                                  (d->transfer_buf[off + 1] << 8));
        d->transfer_pos++;
        if (d->transfer_pos == 256) {
            d->transfer_rem--;
            if (d->transfer_rem > 0) {
                d->transfer_lba++;
                d->transfer_pos = 0;
                d->status = (ide_read_sector_lba(d, d->transfer_lba,
                                                 d->transfer_buf) == 0)
                                ? 0x48
                                : 0x41;
            } else {
                d->status = 0x40;
            }
        }
        return val;
    }
    if (!d->present || !(d->status & 0x08) || d->pos >= 256)
        return 0xFFFF;
    {
        uint16_t val = d->words[d->pos++];
        if (d->pos == 256)
            d->status = 0x40;
        return val;
    }
}

static void ide_write_data_word(ide_t *ide, uint16_t value)
{
    ide_drive_t *d = ide_selected(ide);
    if (d->command != 0x30 || !d->transfer_write || !(d->status & 0x08))
        return;
    d->transfer_buf[d->transfer_pos * 2 + 0] = (uint8_t)(value & 0xFFu);
    d->transfer_buf[d->transfer_pos * 2 + 1] = (uint8_t)((value >> 8) & 0xFFu);
    d->transfer_pos++;
    if (d->transfer_pos == 256) {
        if (ide_write_sector_lba(d, d->transfer_lba, d->transfer_buf) != 0) {
            d->status = 0x41;
            return;
        }
        d->transfer_rem--;
        if (d->transfer_rem > 0) {
            d->transfer_lba++;
            d->transfer_pos = 0;
        } else {
            d->status = 0x40;
        }
    }
}

/* ---- C-Bus SASI controller (ports 0080h / 0082h, DMAC ch.0) ---- */
enum {
    SASI_PHASE_FREE = 0,
    SASI_PHASE_COMMAND,
    SASI_PHASE_DATA_IN,
    SASI_PHASE_DATA_OUT,
    SASI_PHASE_STATUS,
    SASI_PHASE_MSG_IN
};

typedef struct {
    int present;
    int phase;
    uint8_t out_byte;
    uint8_t ctrl;
    uint8_t cmd[10];
    uint32_t cmd_pos;
    uint32_t cmd_len;
    uint8_t *buf;
    uint32_t buf_cap;
    uint32_t buf_pos;
    uint32_t buf_len;
    uint8_t status_byte;
    uint8_t msg_byte;
    uint8_t sense_key;
    int irq_pending;
    uint32_t xfer_lba;
    uint32_t xfer_count;
    FILE *img_fp;
    char *img_path;
    uint8_t *img_cache;
    uint32_t img_data_off;
    uint32_t img_total_lbas;
    uint16_t cylinders;
    uint8_t heads;
    uint8_t sectors;
    uint16_t sector_size;
    uint64_t writes;
} sasi_t;

static void sasi_close_image(sasi_t *s)
{
    if (s->img_fp) {
        fclose(s->img_fp);
        s->img_fp = NULL;
    }
    free(s->img_path);
    s->img_path = NULL;
    free(s->img_cache);
    s->img_cache = NULL;
    free(s->buf);
    s->buf = NULL;
    s->buf_cap = 0;
    s->buf_pos = 0;
    s->buf_len = 0;
    s->img_data_off = 0;
    s->img_total_lbas = 0;
    s->cylinders = 0;
    s->heads = 0;
    s->sectors = 0;
    s->sector_size = 256;
    s->present = 0;
}

static void sasi_init(sasi_t *s, int present)
{
    sasi_close_image(s);
    memset(s, 0, sizeof(*s));
    s->present = present;
    s->phase = SASI_PHASE_FREE;
    s->sector_size = 256;
}

static int sasi_ensure_buf(sasi_t *s, uint32_t need)
{
    uint8_t *nb;
    if (need <= s->buf_cap)
        return 0;
    nb = realloc(s->buf, need);
    if (!nb)
        return -1;
    s->buf = nb;
    s->buf_cap = need;
    return 0;
}

static int sasi_read_sector_lba(sasi_t *s, uint32_t lba, uint8_t *out)
{
    uint32_t bps = s->sector_size;
    if (!s->present || lba >= s->img_total_lbas)
        return -1;
    if (s->img_cache) {
        memcpy(out, s->img_cache + (size_t)lba * bps, bps);
        return 0;
    }
    if (s->img_fp) {
        long off = (long)s->img_data_off + (long)lba * (long)bps;
        if (fseek(s->img_fp, off, SEEK_SET) == 0 &&
            fread(out, 1, bps, s->img_fp) == bps)
            return 0;
    }
    return -1;
}

static int sasi_write_sector_lba(sasi_t *s, uint32_t lba, const uint8_t *in)
{
    s->writes++;
    uint32_t bps = s->sector_size;
    if (!s->present || lba >= s->img_total_lbas)
        return -1;
    if (s->img_fp) {
        long off = (long)s->img_data_off + (long)lba * (long)bps;
        if (fseek(s->img_fp, off, SEEK_SET) != 0 ||
            fwrite(in, 1, bps, s->img_fp) != bps || fflush(s->img_fp) != 0)
            return -1;
    }
    if (s->img_cache)
        memcpy(s->img_cache + (size_t)lba * bps, in, bps);
    return 0;
}

static void sasi_finish_data_out(sasi_t *s)
{
    uint32_t i;
    int err = 0;
    for (i = 0; i < s->xfer_count; i++) {
        if (sasi_write_sector_lba(s, s->xfer_lba + i,
                                  s->buf + (size_t)i * s->sector_size) != 0) {
            err = 1;
            break;
        }
    }
    s->status_byte = err ? 0x02 : 0x00;
    s->sense_key = err ? 0x21 : 0x00;
    s->msg_byte = 0x00;
    s->phase = SASI_PHASE_STATUS;
    if (s->ctrl & 0x02u)
        s->irq_pending = 1;
}

static void sasi_exec_cmd(sasi_t *s)
{
    uint8_t op = s->cmd[0];
    uint32_t lba = ((uint32_t)(s->cmd[1] & 0x1Fu) << 16) |
                   ((uint32_t)s->cmd[2] << 8) | s->cmd[3];
    uint32_t count = s->cmd[4] ? s->cmd[4] : 256u;
    uint32_t bps = s->sector_size ? s->sector_size : 256u;
    uint32_t i;

    s->status_byte = 0x00;
    s->msg_byte = 0x00;
    s->buf_pos = 0;
    s->buf_len = 0;

    switch (op) {
    case 0x00: /* TEST UNIT READY */
    case 0x01: /* REZERO UNIT */
        s->sense_key = 0x00;
        s->phase = SASI_PHASE_STATUS;
        break;
    case 0x03: /* REQUEST SENSE */
        if (sasi_ensure_buf(s, 4) != 0) {
            s->status_byte = 0x02;
            s->phase = SASI_PHASE_STATUS;
            break;
        }
        s->buf[0] = s->sense_key;
        s->buf[1] = 0;
        s->buf[2] = 0;
        s->buf[3] = 0;
        s->buf_len = 4;
        s->phase = SASI_PHASE_DATA_IN;
        break;
    case 0x06: /* FORMAT TRACK */
    case 0x04: { /* FORMAT UNIT */
        uint32_t spt = s->sectors ? s->sectors : 33u;
        uint32_t first = (lba / spt) * spt;
        if (lba >= s->img_total_lbas || sasi_ensure_buf(s, bps) != 0) {
            s->status_byte = 0x02;
            s->sense_key = 0x21;
        } else {
            memset(s->buf, 0xE5, bps);
            for (i = 0; i < spt; i++) {
                if (sasi_write_sector_lba(s, first + i, s->buf) != 0) {
                    s->status_byte = 0x02;
                    s->sense_key = 0x21;
                    break;
                }
            }
        }
        s->phase = SASI_PHASE_STATUS;
        break;
    }
    case 0x08: { /* READ(6) */
        uint32_t bytes = count * bps;
        if (lba + count > s->img_total_lbas || sasi_ensure_buf(s, bytes) != 0) {
            s->status_byte = 0x02;
            s->sense_key = 0x21;
            s->phase = SASI_PHASE_STATUS;
            break;
        }
        for (i = 0; i < count; i++) {
            if (sasi_read_sector_lba(s, lba + i, s->buf + (size_t)i * bps) != 0) {
                s->status_byte = 0x02;
                s->sense_key = 0x11;
                s->phase = SASI_PHASE_STATUS;
                return;
            }
        }
        s->buf_len = bytes;
        s->phase = SASI_PHASE_DATA_IN;
        break;
    }
    case 0x0A: { /* WRITE(6) */
        uint32_t bytes = count * bps;
        if (lba + count > s->img_total_lbas || sasi_ensure_buf(s, bytes) != 0) {
            s->status_byte = 0x02;
            s->sense_key = 0x21;
            s->phase = SASI_PHASE_STATUS;
            break;
        }
        s->xfer_lba = lba;
        s->xfer_count = count;
        s->buf_len = bytes;
        s->phase = SASI_PHASE_DATA_OUT;
        break;
    }
    case 0x0B: /* SEEK(6) */
        if (lba >= s->img_total_lbas) {
            s->status_byte = 0x02;
            s->sense_key = 0x21;
        }
        s->phase = SASI_PHASE_STATUS;
        break;
    case 0x25: { /* READ CAPACITY(10) */
        uint32_t last = s->img_total_lbas ? s->img_total_lbas - 1u : 0u;
        if (sasi_ensure_buf(s, 8) != 0) {
            s->status_byte = 0x02;
            s->phase = SASI_PHASE_STATUS;
            break;
        }
        s->buf[0] = (uint8_t)(last >> 24);
        s->buf[1] = (uint8_t)(last >> 16);
        s->buf[2] = (uint8_t)(last >> 8);
        s->buf[3] = (uint8_t)last;
        s->buf[4] = (uint8_t)(bps >> 24);
        s->buf[5] = (uint8_t)(bps >> 16);
        s->buf[6] = (uint8_t)(bps >> 8);
        s->buf[7] = (uint8_t)bps;
        s->buf_len = 8;
        s->phase = SASI_PHASE_DATA_IN;
        break;
    }
    case 0xC2: /* PC-98 SASI geometry query */
        if (sasi_ensure_buf(s, 8) != 0) {
            s->status_byte = 0x02;
            s->phase = SASI_PHASE_STATUS;
            break;
        }
        s->buf[0] = (uint8_t)(s->cylinders & 0xFFu);
        s->buf[1] = (uint8_t)(s->cylinders >> 8);
        s->buf[2] = s->heads;
        s->buf[3] = s->sectors;
        s->buf[4] = (uint8_t)(bps & 0xFFu);
        s->buf[5] = (uint8_t)(bps >> 8);
        s->buf[6] = 0;
        s->buf[7] = 0;
        s->buf_len = 8;
        s->phase = SASI_PHASE_DATA_IN;
        break;
    default:
        s->status_byte = 0x02;
        s->sense_key = 0x20;
        s->phase = SASI_PHASE_STATUS;
        break;
    }
    if (s->phase == SASI_PHASE_STATUS && (s->ctrl & 0x02u))
        s->irq_pending = 1;
}

static uint8_t sasi_read_status(const sasi_t *s)
{
    uint8_t st = 0;
    switch (s->phase) {
    case SASI_PHASE_COMMAND:  st = 0x94u; break; /* REQ | C/D | BSY */
    case SASI_PHASE_DATA_IN:  st = 0xA4u; break; /* REQ | I/O | BSY */
    case SASI_PHASE_DATA_OUT: st = 0x84u; break; /* REQ | BSY */
    case SASI_PHASE_STATUS:   st = 0xB4u; break; /* REQ | I/O | C/D | BSY */
    case SASI_PHASE_MSG_IN:   st = 0xBCu; break; /* REQ | I/O | C/D | MSG | BSY */
    default:                  st = 0x00u; break;
    }
    if (s->irq_pending)
        st |= 0x02u;
    return st;
}

static uint8_t sasi_read_data(sasi_t *s)
{
    if (s->phase == SASI_PHASE_DATA_IN) {
        uint8_t v = (s->buf && s->buf_pos < s->buf_len)
                        ? s->buf[s->buf_pos++] : 0xFFu;
        if (s->buf_pos >= s->buf_len) {
            s->phase = SASI_PHASE_STATUS;
            if (s->ctrl & 0x02u)
                s->irq_pending = 1;
        }
        return v;
    }
    if (s->phase == SASI_PHASE_STATUS) {
        s->irq_pending = 0;
        s->phase = SASI_PHASE_MSG_IN;
        return s->status_byte;
    }
    if (s->phase == SASI_PHASE_MSG_IN) {
        s->phase = SASI_PHASE_FREE;
        return s->msg_byte;
    }
    return 0xFFu;
}

static void sasi_write_data(sasi_t *s, uint8_t val)
{
    s->out_byte = val;
    if (s->phase == SASI_PHASE_COMMAND) {
        if (s->cmd_pos == 0)
            s->cmd_len = ((val & 0xE0u) == 0x20u) ? 10u : 6u;
        if (s->cmd_pos < sizeof(s->cmd))
            s->cmd[s->cmd_pos++] = val;
        if (s->cmd_pos >= s->cmd_len)
            sasi_exec_cmd(s);
    } else if (s->phase == SASI_PHASE_DATA_OUT) {
        if (s->buf && s->buf_pos < s->buf_len)
            s->buf[s->buf_pos++] = val;
        if (s->buf_pos >= s->buf_len)
            sasi_finish_data_out(s);
    }
}

static void sasi_write_ctrl(sasi_t *s, dmac_t *dma, uc_engine *uc, uint8_t val)
{
    s->ctrl = val;
    if (val & 0x08u) { /* RST */
        s->phase = SASI_PHASE_FREE;
        s->cmd_pos = 0;
        s->buf_pos = 0;
        s->buf_len = 0;
        s->irq_pending = 0;
        return;
    }
    if (val & 0x20u) { /* SEL */
        if (s->present && (s->out_byte & 0x01u)) {
            s->phase = SASI_PHASE_COMMAND;
            s->cmd_pos = 0;
            s->cmd_len = 6;
            s->irq_pending = 0;
        } else {
            s->phase = SASI_PHASE_FREE;
        }
        return;
    }
    if ((val & 0x01u) && s->buf && s->buf_len > 0) { /* DMAE */
        if (s->phase == SASI_PHASE_DATA_IN) {
            dmac_phase(dma, uc, 0, s->buf_len, s->buf, NULL);
            s->buf_pos = s->buf_len;
            s->phase = SASI_PHASE_STATUS;
            if (s->ctrl & 0x02u)
                s->irq_pending = 1;
        } else if (s->phase == SASI_PHASE_DATA_OUT) {
            dmac_phase(dma, uc, 0, s->buf_len, NULL, s->buf);
            s->buf_pos = s->buf_len;
            sasi_finish_data_out(s);
        }
    }
}

/* ---- PP1284 stub -------------------------------------------- */
typedef struct {
    int present;
    uint8_t data;
    uint8_t control;
    uint8_t mode;
    uint8_t r14b;
    uint8_t r14d;
    uint8_t r14e;
    uint8_t ack;
} pp1284_t;

static void pp1284_init(pp1284_t *p, int present)
{
    memset(p, 0, sizeof(*p));
    p->present = present;
    p->data = 0xFF;
    p->r14b = 0xFF;
    p->r14e = 0x01;
    p->ack = 1;
}

static uint8_t pp1284_read(pp1284_t *p, uint32_t port)
{
    if (!p->present)
        return 0xFF;
    switch (port) {
    case 0x140: return p->data;
    case 0x141: {
        uint8_t val = 0x80u | 0x08u;
        if (p->ack) val |= 0x40u;
        if (p->control & 0x08u) val |= 0x10u;
        p->ack = 1;
        return val;
    }
    case 0x142: return p->control;
    case 0x149: return p->mode;
    case 0x14B: return p->r14b;
    case 0x14C: return 0xFF;
    case 0x14D: return p->r14d;
    case 0x14E: return p->r14e;
    default: return 0xFF;
    }
}

static void pp1284_write(pp1284_t *p, uint32_t port, uint8_t val)
{
    if (!p->present)
        return;
    switch (port) {
    case 0x140: p->data = val; break;
    case 0x142:
        if (!(p->control & 0x01u) && (val & 0x01u))
            p->ack = 0;
        p->control = val;
        break;
    case 0x149: p->mode = val; break;
    case 0x14B: p->r14b = val; break;
    case 0x14D: p->r14d = val; break;
    case 0x14E: p->r14e = (uint8_t)((val & 0xFCu) | (p->r14e & 0x03u)); break;
    default: break;
    }
}

/* ---- Main machine struct ------------------------------------ */
typedef struct debug_slot debug_slot_t;
#define DEBUG_CAP 4096u
struct pc98_machine {
    uint32_t blocks[DEBUG_CAP], block_head, block_len;
    debug_slot_t *slots[9];
    uint64_t disk_epoch;
    uc_engine *uc;
    int owns_uc;
    pc98_config_t cfg;
    void *gfx;

    uint8_t *low_buf;
    uint8_t *ext_buf;
    uint8_t *hole_buf;
    uint8_t *rom_opt_buf;
    uint8_t *rom_sasi_buf;
    uint8_t *rom_bank_buf;     /* E8000-FFFFF banked ROM */
    uc_hook h_rom_wp;
    uc_hook h_sasi_rom_wp;
    int a20_open;
    int a20_alias_mapped;
    int ext_low_mapped;
    uint32_t *hole_pages;
    size_t n_hole_pages;
    size_t cap_hole_pages;

    uint8_t banks[N_BANKS][BANK_SIZE];
    int window;

    uint8_t *font;
    uint32_t font_len;
    uint8_t gaiji[GAIJI_SIZE];
    uint16_t cg_code;
    uint8_t cg_line;
    uint8_t cg_right;
    uint8_t kcg_dot;
    uint8_t mode1[8];

    pc98_opna_t *opna;
    int opna_irq_level, opna_irq_pending, opna_slave_isr, opna_master_isr;
    int fdc_slave_isr, fdc_master_isr;

    /* PIC & PIT */
    pc98_pic_state_t pic[2]; /* 0 = master (02h), 1 = slave (0Ah) */
    uint8_t pic_read_isr[2]; /* OCW3 read select: 0 = IRR, 1 = ISR */
    uint64_t timer_ticks;
    uint32_t pit_divisor;
    uint8_t pit_access;
    int pit_has_latch;
    uint8_t pit_latch;
    uint64_t pit_elapsed;
    uint64_t pit_last_ns;
    /* PIT channel 1 (port 73h) drives the programmable beeper; port C
     * bit 3 of the system PPI (37h/35h) is the active-low gate. */
    uint32_t pit1_divisor;
    uint8_t pit1_access;
    uint8_t pit1_ctrl;
    uint8_t pit1_latch;
    uint8_t pit1_wr_lo;
    uint32_t beep_phase;
    uint8_t beep_gate;
    uint8_t beep_ev_gate;
    uint32_t beep_ev_divisor;
    uint64_t beep_mix_ns;
    struct {
        uint64_t time_ns;
        uint32_t divisor;
        uint8_t gate;
    } beep_events[1024];
    uint32_t beep_ev_head;
    uint32_t beep_ev_tail;
    uint8_t sys_clk_501;
    int irq0_in_service;
    int irq0_pending;
    int timer_suspend;

    /* PC-98 bus mouse: uPD8255 PPI at 7FD9h-7FDFh, IRQ13 (C-bus INT6),
     * vector 15h, 120Hz default (BFDBh bits 1:0 select 120/60/30/15). */
    uint8_t mouse_porta, mouse_portb, mouse_portc, mouse_mode;
    uint8_t mouse_timing;
    atomic_int mouse_x, mouse_y;
    int32_t mouse_latch_x, mouse_latch_y;
    atomic_uchar mouse_buttons;
    int mouse_limit;
    uint64_t mouse_irq_acc;
    uint64_t mouse_last_ns;
    int mouse_irq_pending;
    atomic_int mouse_irq_rate_cap;
    int32_t mouse_sync_rx;
    int32_t mouse_sync_ry;
    int32_t mouse_sub_x;
    int32_t mouse_sub_y;
    int mouse_slave_isr, mouse_master_isr;

    /* Body / software DIP switches (active-low: 0=ON, 1=OFF).
     * NP21W defaults: SW1=3Eh, SW2=73h, SW3=7Bh. */
    uint8_t dipsw[3];
    /* MPU-401 MIDI interface (PC-98 ports E0D0h data / E0D2h stat+cmd) */
    atomic_int mpu_enabled;
    int mpu_uart;
    int mpu_cmd_pending;
    int mpu_data_expect;
    int mpu_wtsd_active;
    int mpu_wtsd_len;
    int mpu_wtsd_pos;
    int mpu_wtsd_sysex;
    uint8_t mpu_timebase;
    uint8_t mpu_tempo;
    uint8_t mpu_cth_rate;
    int mpu_cth_enabled;
    uint64_t mpu_cth_acc;
    uint64_t mpu_last_ns;
    int mpu_irq_pending;
    int mpu_irq_in_service;
    uint8_t mpu_rx_q[64];
    uint32_t mpu_rx_head, mpu_rx_tail, mpu_rx_len;
    uint8_t mpu_tx_q[4096];
    atomic_uint mpu_tx_head, mpu_tx_tail;
    /* Sound Blaster 16 (PC-98 CT2720: 20D2h..2FD2h + SB16 MPU-401 80D2h/81D2h) */
    pc98_sb16_t *sb16;
    atomic_int sb16_enabled;
    int sb16_irq_in_service;
    int sb16_irq_is_slave;
    uint8_t sb16_irq_ir;
    uint8_t swdip_ctrl;

    /* Calendar */
    uint8_t cal_mode;
    uint8_t cal_port;
    uint8_t cal_cmd;
    uint64_t cal_out;
    uint64_t cal_shift;
    int cal_shift_count;
    uint8_t cal_cmd_shift;
    uint8_t cal_pinned;
    uint8_t cal_time[7];

    /* GDC VSYNC */
    uint64_t vsync_frame;
    uint64_t vsync_pulse_end_ns;
    int vsync_pulse_seen;
    int vsync_armed, vsync_pending, irq2_in_service;

    /* Keyboard / COM1 / Printer */
    uint8_t *kbd_rx;
    uint32_t kbd_head, kbd_len, kbd_cap;
    uint8_t kbd_cmd_wait;
    uint8_t kbd_repeat_cfg;
    uint8_t kbd_leds;
    uint8_t kbd_8251_cmd;
    uint8_t *com_rx;
    uint32_t com_head, com_len, com_cap;
    uint8_t *prt_data;
    uint32_t prt_len, prt_cap;
    int prt_ready;

    /* Devices */
    dmac_t dmac;
    fdc_t fdc;
    cmt_t cmt;
    ide_t ide;
    sasi_t sasi;
    pp1284_t pp1284;

    /* Stop control */
    uint32_t *stop_addrs;
    uint32_t n_stop_addrs;
    int stop_on_magic;
    uint32_t magic_phys;
    int was_stopped;
    uint32_t stopped_addr;
    int stopped_magic;
    uint8_t sys_port_c;
    int soft_reset_pending;
    int pm_ss_fixup;
    uint16_t pm_ss0;
    int in_hw_irq;
    int clear_old_excp;
    int rep_fixup;
    int dos_idle_yield;
    uc_context *excp_ctx;
    uint64_t diag_fixups;
    uint64_t diag_irq0;
    uint64_t diag_irq1;
    uint64_t diag_clear_excp;

    /* Port log */
    pc98_port_log_entry_t *port_log;
    uint32_t port_log_len;
    uint32_t port_log_cap;

    /* External callbacks */
    pc98_port_in_cb ext_in_cb;
    pc98_port_out_cb ext_out_cb;
    void *ext_cb_ud;

    /* Unicorn hooks */
    uc_hook h_mem_invalid;
    uc_hook h_intr;
    uc_hook h_in;
    uc_hook h_out;
    uc_hook h_rep_block;
    uc_hook h_code;
    int code_hook_armed;

    /* GUI Back Console & Debugger (#43) */
    pc98_access_counters_t counters;
    pc98_stop_info_t last_stop;
    uint8_t io_rw[256];
    uint8_t io_last[256];
    int serial_dump_enabled;
    pc98_serial_event_t *serial_ring;
    uint32_t serial_head, serial_len, serial_cap;
    uint32_t *bp_addrs;
    uc_hook *bp_hooks;
    uint32_t n_bps, cap_bps;
    struct {
        int id;
        uint16_t port_start;
        uint16_t port_end;
        uint8_t dir_mask;
        uint16_t value;
        uint16_t value_mask;
    } *io_bps;
    uint32_t n_io_bps, cap_io_bps;
    int next_io_bp_id;

    /* Memory write watchpoints & trace/INT ring buffers (#59) */
    struct {
        int id;
        uint32_t start;
        uint32_t end;
        uc_hook hook;
    } *wps;
    uint32_t n_wps, cap_wps;
    int next_wp_id;
    pc98_wp_hit_t last_wp_hit;
    uc_hook h_trace;
    int trace_enabled;
    pc98_debug_event_t *history;
    uint64_t history_seq;
    unsigned history_len;
    uc_hook debug_code, debug_write;
    int debug_disk_trap, debug_suspended;
    int trace_stop_cs;
    int trace_stop_ip;
    int trace_stop_sp;
    pc98_trace_entry_t *trace_ring;
    uint32_t trace_head, trace_len;
    pc98_int_log_entry_t *int_ring;
    uint32_t int_head, int_len;

    /* Native C CPU worker thread & lock-free render snapshot (#142) */
    pthread_mutex_t emu_lock;
    pthread_mutex_t render_lock;
    pthread_mutex_t beep_lock;
    pthread_cond_t worker_cond;
    pthread_t worker_thread;
    int worker_started;
    atomic_int worker_running;
    atomic_int worker_exit;
    int worker_stop_pending;
    pc98_stop_info_t worker_stop_info;
    uint64_t worker_ips_limit;
    atomic_int emu_waiters;
    atomic_int emu_contended;
    int worker_in_slice;
    int fdc_spin_yield;
    void *gfx_snap;
    uint8_t *tvram_snap;
    uint8_t bda_snap[16];
    uint8_t tgdc_cmd;
    uint8_t tgdc_param_cnt;
    uint32_t tgdc_cur_addr;
    uint8_t tgdc_fifo[5];
    uint8_t tgdc_fifo_pos;
    uint8_t tgdc_fifo_len;
    uint8_t ggdc_cmd;
    uint8_t ggdc_param_cnt;
};

struct debug_slot {
    pc98_snapshot_t *base;
    uc_context *cpu;
    void *gfx, *ext, *audio;
    int opna_irq_level, opna_irq_pending, opna_slave_isr, opna_master_isr;
    uint8_t *keys;
    uint32_t key_count;
    fdc_t fdc;
    uint8_t *media[4];
    uint64_t disk_epoch;
    ide_t ide;
    uint64_t captured_ns;
    /* Pointer-free spans of inline device state. Do not extend across
     * buffers, host handles, locks or the native worker control fields. */
    uint8_t timers[offsetof(pc98_machine_t, kbd_rx) - offsetof(pc98_machine_t, fdc_slave_isr)];
    uint8_t keyboard[offsetof(pc98_machine_t, com_rx) - offsetof(pc98_machine_t, kbd_cmd_wait)];
    uint8_t control[offsetof(pc98_machine_t, excp_ctx) - offsetof(pc98_machine_t, sys_port_c)];
    uint8_t display[offsetof(pc98_machine_t, ggdc_param_cnt) + sizeof(uint8_t)
                    - offsetof(pc98_machine_t, tgdc_cmd)];
    pp1284_t pp;
    int prt_ready, fdc_spin_yield;
    uint32_t com_len, prt_len;
    uint8_t *com, *printer;
    cmt_t tape;
    sasi_t sasi;
};

static void debug_free(debug_slot_t *s)
{
    if (!s) return;
    pc98_snapshot_free(s->base);
    if (s->cpu) uc_context_free(s->cpu);
    opna_debug_free(s->audio);
    free(s->gfx);
    free(s->ext);
    free(s->keys);
    free(s->com);
    free(s->printer);
    free(s->tape.stream);
    free(s->tape.tx);
    free(s->tape.latches);
    free(s->sasi.buf);
    free(s->fdc.data_in);
    free(s->fdc.data_out);
    for (int i = 0; i < 4; i++) free(s->media[i]);
    free(s);
}

_Static_assert(sizeof(pc98_debug_event_t) == 64, "debug ABI");

static void debug_record(pc98_machine_t *m, unsigned kind, uint32_t addr,
                         uint32_t val, uint32_t size, uint32_t aux)
{
    if (m->debug_suspended) return;
    if (!m->history) {
        m->history = calloc(DEBUG_CAP, sizeof(*m->history));
        if (!m->history)
            return;
    }
    pc98_debug_event_t *e = &m->history[m->history_seq % DEBUG_CAP];
    e->seq = ++m->history_seq;
    e->ticks = m->timer_ticks;
    e->kind = kind;
    e->address = addr;
    e->value = val;
    e->size = size;
    e->aux = aux;
    if (kind == DBG_IN || kind == DBG_OUT) {
        memset(&e->regs, 0, sizeof(e->regs));
        uc_reg_read(m->uc, UC_X86_REG_CS, &e->regs.cs);
        uc_reg_read(m->uc, UC_X86_REG_IP, &e->regs.ip);
    } else {
        pc98_get_regs(m, &e->regs);
    }
    if (m->history_len < DEBUG_CAP)
        m->history_len++;
}

static void debug_code_cb(uc_engine *uc, uint64_t addr, uint32_t size, void *data)
{
    uint64_t bytes = 0;
    if (size && size <= 15)
        uc_mem_read(uc, addr, &bytes, size < 8 ? size : 8);
    debug_record(data, DBG_CODE, addr, (uint32_t)bytes, size, bytes >> 32);
}

static void debug_memory_cb(uc_engine *uc, uc_mem_type type, uint64_t addr,
                           int size, int64_t val, void *data)
{
    (void)uc;
    if (type == UC_MEM_READ)
        debug_record(data, DBG_READ, addr, 0, size, 0);
    else
        debug_record(data, DBG_WRITE, addr, (uint32_t)val, size, 0);
}

int pc98_debug_config(pc98_machine_t *m, int detail, int clear)
{
    if (!m) return -1;
    int gap = m->debug_suspended || (detail == 1 && !m->debug_code);
    if (detail == 1 && !m->debug_code) {
        if (uc_hook_add(m->uc, &m->debug_code, UC_HOOK_CODE,
                        (void *)debug_code_cb, m, 1, 0) != UC_ERR_OK)
            return -1;
        if (uc_hook_add(m->uc, &m->debug_write, UC_HOOK_MEM_WRITE | UC_HOOK_MEM_READ,
                        (void *)debug_memory_cb, m, 1, 0) != UC_ERR_OK) {
            uc_hook_del(m->uc, m->debug_code);
            m->debug_code = 0;
            return -1;
        }
        uc_ctl_flush_tb(m->uc);
    } else if (detail <= 0 && m->debug_code) {
        uc_hook_del(m->uc, m->debug_code);
        uc_hook_del(m->uc, m->debug_write);
        m->debug_code = m->debug_write = 0;
        uc_ctl_flush_tb(m->uc);
    }
    m->debug_suspended = detail < 0;
    if (clear) m->history_len = m->block_len = 0;
    else if (gap && m->history_len && !m->debug_suspended)
        debug_record(m, DBG_GAP, 0, 0, 0, 0);
    return 0;
}

void pc98_debug_trap(pc98_machine_t *m, int disk)
{
    if (!m) return;
    m->debug_disk_trap = disk > 0;
    if (disk >= 0) memset(&m->last_stop, 0, sizeof(m->last_stop));
}

int pc98_debug_blocks(pc98_machine_t *m, uint32_t *out, unsigned cap)
{
    if (!m || !out) return -1;
    if (cap > m->block_len) cap = m->block_len;
    for (unsigned i = 0; i < cap; i++)
        out[i] = m->blocks[(m->block_head - cap + i) % DEBUG_CAP];
    return (int)cap;
}

int pc98_debug_read(pc98_machine_t *m, pc98_debug_event_t *out, unsigned cap)
{
    if (!m || !out) return -1;
    if (cap > m->history_len) cap = m->history_len;
    for (unsigned i = 0; i < cap; i++)
        out[i] = m->history[(m->history_seq - cap + i) % DEBUG_CAP];
    return (int)cap;
}

static void record_port(pc98_machine_t *m, int is_out, uint16_t port,
                        uint16_t val)
{
    if (!m->cfg.log_ports)
        return;
    if (m->port_log_len == m->port_log_cap) {
        uint32_t ncap = m->port_log_cap ? m->port_log_cap * 2 : 256;
        pc98_port_log_entry_t *p = realloc(m->port_log, ncap * sizeof(*p));
        if (!p)
            return;
        m->port_log = p;
        m->port_log_cap = ncap;
    }
    m->port_log[m->port_log_len].port = port;
    m->port_log[m->port_log_len].value = val;
    m->port_log[m->port_log_len].is_out = (uint8_t)is_out;
    m->port_log[m->port_log_len].pad = 0;
    m->port_log_len++;
}

static void record_serial_event(pc98_machine_t *m, uint8_t b, int is_tx)
{
    uint32_t tail;
    if (!m->serial_dump_enabled)
        return;
    if (!m->serial_ring) {
        m->serial_cap = 4096u;
        m->serial_ring = calloc(m->serial_cap, sizeof(*m->serial_ring));
        if (!m->serial_ring) {
            m->serial_cap = 0;
            return;
        }
    }
    if (m->serial_len == m->serial_cap) {
        m->serial_head = (m->serial_head + 1u) % m->serial_cap;
        m->serial_len--;
    }
    tail = (m->serial_head + m->serial_len) % m->serial_cap;
    m->serial_ring[tail].ticks = m->timer_ticks;
    m->serial_ring[tail].byte = b;
    m->serial_ring[tail].is_tx = (uint8_t)(is_tx ? 1 : 0);
    m->serial_len++;
}

static void count_port_activity(pc98_machine_t *m, uint32_t port, uint32_t val,
                                int is_out)
{
    if (port < 256u) {
        m->io_rw[port] |= (uint8_t)(is_out ? 2u : 1u);
        m->io_last[port] = (uint8_t)(val & 0xFFu);
    }
    if (port == 0x30) {
        if (is_out) {
            m->counters.com_tx++;
            record_serial_event(m, (uint8_t)(val & 0xFFu), 1);
        } else {
            m->counters.com_rx++;
            record_serial_event(m, (uint8_t)(val & 0xFFu), 0);
        }
    } else if (port == 0x90 || port == 0x92 || port == 0x94) {
        if ((m->fdc.last_unit & 3u) == 1u)
            m->counters.fdd2++;
        else
            m->counters.fdd1++;
    } else if ((port >= 0x640 && port <= 0x64E && (port & 1u) == 0) ||
               port == 0x430 || port == 0x432 ||
               port == 0x80 || port == 0x82) {
        m->counters.hdd++;
    } else if (port == 0x91 || port == 0x93 || port == 0x95 || port == 0x97) {
        m->counters.cmt++;
    } else if (port == 0x41 || port == 0x43) {
        m->counters.kbd++;
    } else if (port >= 0x188 && port <= 0x18E && (port & 1u) == 0) {
        m->counters.fm_opna++;
    }
}

static void check_io_bp(pc98_machine_t *m, uint32_t port, uint32_t val,
                        int is_out)
{
    uint32_t i;
    uint8_t dir = is_out ? 2u : 1u;
    if (m->n_io_bps == 0 || !m->uc)
        return;
    for (i = 0; i < m->n_io_bps; i++) {
        if (port >= m->io_bps[i].port_start &&
            port <= m->io_bps[i].port_end &&
            (m->io_bps[i].dir_mask & dir) != 0 &&
            (m->io_bps[i].value_mask == 0 ||
             ((val & m->io_bps[i].value_mask) ==
              (m->io_bps[i].value & m->io_bps[i].value_mask)))) {
            uint16_t cs = 0, ip = 0;
            uc_reg_read(m->uc, UC_X86_REG_CS, &cs);
            uc_reg_read(m->uc, UC_X86_REG_IP, &ip);
            m->was_stopped = 1;
            m->stopped_addr = ((uint32_t)cs << 4) + ip;
            m->stopped_magic = 0;
            m->last_stop.reason = PC98_STOP_IO_BP;
            m->last_stop.phys_addr = m->stopped_addr;
            m->last_stop.port = (uint16_t)port;
            m->last_stop.value = (uint16_t)val;
            m->last_stop.is_out = (uint8_t)(is_out ? 1 : 0);
            uc_emu_stop(m->uc);
            return;
        }
    }
}

static bool cb_mem_invalid(uc_engine *uc, uc_mem_type type, uint64_t address,
                           int size, int64_t value, void *user_data)
{
    pc98_machine_t *m = user_data;
    uint32_t page;
    size_t i;
    (void)type; (void)size; (void)value;
    if (address < 0x100000ULL || address >= 0x10000000ULL)
        return false;
    page = (uint32_t)(address & ~0xFFFULL);
    for (i = 0; i < m->n_hole_pages; i++) {
        if (m->hole_pages[i] == page)
            return true;
    }
    if (uc_mem_map_ptr(uc, page, 0x1000, UC_PROT_ALL, m->hole_buf) != UC_ERR_OK)
        return false;
    if (m->n_hole_pages == m->cap_hole_pages) {
        size_t ncap = m->cap_hole_pages ? m->cap_hole_pages * 2 : 32;
        uint32_t *arr = realloc(m->hole_pages, ncap * sizeof(*arr));
        if (arr) {
            m->hole_pages = arr;
            m->cap_hole_pages = ncap;
        }
    }
    if (m->n_hole_pages < m->cap_hole_pages)
        m->hole_pages[m->n_hole_pages++] = page;
    return true;
}

static int x86_lin_to_phys(uc_engine *uc, uint32_t cr0, uint32_t cr3,
                           uint32_t lin, uint32_t *out_phys)
{
    uint32_t pd_addr, pde = 0, pt_addr, pte = 0;
    if (!(cr0 & 0x80000000u)) {
        *out_phys = lin;
        return 0;
    }
    pd_addr = (cr3 & 0xFFFFF000u) + ((lin >> 22) * 4u);
    if (uc_mem_read(uc, pd_addr, &pde, 4) != UC_ERR_OK || !(pde & 1u))
        return -1;
    if (pde & 0x80u) { /* 4 MiB page */
        *out_phys = (pde & 0xFFC00000u) | (lin & 0x003FFFFFu);
        return 0;
    }
    pt_addr = (pde & 0xFFFFF000u) + (((lin >> 12) & 0x3FFu) * 4u);
    if (uc_mem_read(uc, pt_addr, &pte, 4) != UC_ERR_OK || !(pte & 1u))
        return -1;
    *out_phys = (pte & 0xFFFFF000u) | (lin & 0xFFFu);
    return 0;
}

static int x86_mem_rw_lin(uc_engine *uc, uint32_t cr0, uint32_t cr3,
                          uint32_t lin, void *buf, uint32_t len, int is_write)
{
    uint8_t *p = (uint8_t *)buf;
    while (len > 0) {
        uint32_t phys = 0;
        uint32_t page_rem = 0x1000u - (lin & 0xFFFu);
        uint32_t chunk = len < page_rem ? len : page_rem;
        if (x86_lin_to_phys(uc, cr0, cr3, lin, &phys) != 0)
            return -1;
        if (is_write) {
            if (uc_mem_write(uc, phys, p, chunk) != UC_ERR_OK)
                return -1;
        } else {
            if (uc_mem_read(uc, phys, p, chunk) != UC_ERR_OK)
                return -1;
        }
        lin += chunk;
        p += chunk;
        len -= chunk;
    }
    return 0;
}

static int x86_read_desc_base(uc_engine *uc, uint32_t cr0, uint32_t cr3,
                              uint16_t sel, uint32_t *out_base)
{
    struct uc_x86_mmr dt;
    uint8_t desc[8];
    uint32_t idx = (uint32_t)(sel & ~7u);
    if (sel & 4u) {
        uc_reg_read(uc, UC_X86_REG_LDTR, &dt);
    } else {
        uc_reg_read(uc, UC_X86_REG_GDTR, &dt);
    }
    if (idx + 7u > dt.limit)
        return -1;
    if (x86_mem_rw_lin(uc, cr0, cr3, (uint32_t)dt.base + idx, desc, 8, 0) != 0)
        return -1;
    *out_base = (uint32_t)desc[2] | ((uint32_t)desc[3] << 8) |
                ((uint32_t)desc[4] << 16) | ((uint32_t)desc[7] << 24);
    return 0;
}

static uint64_t pc98_current_pc(pc98_machine_t *m)
{
    uint32_t eip = 0;
    uint16_t cs = 0;
    uc_reg_read(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_read(m->uc, UC_X86_REG_EIP, &eip);
    return ((uint64_t)cs << 4) + eip;
}

static uint64_t pc98_current_lin(pc98_machine_t *m)
{
    uint32_t cr0 = 0, cr3 = 0, eflags = 0, eip = 0, base = 0;
    uint16_t cs = 0;
    uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
    uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
    uc_reg_read(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_read(m->uc, UC_X86_REG_EIP, &eip);
    if (!(cr0 & 1u) || (eflags & 0x20000u))
        return ((uint64_t)cs << 4) + (eip & 0xFFFFu);
    uc_reg_read(m->uc, UC_X86_REG_CR3, &cr3);
    if (x86_read_desc_base(m->uc, cr0, cr3, cs, &base) == 0)
        return (uint64_t)base + eip;
    return (uint64_t)eip;
}

static void cb_intr_pm(pc98_machine_t *m, uc_engine *uc, uint32_t intno,
                       uint32_t cr0, uint32_t cr3, uint32_t eflags,
                       uint16_t cs, uint32_t eip, uint32_t error_code)
{
    struct uc_x86_mmr idtr;
    uint8_t gate[8];
    uint16_t sel, new_cpl, cur_cpl;
    uint32_t offset, ss_base = 0;
    uint8_t type_attr, gate_type;
    uint16_t ss = 0;
    uint32_t esp = 0;
    int has_err = (!m || !m->in_hw_irq) &&
                  (intno == 8u || intno == 10u || intno == 11u ||
                   intno == 12u || intno == 13u || intno == 14u ||
                   intno == 17u);

    uc_reg_read(uc, UC_X86_REG_IDTR, &idtr);
    if (intno * 8u + 7u > idtr.limit)
        return;
    if (x86_mem_rw_lin(uc, cr0, cr3, (uint32_t)idtr.base + intno * 8u,
                       gate, 8, 0) != 0)
        return;
    type_attr = gate[5];
    if (!(type_attr & 0x80u))
        return;
    gate_type = type_attr & 0x0Fu;
    if (gate_type != 0x0Eu && gate_type != 0x0Fu &&
        gate_type != 0x06u && gate_type != 0x07u)
        return;

    sel = (uint16_t)(gate[2] | ((uint16_t)gate[3] << 8));
    offset = (uint32_t)gate[0] | ((uint32_t)gate[1] << 8) |
             ((uint32_t)gate[6] << 16) | ((uint32_t)gate[7] << 24);
    new_cpl = sel & 3u;
    cur_cpl = (eflags & 0x20000u) ? 3u : (cs & 3u);

    uc_reg_read(uc, UC_X86_REG_SS, &ss);
    uc_reg_read(uc, UC_X86_REG_ESP, &esp);

    if ((eflags & 0x20000u) || new_cpl < cur_cpl) {
        struct uc_x86_mmr tr;
        uint16_t ss0 = 0;
        uint32_t esp0 = 0, tss_base = 0;
        uint8_t tss_buf[12];
        if (uc_reg_read(uc, UC_X86_REG_TR, &tr) != UC_ERR_OK)
            return;
        tss_base = (uint32_t)tr.base;
        if (x86_mem_rw_lin(uc, cr0, cr3, tss_base, tss_buf, 12, 0) != 0)
            return;
        esp0 = (uint32_t)tss_buf[4] | ((uint32_t)tss_buf[5] << 8) |
               ((uint32_t)tss_buf[6] << 16) | ((uint32_t)tss_buf[7] << 24);
        ss0 = (uint16_t)(tss_buf[8] | ((uint16_t)tss_buf[9] << 8));
        if (x86_read_desc_base(uc, cr0, cr3, ss0, &ss_base) != 0)
            return;

        if (eflags & 0x20000u) {
            uint16_t ds = 0, es = 0, fs = 0, gs = 0;
            uint32_t frame[9];
            uint16_t z = 0;
            uc_reg_read(uc, UC_X86_REG_DS, &ds);
            uc_reg_read(uc, UC_X86_REG_ES, &es);
            uc_reg_read(uc, UC_X86_REG_FS, &fs);
            uc_reg_read(uc, UC_X86_REG_GS, &gs);
            frame[0] = eip;
            frame[1] = cs;
            frame[2] = eflags;
            frame[3] = esp;
            frame[4] = ss;
            frame[5] = es;
            frame[6] = ds;
            frame[7] = fs;
            frame[8] = gs;
            esp0 -= 36u;
            x86_mem_rw_lin(uc, cr0, cr3, ss_base + esp0, frame, 36, 1);
            if (has_err) {
                uint32_t err0 = error_code;
                uint32_t esz = (gate_type == 0x0Eu || gate_type == 0x0Fu) ? 4u : 2u;
                esp0 -= esz;
                x86_mem_rw_lin(uc, cr0, cr3, ss_base + esp0, &err0, esz, 1);
            }
            uc_reg_write(uc, UC_X86_REG_DS, &z);
            uc_reg_write(uc, UC_X86_REG_ES, &z);
            uc_reg_write(uc, UC_X86_REG_FS, &z);
            uc_reg_write(uc, UC_X86_REG_GS, &z);
        } else {
            uint32_t frame[5];
            frame[0] = eip;
            frame[1] = cs;
            frame[2] = eflags;
            frame[3] = esp;
            frame[4] = ss;
            esp0 -= 20u;
            x86_mem_rw_lin(uc, cr0, cr3, ss_base + esp0, frame, 20, 1);
            if (has_err) {
                uint32_t err0 = error_code;
                uint32_t esz = (gate_type == 0x0Eu || gate_type == 0x0Fu) ? 4u : 2u;
                esp0 -= esz;
                x86_mem_rw_lin(uc, cr0, cr3, ss_base + esp0, &err0, esz, 1);
            }
        }
        uint32_t new_ef = eflags & ~0x00034100u; /* clear VM, RF, NT, TF */
        if (gate_type == 0x0Eu || gate_type == 0x06u)
            new_ef &= ~0x200u; /* clear IF */
        uc_reg_write(uc, UC_X86_REG_EFLAGS, &new_ef);
        uc_reg_write(uc, UC_X86_REG_SS, &ss0);
        uc_reg_write(uc, UC_X86_REG_ESP, &esp0);
        uc_reg_write(uc, UC_X86_REG_CS, &sel);
        uc_reg_write(uc, UC_X86_REG_EIP, &offset);
        if (m) {
            m->pm_ss_fixup = 1;
            m->pm_ss0 = ss0;
            uc_emu_stop(uc);
        }
        return;
    }

    if (x86_read_desc_base(uc, cr0, cr3, ss, &ss_base) != 0)
        return;
    if (gate_type == 0x0Eu || gate_type == 0x0Fu) {
        uint32_t frame[3];
        frame[0] = eip;
        frame[1] = cs;
        frame[2] = eflags;
        esp -= 12u;
        x86_mem_rw_lin(uc, cr0, cr3, ss_base + esp, frame, 12, 1);
        if (has_err) {
            uint32_t err0 = error_code;
            esp -= 4u;
            x86_mem_rw_lin(uc, cr0, cr3, ss_base + esp, &err0, 4u, 1);
        }
    } else {
        uint16_t frame16[3];
        frame16[0] = (uint16_t)(eip & 0xFFFFu);
        frame16[1] = cs;
        frame16[2] = (uint16_t)(eflags & 0xFFFFu);
        esp = (esp & ~0xFFFFu) | ((esp - 6u) & 0xFFFFu);
        x86_mem_rw_lin(uc, cr0, cr3, ss_base + (esp & 0xFFFFu), frame16, 6, 1);
        if (has_err) {
            uint16_t err0 = (uint16_t)error_code;
            esp = (esp & ~0xFFFFu) | ((esp - 2u) & 0xFFFFu);
            x86_mem_rw_lin(uc, cr0, cr3, ss_base + (esp & 0xFFFFu), &err0, 2u, 1);
        }
        offset &= 0xFFFFu;
    }
    {
        uint32_t new_ef = eflags & ~0x00014100u; /* clear RF, NT, TF */
        if (gate_type == 0x0Eu || gate_type == 0x06u)
            new_ef &= ~0x200u;
        uc_reg_write(uc, UC_X86_REG_EFLAGS, &new_ef);
    }
    uc_reg_write(uc, UC_X86_REG_ESP, &esp);
    uc_reg_write(uc, UC_X86_REG_CS, &sel);
    uc_reg_write(uc, UC_X86_REG_EIP, &offset);
}

/* Unicorn can report a V86 INT imm8 after advancing IP even when the
 * monitor's IDT disallows direct delivery. Fault at the INT instruction
 * so monitors such as EMM386 can dispatch it through the DOS IVT. */
static unsigned v86_int_fault(uc_engine *uc, uint32_t intno,
                              uint32_t cr0, uint32_t cr3, uint16_t cs,
                              uint16_t fault_ip)
{
    struct uc_x86_mmr idtr;
    uint8_t insn[2], attrs, type;
    uint32_t int_address = (uint32_t)cs * 16u + fault_ip;
    uint32_t gate_offset = intno * 8u;

    if (x86_mem_rw_lin(uc, cr0, cr3, int_address, insn, sizeof(insn), 0) != 0 ||
        insn[0] != 0xCDu || insn[1] != intno)
        return 0;

    uc_reg_read(uc, UC_X86_REG_IDTR, &idtr);
    if (gate_offset + 7u > idtr.limit)
        return 13u; /* #GP */
    if (x86_mem_rw_lin(uc, cr0, cr3, (uint32_t)idtr.base + gate_offset + 5u,
                       &attrs, 1, 0) != 0)
        return 0;

    type = attrs & 0x1Fu;
    if ((attrs & 0x60u) != 0x60u ||
        (type != 0x06u && type != 0x07u && type != 0x0Eu && type != 0x0Fu))
        return 13u; /* #GP */
    return (attrs & 0x80u) ? 0 : 11u; /* #NP */
}

static void cb_intr(uc_engine *uc, uint32_t intno, void *user_data)
{
    pc98_machine_t *m = user_data;
    uint32_t cr0 = 0, cr3 = 0, eflags = 0, eip = 0;
    uint16_t ss = 0, sp = 0, cs = 0, ip = 0, flags = 0;
    uint16_t ivt[2];
    uint8_t stk[6];
    uc_reg_read(uc, UC_X86_REG_CR0, &cr0);
    uc_reg_read(uc, UC_X86_REG_EFLAGS, &eflags);
    uc_reg_read(uc, UC_X86_REG_CS, &cs);
    uc_reg_read(uc, UC_X86_REG_EIP, &eip);

    if (m) debug_record(m, DBG_INT, intno, 0, 0, 0);
    if (m && m->trace_enabled && m->int_ring) {
        pc98_int_log_entry_t *e = &m->int_ring[m->int_head];
        e->ticks = m->timer_ticks;
        e->cs = cs;
        e->ip = (uint16_t)(eip & 0xFFFFu);
        uc_reg_read(uc, UC_X86_REG_AX, &e->ax);
        uc_reg_read(uc, UC_X86_REG_BX, &e->bx);
        uc_reg_read(uc, UC_X86_REG_CX, &e->cx);
        uc_reg_read(uc, UC_X86_REG_DX, &e->dx);
        {
            uint32_t cr2 = 0;
            uc_reg_read(uc, UC_X86_REG_CR2, &cr2);
            e->cr2 = cr2;
        }
        e->intno = (uint8_t)(intno & 0xFFu);
        m->int_head = (m->int_head + 1u) % 512u;
        if (m->int_len < 512u)
            m->int_len++;
    }

    if (m && !m->in_hw_irq && m->kbd_len == 0) {
        if (intno == 0x28u) {
            m->dos_idle_yield = 1;
            uc_emu_stop(uc);
        } else if (intno == 0x2Au) {
            uint16_t ax = 0;
            uc_reg_read(uc, UC_X86_REG_AX, &ax);
            if ((ax >> 8) == 0x84u) {
                m->dos_idle_yield = 1;
                uc_emu_stop(uc);
            }
        }
    }

    if (m && !m->in_hw_irq &&
        (intno == 0u || intno == 7u || (intno >= 10u && intno <= 14u) ||
         intno == 16u)) {
        /* Unicorn's UC_HOOK_INTR skips QEMU's do_interrupt_all(), leaving
         * env->old_exception set so a subsequent contributory exception or
         * #PF is mis-escalated to #DF (0x08). Clear it right after exit. */
        m->clear_old_excp = 1;
        uc_emu_stop(uc);
    }

    if (cr0 & 1u) {
        uc_reg_read(uc, UC_X86_REG_CR3, &cr3);
        if ((eflags & 0x20000u) && m && !m->in_hw_irq) {
            uint16_t fault_ip = (uint16_t)(eip - 2u);
            unsigned fault = v86_int_fault(uc, intno, cr0, cr3, cs, fault_ip);

            if (fault) {
                cb_intr_pm(m, uc, fault, cr0, cr3, eflags, cs, fault_ip,
                           (intno << 3) | 2u);
                return;
            }
        }
        cb_intr_pm(m, uc, intno, cr0, cr3, eflags, cs, eip, 0);
        return;
    }

    uc_reg_read(uc, UC_X86_REG_SS, &ss);
    uc_reg_read(uc, UC_X86_REG_SP, &sp);
    ip = (uint16_t)(eip & 0xFFFFu);
    flags = (uint16_t)(eflags & 0xFFFFu);

    sp = (uint16_t)(sp - 6);
    stk[0] = (uint8_t)(ip & 0xFF); stk[1] = (uint8_t)(ip >> 8);
    stk[2] = (uint8_t)(cs & 0xFF); stk[3] = (uint8_t)(cs >> 8);
    stk[4] = (uint8_t)(flags & 0xFF); stk[5] = (uint8_t)(flags >> 8);
    uc_mem_write(uc, (uint32_t)ss * 16u + sp, stk, 6);
    uc_reg_write(uc, UC_X86_REG_SP, &sp);
    eflags &= ~0x0300u;
    uc_reg_write(uc, UC_X86_REG_EFLAGS, &eflags);

    uc_mem_read(uc, 4u * intno, ivt, 4);
    uc_reg_write(uc, UC_X86_REG_IP, &ivt[0]);
    uc_reg_write(uc, UC_X86_REG_CS, &ivt[1]);
}

static void cb_code(uc_engine *uc, uint64_t address, uint32_t size,
                    void *user_data)
{
    pc98_machine_t *m = user_data;
    uint32_t i;
    (void)size;
    for (i = 0; i < m->n_stop_addrs; i++) {
        if ((uint32_t)address == m->stop_addrs[i]) {
            m->was_stopped = 1;
            m->stopped_addr = (uint32_t)address;
            m->stopped_magic = 0;
            uc_emu_stop(uc);
            return;
        }
    }
    if (m->stop_on_magic) {
        uint8_t magic[2] = {0, 0};
        uc_mem_read(uc, m->magic_phys, magic, 2);
        if (magic[0] == 0x0D && magic[1] == 0xD0) {
            m->was_stopped = 1;
            m->stopped_magic = 1;
            uc_emu_stop(uc);
        }
    }
}

static int rep_range_overlaps(uint32_t start, uint32_t end,
                              uint64_t target_start, uint64_t target_end)
{
    return (uint64_t)start < target_end && (uint64_t)end > target_start;
}

static int rep_stos_overlaps_code(uint32_t es_base, uint16_t di, uint16_t cx,
                                  uint32_t unit, int df,
                                  uint64_t target_start, uint64_t target_end)
{
    uint32_t total = (uint32_t)cx * unit;
    if (cx == 0 || es_base + 0x10000u <= target_start || es_base >= target_end)
        return 0;
    if (!df) {
        uint32_t end_off = (uint32_t)di + total;
        if (end_off <= 0x10000u)
            return rep_range_overlaps(es_base + di, es_base + end_off,
                                      target_start, target_end);
        return rep_range_overlaps(es_base + di, es_base + 0x10000u,
                                  target_start, target_end) ||
               rep_range_overlaps(es_base, es_base + (end_off & 0xFFFFu),
                                  target_start, target_end);
    } else {
        uint32_t span = (uint32_t)(cx - 1u) * unit;
        uint32_t lo_off = ((uint32_t)di - span) & 0xFFFFu;
        uint32_t hi_end = (uint32_t)di + unit;
        if ((uint32_t)di >= span) {
            if (hi_end <= 0x10000u)
                return rep_range_overlaps(es_base + lo_off, es_base + hi_end,
                                          target_start, target_end);
            return rep_range_overlaps(es_base + lo_off, es_base + 0x10000u,
                                      target_start, target_end) ||
                   rep_range_overlaps(es_base, es_base + (hi_end & 0xFFFFu),
                                      target_start, target_end);
        }
        return rep_range_overlaps(es_base + lo_off, es_base + 0x10000u,
                                  target_start, target_end) ||
               rep_range_overlaps(es_base,
                                  es_base + (hi_end <= 0x10000u ? hi_end : 0x10000u),
                                  target_start, target_end);
    }
}

/* Issue #360: QEMU/Unicorn TCG re-fetches CS:IP after a self-modifying
 * rep stosb/rep stosw overwrites its own opcode bytes, skipping instructions
 * after the loop. Complete overlapping 16-bit rep stos loops atomically. */
static void cb_rep_block(uc_engine *uc, uint64_t address, uint32_t size,
                         void *user_data)
{
    pc98_machine_t *m = user_data;
    uint8_t op[2];
    uint32_t cr0 = 0, eflags = 0, es_base, unit;
    uint16_t es = 0, ax = 0, cx = 0, di = 0, ip = 0, cur_di, k;
    uint64_t min_p = 0, max_p = 0;
    int df, wrote_any = 0;

    if (!m) return;
    if (!m->debug_suspended) {
        m->blocks[m->block_head++ % DEBUG_CAP] = (uint32_t)address;
        if (m->block_len < DEBUG_CAP) m->block_len++;
    }
    if (size != 2)
        return;
    if (uc_mem_read(uc, address, op, 2) != UC_ERR_OK)
        return;
    if (op[0] != 0xF3 || (op[1] != 0xAA && op[1] != 0xAB))
        return;
    uc_reg_read(uc, UC_X86_REG_CR0, &cr0);
    uc_reg_read(uc, UC_X86_REG_EFLAGS, &eflags);
    if ((cr0 & 1u) && !(eflags & 0x20000u))
        return;
    uc_reg_read(uc, UC_X86_REG_CX, &cx);
    if (cx == 0)
        return;
    uc_reg_read(uc, UC_X86_REG_ES, &es);
    uc_reg_read(uc, UC_X86_REG_DI, &di);
    es_base = (uint32_t)es << 4;
    unit = (op[1] == 0xAB) ? 2u : 1u;
    df = (eflags & 0x0400u) ? 1 : 0;
    if (!rep_stos_overlaps_code(es_base, di, cx, unit, df, address, address + 2u))
        return;

    uc_reg_read(uc, UC_X86_REG_AX, &ax);
    uc_reg_read(uc, UC_X86_REG_IP, &ip);
    if (m->debug_code)
        debug_record(m, DBG_CODE, address, op[0] | (op[1] << 8), 2, 0);
    cur_di = di;
    for (k = 0; k < cx; k++) {
        uint64_t p0 = (uint64_t)es_base + cur_di;
        uint8_t lo = (uint8_t)(ax & 0xFFu);
        if (uc_mem_write(uc, p0, &lo, 1) != UC_ERR_OK)
            break;
        if (m->debug_code && (unit == 1 || cur_di == 0xffffu))
            debug_record(m, DBG_WRITE, p0, lo, 1, 0);
        if (!wrote_any || p0 < min_p) min_p = p0;
        if (!wrote_any || p0 > max_p) max_p = p0;
        wrote_any = 1;
        if (unit == 2u) {
            uint64_t p1 = (uint64_t)es_base + (uint16_t)(cur_di + 1u);
            uint8_t hi = (uint8_t)(ax >> 8);
            if (uc_mem_write(uc, p1, &hi, 1) != UC_ERR_OK)
                break;
            if (m->debug_code) {
                if (cur_di == 0xffffu)
                    debug_record(m, DBG_WRITE, p1, hi, 1, 0);
                else
                    debug_record(m, DBG_WRITE, p0, ax, 2, 0);
            }
            if (p1 < min_p) min_p = p1;
            if (p1 > max_p) max_p = p1;
            cur_di = (uint16_t)(df ? cur_di - 2u : cur_di + 2u);
        } else {
            cur_di = (uint16_t)(df ? cur_di - 1u : cur_di + 1u);
        }
    }
    if (wrote_any && !(min_p >= 0xA0000u && max_p < 0xF0000u))
        dmac_queue_tb_inv(&m->dmac, min_p, max_p + 1u);
    {
        uint16_t new_cx = (uint16_t)(cx - k);
        uint16_t new_ip = (k == cx) ? (uint16_t)(ip + 2u) : ip;
        uc_reg_write(uc, UC_X86_REG_DI, &cur_di);
        uc_reg_write(uc, UC_X86_REG_CX, &new_cx);
        uc_reg_write(uc, UC_X86_REG_IP, &new_ip);
    }
    m->rep_fixup = 1;
    uc_emu_stop(uc);
}

static void update_code_hook(pc98_machine_t *m)
{
    if (!m->uc)
        return;
    if (m->code_hook_armed) {
        uc_hook_del(m->uc, m->h_code);
        m->code_hook_armed = 0;
    }
    if (m->n_stop_addrs == 0 && !m->stop_on_magic)
        return;
    if (m->n_stop_addrs == 1 && !m->stop_on_magic) {
        uc_hook_add(m->uc, &m->h_code, UC_HOOK_CODE, (void *)cb_code, m,
                    m->stop_addrs[0], m->stop_addrs[0]);
    } else {
        uc_hook_add(m->uc, &m->h_code, UC_HOOK_CODE, (void *)cb_code, m,
                    1, 0);
    }
    m->code_hook_armed = 1;
}

static uint32_t cg_offset(const pc98_machine_t *m, uint8_t row, uint8_t cell)
{
    uint32_t base = (uint32_t)(row - 0x21u) * 0xC00u +
                    (uint32_t)(cell - 0x20u) * 32u;
    return base + (m->cg_right ? 16u : 0u) + (m->cg_line & 0x0Fu);
}

static uint8_t cg_read(const pc98_machine_t *m)
{
    uint8_t hi, lo, row;
    uint32_t off;
    if (!m->font)
        return 0xFF;
    hi = (uint8_t)((m->cg_code >> 8) & 0xFFu);
    lo = (uint8_t)(m->cg_code & 0xFFu);
    if (hi == 0) {
        off = m->kcg_dot
            ? (0x800u + (uint32_t)lo * 16u + (m->cg_line & 0x0Fu))
            : ((uint32_t)lo * 8u + (m->cg_line & 0x07u));
        return off < m->font_len ? m->font[off] : 0;
    }
    row = (uint8_t)(lo + 0x20u);
    if (lo == 0x56 || lo == 0x57) {
        off = cg_offset(m, row, hi) - (0x76u - 0x21u) * 0xC00u;
        return off < GAIJI_SIZE ? m->gaiji[off] : 0;
    }
    if (row < 0x21 || row > 0x7C || hi < 0x21 || hi > 0x7E)
        return 0;
    if (lo == 0x09 || lo == 0x0A || lo == 0x0B) {
        if (m->cg_right)
            return 0;
        off = 0x1800u + (uint32_t)(row - 0x21u) * 0xC00u +
              (uint32_t)(hi - 0x20u) * 32u + (m->cg_line & 0x0Fu);
        return off < m->font_len ? m->font[off] : 0;
    }
    off = 0x1800u + cg_offset(m, row, hi);
    return off < m->font_len ? m->font[off] : 0;
}

static void cg_write(pc98_machine_t *m, uint8_t val)
{
    uint8_t hi, row;
    uint32_t off;
    if ((m->cg_code & 0x7Eu) != 0x56u)
        return;
    hi = (uint8_t)((m->cg_code >> 8) & 0xFFu);
    row = (uint8_t)((m->cg_code & 0xFFu) + 0x20u);
    off = cg_offset(m, row, hi) - (0x76u - 0x21u) * 0xC00u;
    if (off < GAIJI_SIZE)
        m->gaiji[off] = val;
}

static uint8_t to_bcd(int v)
{
    return (uint8_t)(((v / 10) << 4) | (v % 10));
}

static void cal_latch(pc98_machine_t *m)
{
    if (!m->cal_pinned && m->cfg.gfx_enabled) {
        time_t now = time(NULL);
        struct tm lt;
#if defined(_WIN32)
        if (localtime_s(&lt, &now) == 0) {
#else
        if (localtime_r(&now, &lt)) {
#endif
            m->cal_time[0] = to_bcd(lt.tm_year % 100);
            m->cal_time[1] = (uint8_t)(lt.tm_mon + 1);
            m->cal_time[2] = (uint8_t)lt.tm_wday;
            m->cal_time[3] = to_bcd(lt.tm_mday);
            m->cal_time[4] = to_bcd(lt.tm_hour);
            m->cal_time[5] = to_bcd(lt.tm_min);
            m->cal_time[6] = to_bcd(lt.tm_sec);
        }
    }
    uint64_t v = (uint64_t)m->cal_time[6]
               | ((uint64_t)m->cal_time[5] << 8)
               | ((uint64_t)m->cal_time[4] << 16)
               | ((uint64_t)m->cal_time[3] << 24)
               | ((uint64_t)m->cal_time[2] << 32)
               | ((uint64_t)m->cal_time[1] << 36)
               | ((uint64_t)m->cal_time[0] << 40);
    if (m->cal_mode & 0x20u)
        v <<= 4;
    m->cal_out = v;
}

static void cal_serial_write(pc98_machine_t *m, uint8_t value)
{
    if ((m->cal_port & 0x08u) && !(value & 0x08u)) {
        m->cal_cmd = m->cal_port & 0x07u;
        if (m->cal_cmd == 0x03u) {
            cal_latch(m);
        } else if (m->cal_cmd == 0x01u) {
            m->cal_shift = 0;
            m->cal_shift_count = 0;
        } else if (m->cal_cmd == 0x07u) {
            m->cal_cmd = m->cal_cmd_shift & 0x0Fu;
            if (m->cal_cmd == 0x03u)
                cal_latch(m);
        }
    }
    if ((m->cal_port & 0x10u) && !(value & 0x10u)) {
        uint64_t data_in = (m->cal_port & 0x20u) ? 1ULL : 0ULL;
        if (m->cal_cmd == 0x01u && m->cal_shift_count < 64) {
            m->cal_shift |= data_in << m->cal_shift_count;
            m->cal_shift_count++;
        } else {
            m->cal_cmd_shift = (uint8_t)(((m->cal_cmd_shift | (uint8_t)(data_in << 4)) >> 1) & 0xFFu);
        }
        m->cal_out >>= 1;
    }
    m->cal_port = value;
}

/* PC-9801 standard 24.83 kHz display timing: 56.42 Hz vertical.
 * Arm a 250 us VSYNC=1 window from when the CPU observes the frame edge so
 * host-thread pauses never cause polled VSYNC loops to miss a frame. */
#define VSYNC_FRAME_NS (100000000000ULL / 5642u)
#define VSYNC_PULSE_NS 1500000ULL

static uint64_t vsync_clock_ns(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
        return 0;
    return (uint64_t)now.tv_sec * 1000000000ULL + (uint64_t)now.tv_nsec;
}

static uint8_t gdc_status(pc98_machine_t *m)
{
    uint64_t now_ns;
    int vsync_on;
    if (!m->cfg.gdc_vsync)
        return 0x04u;
    now_ns = vsync_clock_ns();
    vsync_on = now_ns < m->vsync_pulse_end_ns;
    if (vsync_on)
        m->vsync_pulse_seen = 1;
    return 0x04u |
           (vsync_on ? 0x20u : 0u) |
           ((now_ns % 40274ULL) < 8000ULL ? 0x40u : 0u);
}

static uint8_t tgdc_status(pc98_machine_t *m)
{
    uint8_t st = gdc_status(m);
    if (m->tgdc_fifo_pos < m->tgdc_fifo_len)
        st |= 0x01u;
    return st;
}

static uint8_t tgdc_read_data(pc98_machine_t *m)
{
    if (m->tgdc_fifo_pos < m->tgdc_fifo_len)
        return m->tgdc_fifo[m->tgdc_fifo_pos++];
    return 0x00u;
}

/* ---- PC-98 bus mouse: uPD8255 PPI at 7FD9h-7FDFh ----------------
 *
 * Port A carries the button lines (0 = pressed) and one movement
 * nibble; port B reads 40h; port C selects the nibble (SXY/SHL) and
 * latches the counters on a 0->1 of bit 7, with bit 4 being the
 * active-low interrupt gate.  The reference driver (MOUSE.COM 7.02)
 * probes exactly these ports, so the values here follow NP21W's
 * io/mouseif.c and the 9801 hardware notes. */

static int32_t mouse_atomic_add_clamped(atomic_int *target, int32_t delta,
                                        int32_t lo, int32_t hi)
{
    int cur = atomic_load_explicit(target, memory_order_relaxed);
    for (;;) {
        int32_t next = (int32_t)cur + delta;
        if (next > hi) next = hi;
        else if (next < lo) next = lo;
        if (atomic_compare_exchange_weak_explicit(
                target, &cur, (int)next,
                memory_order_acq_rel, memory_order_relaxed))
            return next;
    }
}

static int32_t mouse_take_half_step(int32_t *rem)
{
    int32_t r = *rem;
    int32_t step;
    if (r == 0)
        return 0;
    if (r > 0)
        step = (r + 1) / 2;
    else
        step = (r - 1) / 2;
    *rem -= step;
    return step;
}

static void mouseif_sync(pc98_machine_t *m)
{
    /* NP21W mouseif_sync()-style VSYNC sampling: carry any unconsumed
     * remainder from the previous frame and sample host deltas once per
     * VSYNC (56.4 Hz) so cursor updates are paced smoothly. */
    m->mouse_sub_x += m->mouse_sync_rx;
    m->mouse_sub_y += m->mouse_sync_ry;
    m->mouse_sync_rx = (int32_t)atomic_exchange_explicit(
        &m->mouse_x, 0, memory_order_acq_rel);
    m->mouse_sync_ry = (int32_t)atomic_exchange_explicit(
        &m->mouse_y, 0, memory_order_acq_rel);
}

static void mouseif_setportc(pc98_machine_t *m, uint8_t value)
{
    if ((value & 0x80u) && !(m->mouse_portc & 0x80u)) {
        int32_t x, y, lx, ly;
        if (m->cfg.gdc_vsync) {
            m->mouse_sub_x += mouse_take_half_step(&m->mouse_sync_rx);
            m->mouse_sub_y += mouse_take_half_step(&m->mouse_sync_ry);
            x = m->mouse_sub_x;
            y = m->mouse_sub_y;
            m->mouse_sub_x = 0;
            m->mouse_sub_y = 0;
        } else {
            x = (int32_t)atomic_exchange_explicit(
                &m->mouse_x, 0, memory_order_acq_rel);
            y = (int32_t)atomic_exchange_explicit(
                &m->mouse_y, 0, memory_order_acq_rel);
        }
        lx = x;
        ly = y;
        if (lx > 127) lx = 127; else if (lx < -128) lx = -128;
        if (ly > 127) ly = 127; else if (ly < -128) ly = -128;
        m->mouse_latch_x = lx;
        m->mouse_latch_y = ly;
        if (m->cfg.gdc_vsync) {
            m->mouse_sub_x += x - lx;
            m->mouse_sub_y += y - ly;
        } else {
            if (x != lx)
                mouse_atomic_add_clamped(&m->mouse_x, x - lx, -8192, 8192);
            if (y != ly)
                mouse_atomic_add_clamped(&m->mouse_y, y - ly, -8192, 8192);
        }
        m->mouse_limit = 4;
    }
    m->mouse_portc = value;
}

static uint8_t mouseif_read_porta(pc98_machine_t *m)
{
    int32_t x, y;
    uint8_t ret;
    if (!(m->mouse_mode & 0x10u))
        return m->mouse_porta;
    ret = (uint8_t)((atomic_load_explicit(&m->mouse_buttons,
                                          memory_order_acquire) & 0xF0u) | 0x40u);
    if (m->mouse_portc & 0x80u) {
        x = m->mouse_latch_x;
        y = m->mouse_latch_y;
    } else {
        x = (int32_t)atomic_load_explicit(&m->mouse_x, memory_order_acquire);
        y = (int32_t)atomic_load_explicit(&m->mouse_y, memory_order_acquire);
    }
    if (m->mouse_portc & 0x40u)
        x = y;
    if (m->mouse_limit > 0) {
        if (x > 127) x = 127; else if (x < -128) x = -128;
        m->mouse_limit--;
    }
    if (!(m->mouse_portc & 0x20u))
        ret |= (uint8_t)(x & 0x0F);
    else
        ret |= (uint8_t)((x >> 4) & 0x0F);
    return ret;
}

static uint8_t mouseif_read_portc(pc98_machine_t *m)
{
    uint8_t ret = m->mouse_portc;
    if (m->mouse_mode & 0x08u)
        ret &= 0x1Fu;
    if (m->mouse_mode & 0x01u) {
        ret &= 0xF0u;
        ret |= 0x08u;
        /* Body DIP switches (active-low: 0=ON, 1=OFF). */
        ret |= (uint8_t)((m->dipsw[2] >> 5) & 0x04u);
        ret |= (uint8_t)(((~m->dipsw[0]) >> 4) & 0x03u);
    }
    return ret;
}

static void mouseif_out_ctrl(pc98_machine_t *m, uint8_t value)
{
    uint8_t portc = 0;
    if (value & 0x80u) {
        m->mouse_mode = value;
    } else {
        unsigned sft = (value >> 1) & 7u;
        portc = m->mouse_portc;
        if (value & 1u)
            portc |= (uint8_t)(1u << sft);
        else
            portc &= (uint8_t)~(1u << sft);
    }
    mouseif_setportc(m, portc);
}

static void opna_sync_irq(pc98_machine_t *m)
{
    int level = opna_irq(m->opna);
    if (level && !m->opna_irq_level)
        m->opna_irq_pending = 1;
    m->opna_irq_level = level;
}

static void debug_disk_error(pc98_machine_t *m, unsigned status)
{
    if (!m->debug_disk_trap || m->was_stopped) return;
    m->was_stopped = 1;
    m->last_stop.reason = PC98_STOP_DISK_ERROR;
    m->last_stop.value = status;
    m->last_stop.phys_addr = pc98_current_lin(m);
    uc_emu_stop(m->uc);
}

static void debug_ide(pc98_machine_t *m, uint32_t lba, int completion)
{
    ide_drive_t *d = ide_selected(&m->ide);
    unsigned info = d->command | ((m->ide.device & 0x10u) << 4) |
                    (completion << 9) | ((uint32_t)d->status << 16);
    debug_record(m, DBG_IDE, 0, info, 0, lba);
    if (d->status & 1u) debug_disk_error(m, d->status);
}

uint32_t pc98_port_in(pc98_machine_t *m, uint32_t port, int size)
{
    uint32_t ext_val = 0;
    record_port(m, 0, (uint16_t)port, 0);
    if (m->ext_in_cb && m->ext_in_cb(m->ext_cb_ud, port, size, &ext_val))
        return ext_val;

    if (m->opna) {
        if (port >= 0x188u && port <= 0x18Eu && !(port & 1u)) {
            uint8_t val = opna_read(m->opna, (port - 0x188u) / 2u);
            opna_sync_irq(m);
            return val;
        }
        if (port >= 0xA460u && port <= 0xA46Cu && !(port & 1u)) {
            uint8_t val = opna_pcm86_read(m->opna, port);
            opna_sync_irq(m);
            return val;
        }
    }
    if (port == 0x7FD9)
        return mouseif_read_porta(m);
    if (port == 0x7FDB)
        return (m->mouse_mode & 0x02u) ? 0x40u : m->mouse_portb;
    if (port == 0x7FDD)
        return mouseif_read_portc(m);
    if (port == 0x640) {
        if (size != 2) return 0xffu;
        ide_drive_t *d = ide_selected(&m->ide);
        int last = d->command == 0x20 && (d->status & 8) && d->transfer_pos == 255;
        uint32_t lba = d->transfer_lba;
        uint16_t word = ide_read_data_word(&m->ide);
        if (last) debug_ide(m, lba, 1);
        return word;
    }
    if (port == 0x642 || port == 0x644 || port == 0x646 || port == 0x648 ||
        port == 0x64A || port == 0x64C || port == 0x64E)
        return ide_read_reg(&m->ide, port);
    if (port == 0x750) return m->ide.bmdma_cmd;
    if (port == 0x752) return m->ide.bmdma_status;
    if (port >= 0x754 && port <= 0x757)
        return (m->ide.bmdma_addr >> ((port - 0x754u) * 8u)) & 0xFFu;
    if (port == 0x430 || port == 0x432)
        return (port == 0x430 && m->ide.drive[0].present) ? 0x01u : 0x00u;
    if (port == 0x80)
        return sasi_read_data(&m->sasi);
    if (port == 0x82)
        return sasi_read_status(&m->sasi);
    if (port == 0x60) return tgdc_status(m);
    if (port == 0x62) return tgdc_read_data(m);
    if (port == 0xA0) return gdc_status(m);
    if (port == 0xA2) return 0x00;
    if (port == 0x43)
        return 0x85u | (m->kbd_len ? 0x02u : 0x00u);
    if (port == 0x41) {
        if (m->kbd_len == 0)
            return 0;
        {
            uint8_t b = m->kbd_rx[m->kbd_head];
            m->kbd_head = (m->kbd_head + 1) % m->kbd_cap;
            m->kbd_len--;
            return b;
        }
    }
    if (port == 0x32)
        return 0x85u | (m->com_len ? 0x02u : 0x00u);
    if (port == 0x30) {
        if (m->com_len == 0)
            return 0;
        {
            uint8_t b = m->com_rx[m->com_head];
            m->com_head = (m->com_head + 1) % m->com_cap;
            m->com_len--;
            return b;
        }
    }
    if (port == 0x42) return m->prt_ready ? 0x04u : 0x00u;
    if (port == 0x91) return cmt_read_data(&m->cmt);
    if (port == 0x93) return cmt_status(&m->cmt);
    if (port == 0x90) return fdc_msr(&m->fdc);
    if (port == 0x92) return fdc_read_data(&m->fdc);
    if (port == 0x94) return 0x44;
    if (port == 0xBE) return 0xFC;
    if (port == 0x9A4) return 0xA0u | (uint32_t)(m->cfg.machine_model & 3);
    if (port == 0xA9) return cg_read(m);
    if (port >= 0x140 && port <= 0x14E)
        return pp1284_read(&m->pp1284, port);
    if (port == 0x00 || port == 0x08) {
        int fdc_irr = m->fdc.irq_pending &&
                      !(m->fdc.latency_enabled && m->fdc.ready_ns > 0);
        uint8_t slave_irr = (uint8_t)((fdc_irr ? 0x08u : 0u) |
                                      (m->opna_irq_pending ? 0x10u : 0u) |
                                      (m->mouse_irq_pending ? 0x20u : 0u));
        uint8_t slave_isr = (uint8_t)((m->fdc_slave_isr ? 0x08u : 0u) |
                                      (m->opna_slave_isr ? 0x10u : 0u) |
                                      (m->mouse_slave_isr ? 0x20u : 0u));
        if (port == 0x08) {
            return m->pic_read_isr[1] ? slave_isr : slave_irr;
        } else {
            if (m->pic_read_isr[0]) {
                uint8_t cas_isr = (m->fdc_master_isr || m->opna_master_isr ||
                                   m->mouse_master_isr || slave_isr != 0) ? 0x80u : 0u;
                return (uint8_t)((m->irq0_in_service ? 0x01u : 0u) |
                                 (m->irq2_in_service ? 0x04u : 0u) |
                                 (m->mpu_irq_in_service ? 0x40u : 0u) |
                                 cas_isr);
            } else {
                uint8_t slave_mask = m->pic[1].has_mask ? m->pic[1].mask : 0xFFu;
                uint8_t cas_irr = ((slave_irr & (uint8_t)~slave_mask) != 0) ? 0x80u : 0u;
                return (uint8_t)((m->irq0_pending ? 0x01u : 0u) |
                                 (m->kbd_len > 0 ? 0x02u : 0u) |
                                 (m->vsync_pending ? 0x04u : 0u) |
                                 (m->mpu_irq_pending ? 0x40u : 0u) |
                                 cas_irr);
            }
        }
    }
    if (port == 0x02 || port == 0x0A) {
        const pc98_pic_state_t *p = &m->pic[port == 0x0A ? 1 : 0];
        return p->has_mask ? p->mask : 0xFFu;
    }
    if (port <= 0x0F && (port & 1u))
        return dmac_read_chan(&m->dmac, (int)((port >> 1) & 7u));
    if (port >= 0x11 && port <= 0x1F && (port & 1u))
        return dmac_read_cont(&m->dmac, (int)((port >> 1) & 7u));
    if (port == 0x21 || port == 0x23 || port == 0x25 || port == 0x27)
        return m->dmac.chan[((port >> 1) + 1) & 3u].page;
    if (port == 0x22) return m->cal_mode;
    if (port == 0x31) return m->dipsw[1];
    if (port == 0x33) {
        /* Bit 0 is the uPD4990A RTC serial data bit.  Bit 3 indicates
         * 400-line / 24 kHz CRT support (checked by drivers such as BROOM
         * before calling INT 18h AH=42h). */
        uint32_t base = (m->cfg.machine_model == 0) ? 0xF0u : 0xF8u;
        return base | (uint32_t)(m->cal_out & 1u);
    }
    if (port == 0x35) return m->sys_port_c;
    if (port == 0x841E) return m->dipsw[0];
    if (port == 0x851E) return m->dipsw[1];
    if (port == 0x861E) return m->dipsw[2];
    if (port == 0x8F1F) return m->swdip_ctrl;
    if (port == 0xE0D2 || port == 0x81D2) {
        int active = (port == 0xE0D2)
            ? atomic_load_explicit(&m->mpu_enabled, memory_order_acquire)
            : atomic_load_explicit(&m->sb16_enabled, memory_order_acquire);
        if (!active) return 0xFFu;
        /* bit 7: DSR (0=data available to read, 1=empty)
         * bit 6: DRR (0=ready to accept write, 1=busy) */
        return m->mpu_rx_len > 0 ? 0x3Fu : 0xBFu;
    }
    if (port == 0xE0D0 || port == 0x80D2) {
        int active = (port == 0xE0D0)
            ? atomic_load_explicit(&m->mpu_enabled, memory_order_acquire)
            : atomic_load_explicit(&m->sb16_enabled, memory_order_acquire);
        if (!active) return 0xFFu;
        if (m->mpu_rx_len > 0) {
            uint8_t v = m->mpu_rx_q[m->mpu_rx_tail];
            m->mpu_rx_tail = (m->mpu_rx_tail + 1u) & 63u;
            m->mpu_rx_len--;
            return v;
        }
        return 0xFEu;
    }
    if ((port & 0x00FFu) == 0xD2u &&
        ((port >= 0x20D2u && port <= 0x2FD2u) ||
         (port >= 0x66D2u && port <= 0x6FD2u) ||
         (port >= 0xC8D2u && port <= 0xCBD2u))) {
        if (!m->sb16 || !atomic_load_explicit(&m->sb16_enabled, memory_order_acquire))
            return 0xFFu;
        switch (port) {
        case 0x20D2u: case 0x21D2u: case 0x22D2u: case 0x23D2u:
            return sb16_opl_read(m->sb16, (port - 0x20D2u) >> 8);
        case 0x28D2u: case 0x29D2u:
            return sb16_opl_read(m->sb16, (port - 0x28D2u) >> 8);
        case 0xC8D2u: case 0xC9D2u: case 0xCAD2u: case 0xCBD2u:
            return sb16_opl_read(m->sb16, (port - 0xC8D2u) >> 8);
        case 0x25D2u:
            return sb16_mixer_read(m->sb16);
        case 0x26D2u: case 0x2DD2u: case 0x66D2u: case 0x6DD2u:
            return 0xFFu;
        case 0x2AD2u: case 0x6AD2u:
            return sb16_dsp_read_data(m->sb16);
        case 0x2CD2u: case 0x6CD2u:
            return sb16_dsp_read_write_status(m->sb16);
        case 0x2ED2u: case 0x6ED2u:
            return sb16_dsp_read_status(m->sb16);
        case 0x2FD2u: case 0x6FD2u:
            return sb16_dsp_ack16(m->sb16);
        default:
            return 0xFFu;
        }
    }
    if (port == 0xF6) return 0x5Eu | (m->a20_open ? 0u : 1u);
    if (port == 0xF2) return 0x2Eu | (m->a20_open ? 0u : 1u);
    if (m->gfx) {
        uint32_t gv = 0;
        if (gfx_port_in(m->gfx, port, &gv))
            return gv;
    }
    return 0xFF;
}

void pc98_port_out(pc98_machine_t *m, uint32_t port, uint32_t val, int size)
{
    uint8_t b = (uint8_t)(val & 0xFFu);
    record_port(m, 1, (uint16_t)port, (uint16_t)val);
    if (m->ext_out_cb && m->ext_out_cb(m->ext_cb_ud, port, size, val))
        return;

    if (m->opna && port >= 0x188u && port <= 0x18Eu && !(port & 1u)) {
        opna_write(m->opna, (port - 0x188u) / 2u, b);
        opna_sync_irq(m);
        return;
    }
    if (m->opna && port >= 0xA460u && port <= 0xA46Cu && !(port & 1u)) {
        opna_pcm86_write(m->opna, port, b);
        opna_sync_irq(m);
        return;
    }
    if (port == 0x64) {
        m->vsync_armed = 1;
        return;
    }

    if (port == 0x7FD9) {
        m->mouse_porta = b;
        return;
    }
    if (port == 0x7FDB) {
        m->mouse_portb = b;
        return;
    }
    if (port == 0x7FDD) {
        mouseif_setportc(m, b);
        return;
    }
    if (port == 0x7FDF) {
        mouseif_out_ctrl(m, b);
        return;
    }
    if (port == 0xBFDB) {
        m->mouse_timing = (uint8_t)(b & 3u);
        return;
    }

    if (port == 0x77 || port == 0x3FDFu) {
        uint8_t chn = (uint8_t)((b >> 6) & 3u);
        uint8_t acc = (uint8_t)((b >> 4) & 3u);
        if (chn == 0u && acc != 0u) {
            m->pit_access = acc;
            m->pit_has_latch = 0;
        } else if (chn == 1u && acc != 0u) {
            m->pit1_ctrl = b;
            m->pit1_access = acc;
            m->pit1_wr_lo = 1;
        }
        /* channel 2 is the RS-232C baud-rate source; unused here. */
    } else if (port == 0x73 || port == 0x3FDBu) {
        int committed = 0;
        if (m->pit1_access == 1u) {
            m->pit1_divisor = b ? b : 0x10000u;
            committed = 1;
        } else if (m->pit1_access == 2u) {
            uint32_t d = (uint32_t)b << 8;
            m->pit1_divisor = d ? d : 0x10000u;
            committed = 1;
        } else {
            if (m->pit1_wr_lo) {
                m->pit1_latch = b;
                m->pit1_wr_lo = 0;
            } else {
                uint32_t d = (uint32_t)m->pit1_latch | ((uint32_t)b << 8);
                m->pit1_divisor = d ? d : 0x10000u;
                m->pit1_wr_lo = 1;
                committed = 1;
            }
        }
        if (committed && (m->pit1_ctrl & 0x0Cu) != 0u) {
            uint32_t next = (m->beep_ev_head + 1u) & 1023u;
            if (next == m->beep_ev_tail)
                m->beep_ev_tail = (m->beep_ev_tail + 1u) & 1023u;
            m->beep_events[m->beep_ev_head].time_ns = vsync_clock_ns();
            m->beep_events[m->beep_ev_head].divisor = m->pit1_divisor;
            m->beep_events[m->beep_ev_head].gate = (uint8_t)((m->sys_port_c & 0x08u) == 0u);
            m->beep_ev_head = next;
        }
    } else if (port == 0x71 || port == 0x3FD9u) {
        int committed = 0;
        if (m->pit_access == 1) {
            m->pit_divisor = b ? b : 0x10000u;
            committed = 1;
        } else if (m->pit_access == 2) {
            uint32_t d = (uint32_t)b << 8;
            m->pit_divisor = d ? d : 0x10000u;
            committed = 1;
        } else {
            if (!m->pit_has_latch) {
                m->pit_latch = b;
                m->pit_has_latch = 1;
            } else {
                uint32_t d = (uint32_t)m->pit_latch | ((uint32_t)b << 8);
                m->pit_divisor = d ? d : 0x10000u;
                m->pit_has_latch = 0;
                committed = 1;
            }
        }
        if (committed && m->cfg.timer_irq == 2) {
            m->pit_elapsed = 0;
            m->pit_last_ns = vsync_clock_ns();
        }
    }

    if (port == 0x00 || port == 0x08) {
        int idx = (port == 0x08) ? 1 : 0;
        if (b & 0x10u) {
            m->pic[idx].stage = 1;
            m->pic_read_isr[idx] = 0;
        } else if (port == 0x00 && (b & 0x20u)) {
            if ((b & 0x40u) ? (b & 7u) == 0 : m->irq0_in_service)
                m->irq0_in_service = 0;
            else if ((b & 0x40u) ? (b & 7u) == 2 : m->irq2_in_service)
                m->irq2_in_service = 0;
            else if ((b & 0x40u) ? (b & 7u) == 6 : m->mpu_irq_in_service)
                m->mpu_irq_in_service = 0;
            else if (m->sb16_irq_in_service && !m->sb16_irq_is_slave &&
                     (!(b & 0x40u) || (b & 7u) == m->sb16_irq_ir))
                m->sb16_irq_in_service = 0;
            else if (!(b & 0x40u) || (b & 7u) == 7) {
                m->fdc_master_isr = 0;
                m->opna_master_isr = 0;
                m->mouse_master_isr = 0;
            }
        } else if (port == 0x08 && (b & 0x20u)) {
            if ((b & 0x40u) ? (b & 7u) == 3 : m->fdc_slave_isr)
                m->fdc_slave_isr = 0;
            else if ((b & 0x40u) ? (b & 7u) == 4 : m->opna_slave_isr)
                m->opna_slave_isr = 0;
            else if ((b & 0x40u) ? (b & 7u) == 5 : m->mouse_slave_isr)
                m->mouse_slave_isr = 0;
            else if (m->sb16_irq_in_service && m->sb16_irq_is_slave &&
                     (!(b & 0x40u) || (b & 7u) == m->sb16_irq_ir))
                m->sb16_irq_in_service = 0;
        } else if ((b & 0x18u) == 0x08u) {
            if (b & 0x02u)
                m->pic_read_isr[idx] = (b & 0x01u) ? 1u : 0u;
        }
    } else if (port == 0x02 || port == 0x0A) {
        pc98_pic_state_t *p = &m->pic[port == 0x0A ? 1 : 0];
        if (p->stage == 1) {
            p->base = b; p->has_base = 1; p->stage = 2;
        } else if (p->stage == 2) {
            p->icw3 = b; p->has_icw3 = 1; p->stage = 3;
        } else if (p->stage == 3) {
            p->icw4 = b; p->has_icw4 = 1; p->stage = 0;
        } else {
            p->mask = b; p->has_mask = 1;
        }
    }

    if (port <= 0x0F && (port & 1u)) {
        dmac_write_chan(&m->dmac, (int)((port >> 1) & 7u), b);
    } else if (port >= 0x11 && port <= 0x1F && (port & 1u)) {
        dmac_write_cont(&m->dmac, (int)((port >> 1) & 7u), b);
    } else if (port == 0x21 || port == 0x23 || port == 0x25 || port == 0x27) {
        m->dmac.chan[((port >> 1) + 1) & 3u].page = b;
    } else if (port == 0x29) {
        static const uint8_t wraps[4] = {0, 0x0F, 0, 0xFF};
        m->dmac.chan[b & 3u].bank_wrap = wraps[(b >> 2) & 3u];
    }

    if (port == 0x22) {
        m->cal_mode = b;
    } else if (port == 0x20) {
        cal_serial_write(m, b);
    } else if (port == 0x8F1F) {
        m->swdip_ctrl = b;
    } else if (port == 0x841E && m->swdip_ctrl == 0x80u) {
        m->dipsw[0] = b;
    } else if (port == 0x851E && m->swdip_ctrl == 0x80u) {
        m->dipsw[1] = b;
    } else if (port == 0x861E && m->swdip_ctrl == 0x80u) {
        m->dipsw[2] = b;
    } else if ((port == 0xE0D2 && atomic_load_explicit(&m->mpu_enabled, memory_order_acquire)) ||
               (port == 0x81D2 && atomic_load_explicit(&m->sb16_enabled, memory_order_acquire))) {
        if (b == 0xFFu) {
            /* Reset: enter intelligent mode, clear queues/state, ACK (0xFE) */
            m->mpu_uart = 0;
            m->mpu_cmd_pending = 0;
            m->mpu_data_expect = 0;
            m->mpu_wtsd_active = 0;
            m->mpu_wtsd_len = 0;
            m->mpu_wtsd_pos = 0;
            m->mpu_wtsd_sysex = 0;
            m->mpu_timebase = 120u;
            m->mpu_tempo = 100u;
            m->mpu_cth_rate = 1u;
            m->mpu_cth_enabled = 0;
            m->mpu_cth_acc = 0;
            m->mpu_irq_pending = 0;
            m->mpu_rx_head = m->mpu_rx_tail = m->mpu_rx_len = 0;
        } else if (b == 0x3Fu) {
            m->mpu_uart = 1;
            m->mpu_cmd_pending = 0;
            m->mpu_data_expect = 0;
            m->mpu_wtsd_active = 0;
            m->mpu_wtsd_sysex = 0;
            m->mpu_cth_enabled = 0;
            m->mpu_irq_pending = 0;
        } else if (b >= 0xC2u && b <= 0xC8u) {
            m->mpu_timebase = (uint8_t)(48u + (b - 0xC2u) * 24u);
        } else if (b >= 0xD0u && b <= 0xDFu) {
            /* Want to Send Data */
            m->mpu_wtsd_active = 1;
            m->mpu_wtsd_len = 0;
            m->mpu_wtsd_pos = 0;
            m->mpu_wtsd_sysex = 0;
        } else if (b == 0x94u) {
            /* Clock to Host OFF */
            m->mpu_cth_enabled = 0;
            m->mpu_cth_acc = 0;
            m->mpu_irq_pending = 0;
        } else if (b == 0x95u) {
            /* Clock to Host ON */
            m->mpu_cth_enabled = 1;
            m->mpu_cth_acc = 0;
            m->mpu_last_ns = vsync_clock_ns();
        } else if (b == 0xE0u || b == 0xE7u) {
            /* 1-byte parameter commands: Set Tempo / Set CTH Interval */
            m->mpu_cmd_pending = (int)b;
            m->mpu_data_expect = 1;
        }
        if (m->mpu_rx_len < 64u) {
            m->mpu_rx_q[m->mpu_rx_head] = 0xFEu;
            m->mpu_rx_head = (m->mpu_rx_head + 1u) & 63u;
            m->mpu_rx_len++;
        }
    } else if ((port == 0xE0D0 && atomic_load_explicit(&m->mpu_enabled, memory_order_acquire)) ||
               (port == 0x80D2 && atomic_load_explicit(&m->sb16_enabled, memory_order_acquire))) {
        if (m->mpu_uart) {
            uint32_t head = atomic_load_explicit(&m->mpu_tx_head, memory_order_relaxed);
            uint32_t tail = atomic_load_explicit(&m->mpu_tx_tail, memory_order_acquire);
            uint32_t next = (head + 1u) & 4095u;
            if (next != tail) {
                m->mpu_tx_q[head] = b;
                atomic_store_explicit(&m->mpu_tx_head, next, memory_order_release);
            }
        } else if (m->mpu_data_expect > 0) {
            if (m->mpu_cmd_pending == 0xE0)
                m->mpu_tempo = b ? b : 1u;
            else if (m->mpu_cmd_pending == 0xE7) {
                /* Roland MPU-401 0xE7 stores (val >> 2) ticks per CTH message. */
                uint8_t r = (uint8_t)(b >> 2);
                m->mpu_cth_rate = r ? r : 1u;
            }
            m->mpu_data_expect--;
            if (m->mpu_data_expect == 0)
                m->mpu_cmd_pending = 0;
        } else if (m->mpu_wtsd_active) {
            uint32_t head = atomic_load_explicit(&m->mpu_tx_head, memory_order_relaxed);
            uint32_t tail = atomic_load_explicit(&m->mpu_tx_tail, memory_order_acquire);
            uint32_t next = (head + 1u) & 4095u;
            if (next != tail) {
                m->mpu_tx_q[head] = b;
                atomic_store_explicit(&m->mpu_tx_head, next, memory_order_release);
            }
            if (m->mpu_wtsd_sysex) {
                if (b == 0xF7u) {
                    m->mpu_wtsd_sysex = 0;
                    m->mpu_wtsd_active = 0;
                }
            } else if (b == 0xF0u) {
                m->mpu_wtsd_sysex = 1;
            } else if (b >= 0xF8u) {
                /* System real-time message: keep WTSD state intact */
            } else if (b >= 0x80u) {
                uint8_t hi = (uint8_t)(b & 0xF0u);
                m->mpu_wtsd_pos = 1;
                if (hi == 0xC0u || hi == 0xD0u || b == 0xF1u || b == 0xF3u)
                    m->mpu_wtsd_len = 2;
                else if (b == 0xF6u || b == 0xF7u)
                    m->mpu_wtsd_len = 1;
                else
                    m->mpu_wtsd_len = 3;
                if (m->mpu_wtsd_pos >= m->mpu_wtsd_len)
                    m->mpu_wtsd_active = 0;
            } else if (m->mpu_wtsd_len > 0) {
                m->mpu_wtsd_pos++;
                if (m->mpu_wtsd_pos >= m->mpu_wtsd_len)
                    m->mpu_wtsd_active = 0;
            }
        }
    } else if ((port & 0x00FFu) == 0xD2u &&
               ((port >= 0x20D2u && port <= 0x2FD2u) ||
                (port >= 0x66D2u && port <= 0x6FD2u) ||
                (port >= 0xC8D2u && port <= 0xCBD2u)) &&
               m->sb16 && atomic_load_explicit(&m->sb16_enabled, memory_order_acquire)) {
        switch (port) {
        case 0x20D2u: case 0x21D2u: case 0x22D2u: case 0x23D2u:
            sb16_opl_write(m->sb16, (port - 0x20D2u) >> 8, b);
            break;
        case 0x28D2u: case 0x29D2u:
            sb16_opl_write(m->sb16, (port - 0x28D2u) >> 8, b);
            break;
        case 0xC8D2u: case 0xC9D2u: case 0xCAD2u: case 0xCBD2u:
            sb16_opl_write(m->sb16, (port - 0xC8D2u) >> 8, b);
            break;
        case 0x24D2u:
            sb16_mixer_write_addr(m->sb16, b);
            break;
        case 0x25D2u:
            sb16_mixer_write_data(m->sb16, b);
            break;
        case 0x26D2u: case 0x66D2u:
            sb16_dsp_write_reset(m->sb16, b);
            break;
        case 0x2CD2u: case 0x6CD2u:
            sb16_dsp_write_cmd(m->sb16, b);
            break;
        default:
            break;
        }
    }

    if (port == 0x35) {
        uint8_t prev_gate = (uint8_t)((m->sys_port_c & 0x08u) == 0u);
        uint8_t next_gate;
        m->sys_port_c = b;
        next_gate = (uint8_t)((m->sys_port_c & 0x08u) == 0u);
        if (next_gate != prev_gate) {
            uint32_t next = (m->beep_ev_head + 1u) & 1023u;
            if (next == m->beep_ev_tail)
                m->beep_ev_tail = (m->beep_ev_tail + 1u) & 1023u;
            m->beep_events[m->beep_ev_head].time_ns = vsync_clock_ns();
            m->beep_events[m->beep_ev_head].divisor = m->pit1_divisor;
            m->beep_events[m->beep_ev_head].gate = next_gate;
            m->beep_ev_head = next;
        }
    } else if (port == 0x37) {
        if (!(b & 0x80u)) {
            uint8_t prev_gate = (uint8_t)((m->sys_port_c & 0x08u) == 0u);
            uint8_t next_gate;
            uint8_t bit = (uint8_t)((b >> 1) & 7u);
            if (b & 1u)
                m->sys_port_c |= (uint8_t)(1u << bit);
            else
                m->sys_port_c &= (uint8_t)~(1u << bit);
            next_gate = (uint8_t)((m->sys_port_c & 0x08u) == 0u);
            if (next_gate != prev_gate) {
                uint32_t next = (m->beep_ev_head + 1u) & 1023u;
                if (next == m->beep_ev_tail)
                    m->beep_ev_tail = (m->beep_ev_tail + 1u) & 1023u;
                m->beep_events[m->beep_ev_head].time_ns = vsync_clock_ns();
                m->beep_events[m->beep_ev_head].divisor = m->pit1_divisor;
                m->beep_events[m->beep_ev_head].gate = next_gate;
                m->beep_ev_head = next;
            }
        }
    } else if (port == 0xF0) {
        m->soft_reset_pending = 1;
        if (m->uc)
            uc_emu_stop(m->uc);
        return;
    }

    if (port == 0xF2) {
        pc98_set_a20(m, 1);
    } else if (port == 0xF6) {
        if (b == 0x02) pc98_set_a20(m, 1);
        else if (b == 0x03) pc98_set_a20(m, 0);
    }

    if (port == 0x640) {
        if (size == 2) {
            ide_drive_t *d = ide_selected(&m->ide);
            int last = d->command == 0x30 && (d->status & 8) && d->transfer_pos == 255;
            uint32_t lba = d->transfer_lba;
            ide_write_data_word(&m->ide, (uint16_t)(val & 0xFFFFu));
            if (last) {
                m->disk_epoch++;
                debug_ide(m, lba, 1);
            }
        }
        return;
    }
    if (port == 0x430 || port == 0x432)
        return;
    if (port == 0x80) {
        sasi_write_data(&m->sasi, b);
        return;
    }
    if (port == 0x82) {
        sasi_write_ctrl(&m->sasi, &m->dmac, m->uc, b);
        return;
    }
    if (port == 0x642 || port == 0x644 || port == 0x646 || port == 0x648 ||
        port == 0x64A || port == 0x64C || port == 0x64E) {
        ide_write_reg(&m->ide, m->uc, port, b, m);
        if (port == 0x64e) {
            if (b == 0x30 || b == 0xca) m->disk_epoch++;
            debug_ide(m, ide_get_lba(&m->ide), 0);
        }
        return;
    }
    if (port == 0x750) {
        m->ide.bmdma_cmd = b;
        return;
    }
    if (port == 0x752) {
        m->ide.bmdma_status &= (uint8_t)~(b & 0x06u);
        return;
    }
    if (port >= 0x754 && port <= 0x757) {
        uint32_t shift = (port - 0x754u) * 8u;
        m->ide.bmdma_addr = (m->ide.bmdma_addr & ~(0xFFu << shift)) |
                            ((uint32_t)b << shift);
        return;
    }

    if (port == 0x68) {
        if (b <= 0x0Fu)
            m->mode1[b >> 1] = b & 1u;
        if (b == 0x0A || b == 0x0B)
            m->kcg_dot = b & 1u;
    } else if (port == 0xA1) {
        m->cg_code = (uint16_t)(((uint16_t)b << 8) | (m->cg_code & 0xFFu));
    } else if (port == 0xA3) {
        m->cg_code = (uint16_t)((m->cg_code & 0xFF00u) | b);
    } else if (port == 0xA5) {
        m->cg_line = b & 0x1Fu;
        m->cg_right = (b & 0x20u) ? 0 : 1;
    } else if (port == 0xA9) {
        cg_write(m, b);
    } else if (port == 0x43D) {
        if (b == 0x02 || b == 0x12) pc98_set_window(m, 7);
        else if (b == 0x00 || b == 0x10 || b == 0x18) pc98_set_window(m, 4);
    } else if (port == 0x43F) {
        if ((b & 0xF0u) == 0xE0u)
            pc98_set_window(m, (b >> 1) & 7u);
    } else if (port == 0x43) {
        m->kbd_8251_cmd = b;
        if (b & 0x40u) { /* 8251A internal reset */
            m->kbd_cmd_wait = 0;
        }
    } else if (port == 0x41) {
        uint8_t ack = 0xFAu;
        if (m->kbd_cmd_wait == 0x9Cu) {
            m->kbd_repeat_cfg = b;
            m->kbd_cmd_wait = 0;
            pc98_kbd_push(m, &ack, 1);
        } else if (m->kbd_cmd_wait == 0x9Du) {
            m->kbd_leds = b;
            m->kbd_cmd_wait = 0;
            pc98_kbd_push(m, &ack, 1);
        } else if (b == 0x9Cu || b == 0x9Du) {
            m->kbd_cmd_wait = b;
            pc98_kbd_push(m, &ack, 1);
        } else if (b == 0x96u) {
            m->kbd_cmd_wait = 0;
            m->kbd_repeat_cfg = 0;
            m->kbd_leds = 0;
            pc98_kbd_clear(m);
            pc98_kbd_push(m, &ack, 1);
        } else {
            pc98_kbd_push(m, &ack, 1);
        }
    } else if (port == 0x40) {
        if (m->prt_len == m->prt_cap) {
            uint32_t ncap = m->prt_cap ? m->prt_cap * 2 : 64;
            uint8_t *p = realloc(m->prt_data, ncap);
            if (p) { m->prt_data = p; m->prt_cap = ncap; }
        }
        if (m->prt_len < m->prt_cap)
            m->prt_data[m->prt_len++] = b;
    } else if (port == 0x91) {
        cmt_write_data(&m->cmt, b);
    } else if (port == 0x95) {
        m->cmt.latch_lo = b;
        cmt_record_latch(&m->cmt, b);
    } else if (port == 0x97) {
        m->cmt.latch_hi = b;
        cmt_record_latch(&m->cmt, b);
    } else if (port == 0x92) {
        fdc_t *f = &m->fdc;
        int pending = f->has_cmd;
        int end_write = f->data_in_kind == 1 && f->data_in_need &&
                        f->data_in_len + 1 == f->data_in_need;
        dma_chan_t before = m->dmac.chan[2];
        fdc_write_data(f, &m->dmac, m->uc, b);
        unsigned op = f->cmd & 0x3fu;
        if ((pending || end_write) && !f->has_cmd && (op == 5 || op == 6) && !f->data_in_need) {
            unsigned status = f->dma_stalled ? 0x100u : f->result[0];
            uint32_t info = op | ((f->params[0] & 3u) << 8) | (status << 16);
            uint32_t id = 0, start = dma_phys(&before);
            uint32_t moved = m->dmac.chan[2].now_count - before.now_count;
            memcpy(&id, f->params + 1, 4);
            if (status || f->ndma || dma_dir(&before) < 0 ||
                (before.mode & 0x0c) != (op == 6 ? 4 : 8) ||
                moved > 0x10000u - (start & 0xffffu))
                moved = 0;
            debug_record(m, DBG_FDC, start, info, moved, id);
            if (status) debug_disk_error(m, status);
        }
    } else if (port == 0x94) {
        m->fdc.ctrl = b;
        /* Do not clear head/cylinder position on 0x94 DMAE/control writes
         * (e.g. Xanadu writes 0x10/0x00 between SEEK and READ DATA). */
        if (!(b & 0x80u) && (b & 0x10u) == 0 && b == 0) {
            m->fdc.has_cmd = 0;
            m->fdc.nparams = 0;
            m->fdc.need = 0;
        }
    } else if (port == 0xBE) {
        m->fdc.mode = b;
    } else if (port == 0x62) {
        m->tgdc_cmd = b;
        m->tgdc_param_cnt = 0;
        if (b == 0xE0u) {
            m->tgdc_fifo[0] = (uint8_t)(m->tgdc_cur_addr & 0xFFu);
            m->tgdc_fifo[1] = (uint8_t)((m->tgdc_cur_addr >> 8) & 0xFFu);
            m->tgdc_fifo[2] = (uint8_t)((m->tgdc_cur_addr >> 16) & 0x03u);
            m->tgdc_fifo[3] = 0x00u;
            m->tgdc_fifo[4] = 0x00u;
            m->tgdc_fifo_pos = 0;
            m->tgdc_fifo_len = 5;
        } else {
            m->tgdc_fifo_pos = 0;
            m->tgdc_fifo_len = 0;
        }
    } else if (port == 0x60) {
        if (m->tgdc_cmd == 0x49u) {
            if (m->tgdc_param_cnt == 0u)
                m->tgdc_cur_addr = (m->tgdc_cur_addr & ~0xFFu) | b;
            else if (m->tgdc_param_cnt == 1u)
                m->tgdc_cur_addr = (m->tgdc_cur_addr & 0xFFu) | ((uint32_t)(b & 0x3Fu) << 8);
            else if (m->tgdc_param_cnt == 2u)
                m->tgdc_cur_addr = (m->tgdc_cur_addr & 0x3FFFu) | ((uint32_t)(b & 0x03u) << 16);
        }
        m->tgdc_param_cnt++;
    } else if (port == 0xA2) {
        m->ggdc_cmd = b;
        m->ggdc_param_cnt = 0;
    } else if (port == 0xA0) {
        /* Close the active polled VSYNC pulse once SAD1 high byte is written
         * so fast CPUs cannot blow through multiple page flips in one frame. */
        if ((m->ggdc_cmd == 0x70u && m->ggdc_param_cnt == 1u) ||
            (m->ggdc_cmd == 0x71u && m->ggdc_param_cnt == 0u)) {
            m->vsync_pulse_end_ns = 0;
            m->vsync_pulse_seen = 0;
        }
        m->ggdc_param_cnt++;
    } else if (port >= 0x140 && port <= 0x14E) {
        pp1284_write(&m->pp1284, port, b);
    }

    if (m->gfx)
        gfx_port_out_sized(m->gfx, port, val, size);
}

static uint64_t cb_in(uc_engine *uc, uint32_t port, int size, void *user_data)
{
    pc98_machine_t *m = user_data;
    uint32_t v = pc98_port_in(m, port, size);
    (void)uc;
    v &= (size == 1 ? 0xFFu : 0xFFFFu);
    if (port == 0x90 && m->fdc.latency_enabled && m->fdc.ready_ns > 0 &&
        v == 0x10u && m->worker_in_slice) {
        m->fdc_spin_yield = 1;
        uc_emu_stop(m->uc);
    }
    if (!m->debug_suspended) debug_record(m, DBG_IN, port, v, size, 0);
    count_port_activity(m, port, v, 0);
    check_io_bp(m, port, v, 0);
    return v;
}

static void cb_out(uc_engine *uc, uint32_t port, int size, uint32_t value,
                   void *user_data)
{
    pc98_machine_t *m = user_data;
    uint32_t masked = value & (size == 1 ? 0xFFu : 0xFFFFu);
    (void)uc;
    if (!m->debug_suspended) debug_record(m, DBG_OUT, port, masked, size, 0);
    pc98_port_out(m, port, masked, size);
    count_port_activity(m, port, masked, 1);
    check_io_bp(m, port, masked, 1);
}

void pc98_config_default(pc98_config_t *cfg)
{
    memset(cfg, 0, sizeof(*cfg));
    cfg->a20_enabled = 1;
    cfg->gdc_vsync_period = 200;
    cfg->timer_cpu_hz = 8000000u;
    cfg->prt_ready = 1;
    cfg->gfx_enabled = 1;
    cfg->fd_drives_mask = 0x1u;
    cfg->machine_model = 2; /* PC-9821 256-color / PEGC default */
}

static int cb_ide_rom_wp(uc_engine *uc, uc_mem_type type, uint64_t address,
                         int size, int64_t value, void *user_data);

static pc98_machine_t *init_machine(uc_engine *uc, int owns_uc,
                                    const pc98_config_t *cfg)
{
    pc98_machine_t *m = calloc(1, sizeof(*m));
    if (!m)
        return NULL;
    pthread_mutex_init(&m->beep_lock, NULL);
    if (cfg)
        m->cfg = *cfg;
    else
        pc98_config_default(&m->cfg);
    if (m->cfg.gdc_vsync_period < 1)
        m->cfg.gdc_vsync_period = 1;
    if (m->cfg.timer_cpu_hz < 1)
        m->cfg.timer_cpu_hz = 1;
    m->trace_stop_cs = -1;
    m->trace_stop_ip = -1;
    m->trace_stop_sp = -1;

    m->uc = uc;
    m->owns_uc = owns_uc;
    m->low_buf = calloc(1, LOW_MEM_SIZE);
    m->hole_buf = calloc(1, 0x1000u);
    if (!m->low_buf || !m->hole_buf) {
        pc98_destroy(m);
        return NULL;
    }

    uc_mem_map_ptr(uc, 0, LOW_MEM_SIZE, UC_PROT_ALL, m->low_buf);
    if (m->cfg.ext_mib > 0) {
        size_t ext_bytes = (size_t)m->cfg.ext_mib * 0x100000u;
        m->ext_buf = calloc(1, ext_bytes);
        if (!m->ext_buf) {
            pc98_destroy(m);
            return NULL;
        }
        if (ext_bytes > A20_WIN_SIZE) {
            uc_mem_map_ptr(uc, 0x110000u, ext_bytes - A20_WIN_SIZE,
                           UC_PROT_ALL, m->ext_buf + A20_WIN_SIZE);
        }
    }
    if (m->cfg.a20_enabled) {
        uc_mem_map_ptr(uc, 0x100000u, A20_WIN_SIZE, UC_PROT_ALL, m->low_buf);
        m->a20_alias_mapped = 1;
    } else if (m->ext_buf) {
        uc_mem_map_ptr(uc, 0x100000u, A20_WIN_SIZE, UC_PROT_ALL, m->ext_buf);
        m->ext_low_mapped = 1;
        m->a20_open = 1;
    }

    m->window = 4;
    m->rom_opt_buf = calloc(1, 0x8000u);
    m->rom_bank_buf = calloc(1, 0x18000u);
    if (!m->rom_opt_buf || !m->rom_bank_buf) {
        pc98_destroy(m);
        return NULL;
    }
    /* ROM sockets are read-only on the target hardware; guests that
     * clear memory up to the top of conventional RAM must not erase
     * the option ROM or the banked BIOS image.  Writes to these
     * windows are dropped (cb_ide_rom_wp). */
    uc_mem_unmap(uc, 0xD8000u, 0x8000u);
    uc_mem_unmap(uc, 0xE8000u, 0x18000u);
    if (uc_mem_map_ptr(uc, 0xD8000u, 0x8000u, UC_PROT_READ | UC_PROT_EXEC,
                       m->rom_opt_buf) != UC_ERR_OK ||
        uc_mem_map_ptr(uc, 0xE8000u, 0x18000u, UC_PROT_READ | UC_PROT_EXEC,
                       m->rom_bank_buf) != UC_ERR_OK) {
        pc98_destroy(m);
        return NULL;
    }
    uc_hook_add(uc, &m->h_rom_wp, UC_HOOK_MEM_WRITE_PROT,
                (void *)cb_ide_rom_wp, m, 0xD8000u, 0xFFFFFu);
    m->sys_port_c = 0xFFu;
    m->pit_divisor = 0x10000u;
    m->pit_access = 3;
    m->pit1_divisor = 1229u;
    m->pit1_access = 3;
    m->pit1_ctrl = 0x76;
    m->pit1_wr_lo = 1;
    m->beep_phase = 0;
    m->beep_gate = 0;
    m->beep_ev_gate = 0;
    m->beep_ev_divisor = 1229u;
    m->beep_mix_ns = 0;
    m->beep_ev_head = 0;
    m->beep_ev_tail = 0;
    m->pit_last_ns = vsync_clock_ns();
    m->mouse_last_ns = m->pit_last_ns;
    m->mpu_last_ns = m->pit_last_ns;
    m->mpu_timebase = 120u;
    m->mpu_tempo = 100u;
    m->mpu_cth_rate = 1u;
    /* Genuine 8255 mouse power-on state (NP21W mouseif_reset): port C
     * high, mode 93h, no latched mickeys, all three buttons released. */
    m->mouse_portb = 0x00;
    m->mouse_portc = 0xF0u;
    m->mouse_mode = 0x93u;
    m->mouse_latch_x = -1;
    m->mouse_latch_y = -1;
    atomic_store_explicit(&m->mouse_x, 0, memory_order_relaxed);
    atomic_store_explicit(&m->mouse_y, 0, memory_order_relaxed);
    atomic_store_explicit(&m->mouse_buttons, 0xE0u, memory_order_relaxed);
    m->cal_mode = 0xFF;
    m->dipsw[0] = 0x3Eu;
    m->dipsw[1] = 0x73u;
    m->dipsw[2] = 0x7Bu;
    m->swdip_ctrl = 0xC0u;
    {
        /* Factory-default PC-98 memory switches at A3FE2h + 4n. */
        static const uint8_t def_memsw[8] = {
            0x48u, 0x05u, 0x04u, 0x00u, 0x01u, 0x00u, 0x00u, 0x6Eu
        };
        unsigned i;
        for (i = 0; i < 8; i++)
            uc_mem_write(uc, 0xA3FE2u + 4u * i, &def_memsw[i], 1);
    }
    {
        static const uint8_t init_cal[7] = {0x26, 1, 4, 0x01, 0x00, 0x00, 0x00};
        memcpy(m->cal_time, init_cal, 7);
    }
    m->prt_ready = m->cfg.prt_ready;

    dmac_reset(&m->dmac);
    fdc_reset(&m->fdc);
    {
        unsigned i;
        for (i = 0; i < 4; i++)
            m->fdc.media[i].default_n = 3;
    }
    m->fdc.drives_mask = m->cfg.fd_drives_mask;
    ide_init(&m->ide, m->cfg.ide_present);
    sasi_init(&m->sasi, 0);
    pp1284_init(&m->pp1284, m->cfg.pp1284_present);

    if (m->cfg.gfx_enabled) {
        m->gfx = gfx_create();
        if (m->gfx) {
            if (m->cfg.machine_model < 0 || m->cfg.machine_model > 2)
                m->cfg.machine_model = 2;
            gfx_set_machine_model(m->gfx, m->cfg.machine_model);
            gfx_attach(m->gfx, uc, 0);
            gfx_set_gaiji(m->gfx, m->gaiji, GAIJI_SIZE);
        }
    }

    uc_hook_add(uc, &m->h_mem_invalid, UC_HOOK_MEM_INVALID,
                (void *)cb_mem_invalid, m, 1, 0);
    uc_hook_add(uc, &m->h_intr, UC_HOOK_INTR, (void *)cb_intr, m, 1, 0);
    uc_hook_add(uc, &m->h_in, UC_HOOK_INSN, (void *)cb_in, m,
                1, 0, UC_X86_INS_IN);
    uc_hook_add(uc, &m->h_out, UC_HOOK_INSN, (void *)cb_out, m,
                1, 0, UC_X86_INS_OUT);
    uc_hook_add(uc, &m->h_rep_block, UC_HOOK_BLOCK,
                (void *)cb_rep_block, m, 1, 0);
    uc_context_alloc(uc, &m->excp_ctx);

    {
        /* Advertise an 80387/486+ x87 FPU via CR0.ET (bit 4). */
        uint32_t cr0 = 0;
        uc_reg_read(uc, UC_X86_REG_CR0, &cr0);
        if (!(cr0 & 0x10u)) {
            cr0 |= 0x10u;
            uc_reg_write(uc, UC_X86_REG_CR0, &cr0);
        }
    }

    pthread_mutex_init(&m->emu_lock, NULL);
    pthread_mutex_init(&m->render_lock, NULL);
    pthread_cond_init(&m->worker_cond, NULL);
    atomic_init(&m->emu_waiters, 0);
    atomic_init(&m->emu_contended, 0);
    m->gfx_snap = malloc(gfx_snapshot_size());
    m->tvram_snap = (uint8_t *)malloc(0x4000u);

    return m;
}

pc98_machine_t *pc98_attach(void *uc_engine_handle, const pc98_config_t *cfg)
{
    if (!uc_engine_handle)
        return NULL;
    return init_machine((uc_engine *)uc_engine_handle, 0, cfg);
}

pc98_machine_t *pc98_create_standalone(const pc98_config_t *cfg)
{
    uc_engine *uc = NULL;
    pc98_machine_t *m;
    if (uc_open(UC_ARCH_X86, UC_MODE_16, &uc) != UC_ERR_OK || !uc)
        return NULL;
    m = init_machine(uc, 1, cfg);
    if (!m)
        uc_close(uc);
    return m;
}

void pc98_destroy(pc98_machine_t *m)
{
    if (!m)
        return;
    if (m->worker_started) {
        atomic_store(&m->worker_exit, 1);
        atomic_store(&m->worker_running, 0);
        atomic_fetch_add(&m->emu_contended, 1);
        pthread_mutex_lock(&m->emu_lock);
        atomic_fetch_sub(&m->emu_contended, 1);
        pthread_cond_broadcast(&m->worker_cond);
        pthread_mutex_unlock(&m->emu_lock);
        pthread_join(m->worker_thread, NULL);
        m->worker_started = 0;
    }
    pthread_cond_destroy(&m->worker_cond);
    pthread_mutex_destroy(&m->beep_lock);
    pthread_mutex_destroy(&m->render_lock);
    pthread_mutex_destroy(&m->emu_lock);
    for (int i = 0; i < 9; i++) debug_free(m->slots[i]);
    free(m->gfx_snap);
    free(m->tvram_snap);
    opna_destroy(m->opna);
    sb16_destroy(m->sb16);
    if (m->excp_ctx) {
        uc_context_free(m->excp_ctx);
        m->excp_ctx = NULL;
    }
    if (m->owns_uc && m->uc)
        uc_close(m->uc);
    if (m->gfx)
        gfx_destroy(m->gfx);
    fdc_clear_media(&m->fdc);
    free(m->fdc.data_out);
    free(m->fdc.data_in);
    ide_drive_close(&m->ide.drive[0]);
    ide_drive_close(&m->ide.drive[1]);
    sasi_close_image(&m->sasi);
    free(m->cmt.stream);
    free(m->cmt.tx);
    free(m->cmt.latches);
    free(m->font);
    free(m->kbd_rx);
    free(m->com_rx);
    free(m->prt_data);
    free(m->stop_addrs);
    free(m->port_log);
    free(m->serial_ring);
    free(m->bp_addrs);
    free(m->bp_hooks);
    free(m->io_bps);
    free(m->wps);
    free(m->history);
    free(m->trace_ring);
    free(m->int_ring);
    free(m->hole_pages);
    free(m->hole_buf);
    free(m->rom_opt_buf);
    free(m->rom_sasi_buf);
    free(m->rom_bank_buf);
    free(m->ext_buf);
    free(m->low_buf);
    free(m);
}

void *pc98_uc(pc98_machine_t *m) { return m ? m->uc : NULL; }
void *pc98_gfx(pc98_machine_t *m) { return m ? m->gfx : NULL; }

void pc98_set_port_callbacks(pc98_machine_t *m, pc98_port_in_cb in_cb,
                             pc98_port_out_cb out_cb, void *user_data)
{
    if (!m) return;
    m->ext_in_cb = in_cb;
    m->ext_out_cb = out_cb;
    m->ext_cb_ud = user_data;
}

int pc98_load_bank(pc98_machine_t *m, int bank_idx, const uint8_t *data,
                   uint32_t len)
{
    uint32_t n;
    if (!m || bank_idx < 0 || bank_idx >= N_BANKS || !data)
        return -1;
    memset(m->banks[bank_idx], 0, BANK_SIZE);
    n = len < BANK_SIZE ? len : BANK_SIZE;
    memcpy(m->banks[bank_idx], data, n);
    if (bank_idx == 5 || bank_idx == 6) {
        if (m->rom_bank_buf)
            memcpy(m->rom_bank_buf + (uint32_t)(bank_idx - 5) * BANK_SIZE,
                   m->banks[bank_idx], BANK_SIZE);
    } else if (bank_idx == m->window) {
        if (m->rom_bank_buf)
            memcpy(m->rom_bank_buf + 0x10000u, m->banks[bank_idx], BANK_SIZE);
    }
    return 0;
}

void pc98_set_window(pc98_machine_t *m, int bank_idx)
{
    if (!m || bank_idx < 0 || bank_idx >= N_BANKS)
        return;
    m->window = bank_idx;
    if (m->rom_bank_buf)
        memcpy(m->rom_bank_buf + 0x10000u, m->banks[bank_idx], BANK_SIZE);
    uc_ctl_flush_tb(m->uc);
}

int pc98_get_window(const pc98_machine_t *m) { return m ? m->window : 4; }

/* Writes into the read-only option-ROM window are dropped, the way a
 * real ROM socket ignores them; VZ clears memory up to the top and
 * would otherwise erase the IDE ROM image underneath it. */
static int cb_ide_rom_wp(uc_engine *uc, uc_mem_type type, uint64_t address,
                         int size, int64_t value, void *user_data)
{
    (void)uc; (void)type; (void)address; (void)size; (void)value;
    (void)user_data;
    return 1;
}

int pc98_load_ide_rom(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    if (!m || !data || len == 0 || !m->rom_opt_buf)
        return -1;
    if (len > 0x8000u)
        len = 0x8000u;
    memset(m->rom_opt_buf, 0, 0x8000u);
    memcpy(m->rom_opt_buf, data, len);
    return 0;
}

int pc98_load_sasi_rom(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    if (!m || !data || len == 0)
        return -1;
    if (!m->rom_sasi_buf) {
        m->rom_sasi_buf = calloc(1, 0x2000u);
        if (!m->rom_sasi_buf)
            return -1;
        uc_mem_unmap(m->uc, 0xD0000u, 0x2000u);
        if (uc_mem_map_ptr(m->uc, 0xD0000u, 0x2000u, UC_PROT_READ | UC_PROT_EXEC,
                           m->rom_sasi_buf) != UC_ERR_OK)
            return -1;
        uc_hook_add(m->uc, &m->h_sasi_rom_wp, UC_HOOK_MEM_WRITE_PROT,
                    (void *)cb_ide_rom_wp, m, 0xD0000u, 0xD1FFFu);
    }
    if (len > 0x2000u)
        len = 0x2000u;
    memset(m->rom_sasi_buf, 0, 0x2000u);
    memcpy(m->rom_sasi_buf, data, len);
    return 0;
}

int pc98_load_font(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    uint8_t *copy;
    if (!m || !data || len == 0)
        return -1;
    copy = malloc(len);
    if (!copy)
        return -1;
    memcpy(copy, data, len);
    free(m->font);
    m->font = copy;
    m->font_len = len;
    return 0;
}

void pc98_fdc_clear_media(pc98_machine_t *m)
{
    if (m)
        fdc_clear_media(&m->fdc);
}

void pc98_fdc_clear_media_drive(pc98_machine_t *m, int drive_id)
{
    if (m && drive_id >= 1 && drive_id <= 4)
        fd_media_clear(&m->fdc.media[drive_id - 1]);
}

static int raw_fd_fallback_geometry(uint32_t len, uint16_t *bps,
                                    uint16_t *spt, uint16_t *heads,
                                    uint32_t *total_sectors)
{
    static const struct {
        uint32_t size;
        uint16_t bps;
        uint16_t spt;
        uint16_t heads;
        uint32_t total;
    } presets[] = {
        { 1261568u, 1024u,  8u, 2u, 1232u }, /* PC-98 2HD (77/2/8/1024) */
        { 1474560u,  512u, 18u, 2u, 2880u }, /* 2HD 1.44M (80/2/18/512) */
        { 1228800u,  512u, 15u, 2u, 2400u }, /* 2HC 1.2M  (80/2/15/512) */
        {  737280u,  512u,  9u, 2u, 1440u }, /* 2DD 720K  (80/2/9/512)  */
        {  655360u,  512u,  8u, 2u, 1280u }, /* 2DD 640K  (80/2/8/512)  */
    };
    size_t i;
    for (i = 0; i < sizeof(presets) / sizeof(presets[0]); i++) {
        if (len == presets[i].size) {
            *bps = presets[i].bps;
            *spt = presets[i].spt;
            *heads = presets[i].heads;
            *total_sectors = presets[i].total;
            return 0;
        }
    }
    return -1;
}

static int fdc_load_raw_media(fd_media_t *media, const uint8_t *data,
                              uint32_t len, uint16_t *out_bps,
                              uint8_t *out_spt, uint8_t *out_heads,
                              uint16_t *out_cyls)
{
    uint16_t bps, bpb_total, heads, spt;
    uint32_t total_sectors, n_cyls, idx;
    uint8_t n_code;
    if (!media || !data || len < 512)
        return -1;
    bps = (uint16_t)(data[0x0B] | (data[0x0C] << 8));
    bpb_total = (uint16_t)(data[0x13] | (data[0x14] << 8));
    spt = (uint16_t)(data[0x18] | (data[0x19] << 8));
    heads = (uint16_t)(data[0x1A] | (data[0x1B] << 8));
    if ((bps != 128 && bps != 256 && bps != 512 && bps != 1024) ||
        spt == 0 || (heads != 1 && heads != 2)) {
        if (raw_fd_fallback_geometry(len, &bps, &spt, &heads,
                                     &total_sectors) != 0)
            return -1;
    } else {
        total_sectors = bpb_total ? bpb_total : (len / bps);
    }
    if (total_sectors == 0 || (uint64_t)total_sectors * bps > len)
        return -1;
    n_code = sector_n_from_len(bps);
    fd_media_clear(media);
    media->default_n = n_code;
    for (idx = 0; idx < total_sectors; idx++) {
        uint8_t c = (uint8_t)(idx / ((uint32_t)spt * heads));
        uint32_t rem = idx % ((uint32_t)spt * heads);
        uint8_t h = (uint8_t)(rem / spt);
        uint8_t r = (uint8_t)(rem % spt + 1u);
        if (fdc_put_sector_at(media, c, h, r, data + idx * bps, bps,
                              idx * bps) != 0)
            return -1;
    }
    n_cyls = (total_sectors + (uint32_t)spt * heads - 1u) /
             ((uint32_t)spt * heads);
    if (out_bps) *out_bps = bps;
    if (out_spt) *out_spt = (uint8_t)spt;
    if (out_heads) *out_heads = (uint8_t)heads;
    if (out_cyls) *out_cyls = (uint16_t)n_cyls;
    return 0;
}

int pc98_fdc_load_raw(pc98_machine_t *m, const uint8_t *data, uint32_t len,
                      uint16_t *out_bps, uint8_t *out_spt, uint8_t *out_heads,
                      uint16_t *out_cyls)
{
    return m ? fdc_load_raw_media(&m->fdc.media[0], data, len, out_bps,
                                  out_spt, out_heads, out_cyls) : -1;
}

static uint32_t read_le32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int fdc_load_fdi_media(fd_media_t *media, const uint8_t *data,
                              uint32_t len)
{
    uint32_t hdr_size, data_size, bps, spt, heads, cyls, total, idx;
    if (!media || !data || len < 4096u)
        return -1;
    hdr_size = read_le32(data + 0x08);
    data_size = read_le32(data + 0x0C);
    bps = read_le32(data + 0x10);
    spt = read_le32(data + 0x14);
    heads = read_le32(data + 0x18);
    cyls = read_le32(data + 0x1C);
    if (hdr_size < 32u || hdr_size > len)
        return -1;
    if ((bps != 128u && bps != 256u && bps != 512u && bps != 1024u) ||
        spt == 0 || (heads != 1u && heads != 2u) || cyls == 0)
        return -1;
    total = cyls * heads * spt;
    if ((uint64_t)hdr_size + (uint64_t)total * bps > len)
        return -1;
    (void)data_size;
    fd_media_clear(media);
    media->default_n = sector_n_from_len(bps);
    for (idx = 0; idx < total; idx++) {
        uint8_t c = (uint8_t)(idx / (spt * heads));
        uint32_t rem = idx % (spt * heads);
        uint8_t h = (uint8_t)(rem / spt);
        uint8_t r = (uint8_t)(rem % spt + 1u);
        if (fdc_put_sector_at(media, c, h, r,
                              data + hdr_size + idx * bps, (uint16_t)bps,
                              hdr_size + idx * bps) != 0)
            return -1;
    }
    return 0;
}

int pc98_fdc_load_fdi(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    return m ? fdc_load_fdi_media(&m->fdc.media[0], data, len) : -1;
}

static int fdc_load_d88_media(fd_media_t *media, const uint8_t *data,
                              uint32_t len)
{
    uint32_t disk_size, t;
    uint8_t max_n = 0;
    if (!media || !data || len < 0x2B0u)
        return -1;
    disk_size = read_le32(data + 0x1C);
    if (disk_size == 0 || disk_size > len)
        disk_size = len;
    fd_media_clear(media);
    for (t = 0; t < 164u; t++) {
        uint32_t off = read_le32(data + 0x20u + t * 4u);
        uint16_t n_sec, i;
        if (off == 0)
            continue;
        if (off + 16u > disk_size)
            return -1;
        n_sec = (uint16_t)(data[off + 4] | (data[off + 5] << 8));
        for (i = 0; i < n_sec; i++) {
            uint8_t c, h, r, n;
            uint16_t dsize;
            if (off + 16u > disk_size)
                return -1;
            c = data[off + 0];
            h = data[off + 1];
            r = data[off + 2];
            n = data[off + 3];
            dsize = (uint16_t)(data[off + 14] | (data[off + 15] << 8));
            if (dsize == 0)
                dsize = (uint16_t)(128u << (n & 7u));
            off += 16u;
            if (off + dsize > disk_size)
                return -1;
            if (fdc_put_sector_track_at(media, (uint8_t)t, c, h, r,
                                        data + off, dsize, off) != 0)
                return -1;
            if (n > max_n)
                max_n = n;
            off += dsize;
        }
    }
    if (media->n_sectors == 0)
        return -1;
    media->default_n = max_n;
    return 0;
}

int pc98_fdc_load_d88(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    return m ? fdc_load_d88_media(&m->fdc.media[0], data, len) : -1;
}

static int fdc_load_nfd_media(fd_media_t *media, const uint8_t *data,
                              uint32_t len)
{
    uint32_t hdr_size;
    uint8_t max_n = 0;
    if (!media || !data || len < 0x120u)
        return -1;
    if (memcmp(data, "T98FDDIMAGE.R0", 14) == 0) {
        uint32_t data_off, max_entries, i;
        hdr_size = read_le32(data + 0x110u);
        if (hdr_size < 0x120u || hdr_size > len)
            return -1;
        data_off = hdr_size;
        max_entries = (hdr_size - 0x120u) / 16u;
        if (max_entries > 164u * 26u)
            max_entries = 164u * 26u;
        fd_media_clear(media);
        for (i = 0; i < max_entries; i++) {
            const uint8_t *ent = data + 0x120u + i * 16u;
            uint8_t c = ent[0], h = ent[1], r = ent[2], n = ent[3];
            uint16_t sz;
            if (c == 0xFFu || (c == 0u && h == 0u && r == 0u && n == 0u))
                continue;
            sz = (uint16_t)(128u << (n & 7u));
            if ((uint64_t)data_off + sz > len)
                return -1;
            if (fdc_put_sector_track_at(media, (uint8_t)(i / 26u), c, h, r,
                                        data + data_off, sz, data_off) != 0)
                return -1;
            if (n > max_n)
                max_n = n;
            data_off += sz;
        }
        if (media->n_sectors == 0)
            return -1;
        media->default_n = max_n;
        return 0;
    }
    if (memcmp(data, "T98FDDIMAGE.R1", 14) == 0) {
        uint32_t t;
        hdr_size = read_le32(data + 0x110u);
        if (hdr_size < 0x120u + 164u * 4u || hdr_size > len)
            return -1;
        fd_media_clear(media);
        for (t = 0; t < 164u; t++) {
            uint32_t toff = read_le32(data + 0x120u + t * 4u);
            uint16_t n_sec, n_diag, i;
            uint32_t data_off;
            if (toff == 0)
                continue;
            if (toff + 16u > len)
                return -1;
            n_sec = (uint16_t)(data[toff + 0] | (data[toff + 1] << 8));
            n_diag = (uint16_t)(data[toff + 2] | (data[toff + 3] << 8));
            data_off = toff + 16u + (uint32_t)(n_sec + n_diag) * 16u;
            if (data_off > len)
                return -1;
            for (i = 0; i < n_sec; i++) {
                const uint8_t *ent = data + toff + 16u + i * 16u;
                uint8_t c = ent[0], h = ent[1], r = ent[2], n = ent[3];
                uint16_t sz = (uint16_t)(128u << (n & 7u));
                if ((uint64_t)data_off + sz > len)
                    return -1;
                if (fdc_put_sector_track_at(media, (uint8_t)t, c, h, r,
                                            data + data_off, sz, data_off) != 0)
                    return -1;
                if (n > max_n)
                    max_n = n;
                data_off += sz;
            }
        }
        if (media->n_sectors == 0)
            return -1;
        media->default_n = max_n;
        return 0;
    }
    return -1;
}

int pc98_fdc_load_nfd(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    return m ? fdc_load_nfd_media(&m->fdc.media[0], data, len) : -1;
}

static int str_ends_ci(const char *s, const char *suf)
{
    size_t ls = strlen(s), lf = strlen(suf);
    size_t i;
    if (ls < lf) return 0;
    for (i = 0; i < lf; i++) {
        if (tolower((unsigned char)s[ls - lf + i]) !=
            tolower((unsigned char)suf[i]))
            return 0;
    }
    return 1;
}

int pc98_fdc_load_file_drive(pc98_machine_t *m, int drive_id,
                             const char *path)
{
    FILE *fp;
    long sz;
    uint8_t *buf;
    int rc;
    fd_media_t *media;
    if (!m || !path || drive_id < 1 || drive_id > 4)
        return -1;
    media = &m->fdc.media[drive_id - 1];
    fp = pc98_fopen_utf8(path, "rb");
    if (!fp)
        return -1;
    if (fseek(fp, 0, SEEK_END) != 0 || (sz = ftell(fp)) <= 0) {
        fclose(fp);
        return -1;
    }
    rewind(fp);
    buf = malloc((size_t)sz);
    if (!buf) {
        fclose(fp);
        return -1;
    }
    if (fread(buf, 1, (size_t)sz, fp) != (size_t)sz) {
        free(buf);
        fclose(fp);
        return -1;
    }
    fclose(fp);
    if (str_ends_ci(path, ".fdi"))
        rc = fdc_load_fdi_media(media, buf, (uint32_t)sz);
    else if (str_ends_ci(path, ".d88"))
        rc = fdc_load_d88_media(media, buf, (uint32_t)sz);
    else if (str_ends_ci(path, ".nfd"))
        rc = fdc_load_nfd_media(media, buf, (uint32_t)sz);
    else
        rc = fdc_load_raw_media(media, buf, (uint32_t)sz,
                                NULL, NULL, NULL, NULL);
    free(buf);
    if (rc == 0) {
        snprintf(media->img_path, sizeof(media->img_path), "%s", path);
        media->dirty = 0;
        media->write_protected = 1;
    }
    return rc;
}

int pc98_fdc_load_file(pc98_machine_t *m, const char *path)
{
    return pc98_fdc_load_file_drive(m, 1, path);
}

int pc98_fdc_set_sector(pc98_machine_t *m, uint8_t c, uint8_t h, uint8_t r,
                        const uint8_t *data, uint32_t len)
{
    if (!m || !data || len > 0xFFFFu)
        return -1;
    return fdc_put_sector(&m->fdc.media[0], c, h, r, data, (uint16_t)len);
}

int pc98_fdc_get_sector(const pc98_machine_t *m, uint8_t c, uint8_t h,
                        uint8_t r, uint8_t *out, uint32_t cap)
{
    fd_sector_t *s;
    uint32_t n;
    if (!m || !out)
        return -1;
    s = fdc_find_sector(&m->fdc.media[0], c, h, r);
    if (!s)
        return -1;
    n = s->len < cap ? s->len : cap;
    memcpy(out, s->data, n);
    return (int)s->len;
}

void pc98_fdc_set_default_n(pc98_machine_t *m, uint8_t n)
{
    if (m) m->fdc.media[0].default_n = n;
}

void pc98_fdc_set_drives_mask(pc98_machine_t *m, uint32_t mask)
{
    if (m) m->fdc.drives_mask = mask;
}

uint32_t pc98_fdc_get_drives_mask(const pc98_machine_t *m)
{
    return m ? m->fdc.drives_mask : 0;
}

void pc98_fdc_set_write_protect(pc98_machine_t *m, int wp)
{
    pc98_fdc_set_write_protect_drive(m, 1, wp);
}

int pc98_fdc_get_write_protect(const pc98_machine_t *m)
{
    return pc98_fdc_get_write_protect_drive(m, 1);
}

int pc98_fdc_is_dirty(const pc98_machine_t *m)
{
    return pc98_fdc_is_dirty_drive(m, 1);
}

void pc98_fdc_set_write_protect_drive(pc98_machine_t *m, int drive_id, int wp)
{
    if (m && drive_id >= 1 && drive_id <= 4)
        m->fdc.media[drive_id - 1].write_protected = wp ? 1 : 0;
}

int pc98_fdc_get_write_protect_drive(const pc98_machine_t *m, int drive_id)
{
    return (m && drive_id >= 1 && drive_id <= 4)
        ? m->fdc.media[drive_id - 1].write_protected : 1;
}

void pc98_set_fdd_latency(pc98_machine_t *m, int enabled)
{
    if (!m)
        return;
    m->fdc.latency_enabled = enabled ? 1 : 0;
    if (!m->fdc.latency_enabled)
        m->fdc.ready_ns = 0;
}

int pc98_get_fdd_latency(const pc98_machine_t *m)
{
    return m ? m->fdc.latency_enabled : 0;
}

int pc98_fdc_is_dirty_drive(const pc98_machine_t *m, int drive_id)
{
    return (m && drive_id >= 1 && drive_id <= 4)
        ? m->fdc.media[drive_id - 1].dirty : 0;
}

static int fdc_save_media_file(fd_media_t *media, const char *path_or_null)
{
    const char *target;
    FILE *fp;
    size_t i;
    int err = 0;
    if (!media || !media->has_media)
        return -1;
    target = (path_or_null && path_or_null[0]) ? path_or_null : media->img_path;
    if (!target || !target[0])
        return -1;
    fp = pc98_fopen_utf8(target, "r+b");
    if (!fp)
        return -1;
    for (i = 0; i < media->n_sectors; i++) {
        const fd_sector_t *s = &media->sectors[i];
        if (s->img_offset == 0xFFFFFFFFu || !s->data || s->len == 0)
            continue;
        if (fseek(fp, (long)s->img_offset, SEEK_SET) != 0 ||
            fwrite(s->data, 1, s->len, fp) != s->len) {
            err = 1;
            break;
        }
    }
    if (fflush(fp) != 0)
        err = 1;
    if (fclose(fp) != 0)
        err = 1;
    if (err)
        return -1;
    if (!path_or_null || !path_or_null[0] || strcmp(target, media->img_path) == 0)
        media->dirty = 0;
    return 0;
}

int pc98_fdc_save_file_drive(pc98_machine_t *m, int drive_id,
                             const char *path_or_null)
{
    if (!m || drive_id < 1 || drive_id > 4)
        return -1;
    return fdc_save_media_file(&m->fdc.media[drive_id - 1], path_or_null);
}

int pc98_fdc_save_file(pc98_machine_t *m, const char *path_or_null)
{
    return pc98_fdc_save_file_drive(m, 1, path_or_null);
}

void pc98_cmt_set_stream(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    if (!m) return;
    free(m->cmt.stream);
    m->cmt.stream = NULL;
    m->cmt.stream_len = 0;
    m->cmt.pos = 0;
    if (data && len) {
        m->cmt.stream = malloc(len);
        if (m->cmt.stream) {
            memcpy(m->cmt.stream, data, len);
            m->cmt.stream_len = len;
        }
    }
}

uint32_t pc98_cmt_get_tx(const pc98_machine_t *m, uint8_t *out, uint32_t cap)
{
    uint32_t n;
    if (!m) return 0;
    if (!out || cap == 0) return m->cmt.tx_len;
    n = m->cmt.tx_len < cap ? m->cmt.tx_len : cap;
    memcpy(out, m->cmt.tx, n);
    return m->cmt.tx_len;
}

uint32_t pc98_cmt_get_latches(const pc98_machine_t *m, uint8_t *out,
                              uint32_t cap)
{
    uint32_t n;
    if (!m) return 0;
    if (!out || cap == 0) return m->cmt.latches_len;
    n = m->cmt.latches_len < cap ? m->cmt.latches_len : cap;
    memcpy(out, m->cmt.latches, n);
    return m->cmt.latches_len;
}

static void queue_push(uint8_t **buf, uint32_t *head, uint32_t *len,
                       uint32_t *cap, const uint8_t *data, uint32_t n)
{
    uint32_t i;
    if (*len + n > *cap) {
        uint32_t ncap = *cap ? *cap : 256;
        uint8_t *nb;
        while (ncap < *len + n) ncap *= 2;
        nb = malloc(ncap);
        if (!nb) return;
        for (i = 0; i < *len; i++)
            nb[i] = (*buf)[(*head + i) % *cap];
        free(*buf);
        *buf = nb;
        *head = 0;
        *cap = ncap;
    }
    for (i = 0; i < n; i++)
        (*buf)[(*head + *len + i) % *cap] = data[i];
    *len += n;
}

void pc98_kbd_push(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    if (m && data && len)
        queue_push(&m->kbd_rx, &m->kbd_head, &m->kbd_len, &m->kbd_cap,
                   data, len);
}

void pc98_kbd_clear(pc98_machine_t *m)
{
    if (m) { m->kbd_head = 0; m->kbd_len = 0; }
}

uint32_t pc98_kbd_len(const pc98_machine_t *m) { return m ? m->kbd_len : 0; }

uint32_t pc98_kbd_peek(const pc98_machine_t *m, uint8_t *out, uint32_t cap)
{
    uint32_t i, n;
    if (!m || !out || !cap || !m->kbd_rx || !m->kbd_cap)
        return 0;
    n = m->kbd_len < cap ? m->kbd_len : cap;
    for (i = 0; i < n; i++)
        out[i] = m->kbd_rx[(m->kbd_head + i) % m->kbd_cap];
    return n;
}

void pc98_kbd_get_state(const pc98_machine_t *m, uint8_t *out_repeat_cfg,
                        uint8_t *out_leds)
{
    if (out_repeat_cfg)
        *out_repeat_cfg = m ? m->kbd_repeat_cfg : 0;
    if (out_leds)
        *out_leds = m ? m->kbd_leds : 0;
}

void pc98_com_push(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    if (m && data && len)
        queue_push(&m->com_rx, &m->com_head, &m->com_len, &m->com_cap,
                   data, len);
}

void pc98_com_clear(pc98_machine_t *m)
{
    if (m) { m->com_head = 0; m->com_len = 0; }
}

uint32_t pc98_prt_get_data(const pc98_machine_t *m, uint8_t *out, uint32_t cap)
{
    uint32_t n;
    if (!m) return 0;
    if (!out || cap == 0) return m->prt_len;
    n = m->prt_len < cap ? m->prt_len : cap;
    memcpy(out, m->prt_data, n);
    return m->prt_len;
}

void pc98_prt_set_ready(pc98_machine_t *m, int ready)
{
    if (m) m->prt_ready = ready;
}

void pc98_set_cal_time(pc98_machine_t *m, const uint8_t time7[7])
{
    if (m && time7) {
        memcpy(m->cal_time, time7, 7);
        m->cal_pinned = 1;
    }
}

void pc98_set_cal_mode(pc98_machine_t *m, uint8_t mode)
{
    if (m) m->cal_mode = mode;
}

uint8_t pc98_get_cal_mode(const pc98_machine_t *m)
{
    return m ? m->cal_mode : 0xFF;
}

void pc98_set_a20(pc98_machine_t *m, int enable)
{
    size_t i, kept;
    if (!m || !m->cfg.a20_enabled)
        return;
    enable = enable ? 1 : 0;
    if (enable == m->a20_open)
        return;
    m->a20_open = enable;
    if (enable) {
        if (m->a20_alias_mapped) {
            uc_mem_unmap(m->uc, 0x100000u, A20_WIN_SIZE);
            m->a20_alias_mapped = 0;
        }
        if (m->ext_buf && !m->ext_low_mapped) {
            uc_mem_map_ptr(m->uc, 0x100000u, A20_WIN_SIZE, UC_PROT_ALL,
                           m->ext_buf);
            m->ext_low_mapped = 1;
        }
    } else {
        if (m->ext_low_mapped) {
            uc_mem_unmap(m->uc, 0x100000u, A20_WIN_SIZE);
            m->ext_low_mapped = 0;
        }
        kept = 0;
        for (i = 0; i < m->n_hole_pages; i++) {
            uint32_t p = m->hole_pages[i];
            if (p >= 0x100000u && p < 0x110000u)
                uc_mem_unmap(m->uc, p, 0x1000u);
            else
                m->hole_pages[kept++] = p;
        }
        m->n_hole_pages = kept;
        if (!m->a20_alias_mapped) {
            uc_mem_map_ptr(m->uc, 0x100000u, A20_WIN_SIZE, UC_PROT_ALL,
                           m->low_buf);
            m->a20_alias_mapped = 1;
        }
    }
}

int pc98_get_a20(const pc98_machine_t *m) { return m ? m->a20_open : 0; }

int pc98_mem_read(pc98_machine_t *m, uint32_t phys, uint8_t *out, uint32_t len)
{
    if (!m || !out) return -1;
    return uc_mem_read(m->uc, phys, out, len) == UC_ERR_OK ? 0 : -1;
}

int pc98_mem_write(pc98_machine_t *m, uint32_t phys, const uint8_t *data,
                   uint32_t len)
{
    if (!m || !data) return -1;
    return uc_mem_write(m->uc, phys, data, len) == UC_ERR_OK ? 0 : -1;
}

int pc98_reg_read(pc98_machine_t *m, int reg_id, uint32_t *out)
{
    if (!m || !out) return -1;
    *out = 0;
    return uc_reg_read(m->uc, reg_id, out) == UC_ERR_OK ? 0 : -1;
}

int pc98_reg_write(pc98_machine_t *m, int reg_id, uint32_t val)
{
    if (!m) return -1;
    return uc_reg_write(m->uc, reg_id, &val) == UC_ERR_OK ? 0 : -1;
}

void pc98_set_stop_addrs(pc98_machine_t *m, const uint32_t *addrs, uint32_t count)
{
    if (!m) return;
    free(m->stop_addrs);
    m->stop_addrs = NULL;
    m->n_stop_addrs = 0;
    if (addrs && count) {
        m->stop_addrs = malloc(count * sizeof(uint32_t));
        if (m->stop_addrs) {
            memcpy(m->stop_addrs, addrs, count * sizeof(uint32_t));
            m->n_stop_addrs = count;
        }
    }
    update_code_hook(m);
}

void pc98_set_magic_stop(pc98_machine_t *m, int enable, uint32_t phys_addr)
{
    if (!m) return;
    m->stop_on_magic = enable ? 1 : 0;
    m->magic_phys = phys_addr;
    update_code_hook(m);
}

int pc98_was_stopped(const pc98_machine_t *m) { return m ? m->was_stopped : 0; }
uint32_t pc98_stopped_addr(const pc98_machine_t *m) { return m ? m->stopped_addr : 0; }
int pc98_stopped_magic(const pc98_machine_t *m) { return m ? m->stopped_magic : 0; }

static uint64_t timer_interval(const pc98_machine_t *m)
{
    uint64_t v = ((uint64_t)m->cfg.timer_cpu_hz * m->pit_divisor) / 2457600ULL;
    return v ? v : 1ULL;
}

static uint64_t timer_interval_ns(pc98_machine_t *m)
{
    uint8_t clk = 0;
    uint64_t pit_hz;
    uc_mem_read(m->uc, 0x0501u, &clk, 1);
    m->sys_clk_501 = clk;
    pit_hz = (clk & 0x80u) ? 1996800ULL : 2457600ULL;
    uint64_t ns = ((uint64_t)m->pit_divisor * 1000000000ULL) / pit_hz;
    return ns ? ns : 1ULL;
}

static void apply_soft_reset(pc98_machine_t *m);
static void apply_pm_ss_fixup(pc98_machine_t *m);
static void clear_unicorn_old_exception(pc98_machine_t *m);
static int is_in_irq_shadow(pc98_machine_t *m);

static uint32_t pic_irq_vec(const pc98_machine_t *m, int pic_idx, uint32_t ir)
{
    uint32_t base = m->pic[pic_idx].has_base
        ? (uint32_t)(m->pic[pic_idx].base & 0xF8u)
        : (pic_idx == 0 ? 0x08u : 0x10u);
    return (base + (ir & 7u)) & 0xFFu;
}

static void deliver_hw_irq(pc98_machine_t *m, uint32_t vec)
{
    m->in_hw_irq = 1;
    cb_intr(m->uc, vec, m);
    m->in_hw_irq = 0;
    if (m->pm_ss_fixup)
        apply_pm_ss_fixup(m);
}

static int insn_creates_irq_shadow(pc98_machine_t *m, uint64_t lin_pc)
{
    uint8_t buf[8];
    uint32_t i = 0;
    if (uc_mem_read(m->uc, lin_pc, buf, sizeof(buf)) != UC_ERR_OK)
        return 0;
    while (i < sizeof(buf)) {
        uint8_t b = buf[i++];
        if (b == 0x26u || b == 0x2Eu || b == 0x36u || b == 0x3Eu ||
            b == 0x64u || b == 0x65u || b == 0x66u || b == 0x67u)
            continue;
        if (b == 0xFBu || b == 0x17u) /* STI or POP SS */
            return 1;
        if (b == 0x8Eu && i < sizeof(buf) && ((buf[i] >> 3) & 7u) == 2u) /* MOV SS, r/m */
            return 1;
        return 0;
    }
    return 0;
}

static int wait_for_if(pc98_machine_t *m)
{
    uint32_t eflags = 0;
    int i;
    if (m->pm_ss_fixup)
        apply_pm_ss_fixup(m);
    uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
    if ((eflags & 0x200u) && !is_in_irq_shadow(m))
        return 1;
    for (i = 0; i < 512; i++) {
        uint64_t pc_before;
        int shadowed;
        if (m->worker_in_slice &&
            atomic_load_explicit(&m->emu_contended, memory_order_relaxed) > 0)
            return 0;
        pc_before = pc98_current_pc(m);
        shadowed = insn_creates_irq_shadow(m, pc_before);
        uc_emu_start(m->uc, pc_before, 0, 0, 1);
        if (m->clear_old_excp)
            clear_unicorn_old_exception(m);
        if (m->soft_reset_pending)
            apply_soft_reset(m);
        if (m->pm_ss_fixup)
            apply_pm_ss_fixup(m);
        if (m->was_stopped)
            return 0;
        if (shadowed)
            continue;
        uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
        if ((eflags & 0x200u) && !is_in_irq_shadow(m))
            return 1;
    }
    return 0;
}

static void try_irq0(pc98_machine_t *m)
{
    uint16_t ivt[2];
    if (!m->cfg.timer_irq || m->timer_suspend || !m->irq0_pending ||
        m->irq0_in_service)
        return;
    if (!m->pic[0].has_mask || (m->pic[0].mask & 0x01u))
        return;
    if (!wait_for_if(m))
        return;
    {
        uint32_t cr0 = 0;
        uint32_t vec = pic_irq_vec(m, 0, 0);
        uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
        if (!(cr0 & 1u)) {
            uc_mem_read(m->uc, 4u * vec, ivt, 4);
            if (ivt[0] == 0 && ivt[1] == 0)
                return;
        }
        m->diag_irq0++;
        deliver_hw_irq(m, vec);
    }
    m->irq0_in_service = 1;
    m->irq0_pending = 0;
    m->timer_ticks++;
}

static void try_irq1(pc98_machine_t *m)
{
    if (!m || m->kbd_len == 0 || (m->pic[0].mask & 0x02u))
        return;
    if (!wait_for_if(m))
        return;
    m->diag_irq1++;
    deliver_hw_irq(m, pic_irq_vec(m, 0, 1));
}

static int slave_pic_in_service(const pc98_machine_t *m)
{
    return m->fdc_slave_isr || m->opna_slave_isr || m->mouse_slave_isr ||
           m->fdc_master_isr || m->opna_master_isr || m->mouse_master_isr;
}

static void mouseif_try_irq(pc98_machine_t *m)
{
    uint32_t eflags = 0;
    if (!m->mouse_irq_pending)
        return;
    if (slave_pic_in_service(m) || m->irq0_in_service || m->irq2_in_service)
        return;
    if (m->mouse_portc & 0x10u) {
        /* Interrupts disabled: drop the event, as the counter keeps
         * running independently of the gate. */
        m->mouse_irq_pending = 0;
        return;
    }
    if ((m->pic[1].has_mask && (m->pic[1].mask & 0x20u)) ||
        (m->pic[0].has_mask && (m->pic[0].mask & 0x80u)))
        return;                 /* slave IR5 or the cascade is masked */
    uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
    if (!(eflags & 0x200u) || is_in_irq_shadow(m))
        return;                 /* pending until the guest re-enables IF */
    /* Mark pending cleared and ISR active BEFORE invoking the vector so that
     * if the guest ISR issues EOI synchronously inside the dispatch it is not
     * overwritten back to 1 on return. */
    m->mouse_irq_pending = 0;
    m->mouse_slave_isr = m->mouse_master_isr = 1;
    m->in_hw_irq = 1;
    /* PC-98 slave PIC IR5 (default INT 15h, or remapped ICW2 base + 5). */
    cb_intr(m->uc, pic_irq_vec(m, 1, 5), m);
    m->in_hw_irq = 0;
    if (m->pm_ss_fixup)
        apply_pm_ss_fixup(m);
}

static void mouseif_advance(pc98_machine_t *m, uint64_t count)
{
    uint64_t iv;
    int hz, cap;
    if (m->mouse_portc & 0x10u) {
        m->mouse_irq_acc = 0;
        if (m->cfg.timer_irq == 2)
            m->mouse_last_ns = vsync_clock_ns();
        return;
    }
    hz = 120 >> (m->mouse_timing & 3u); /* BFDBh: 0=120, 1=60, 2=30, 3=15 Hz */
    if (hz <= 0)
        hz = 15;
    cap = atomic_load_explicit(&m->mouse_irq_rate_cap, memory_order_acquire);
    if (cap > 0 && cap < hz)
        hz = cap;
    if (m->cfg.timer_irq == 2) {
        uint64_t now = vsync_clock_ns();
        uint64_t dt = now >= m->mouse_last_ns ? now - m->mouse_last_ns : 0;
        m->mouse_last_ns = now;
        iv = 1000000000ULL / (uint64_t)hz;
        if (dt > iv * 2u)
            dt = iv * 2u;
        m->mouse_irq_acc += dt;
    } else {
        iv = (uint64_t)m->cfg.timer_cpu_hz / (uint64_t)hz;
        if (iv == 0)
            iv = 1;
        m->mouse_irq_acc += count;
    }
    if (m->mouse_irq_acc >= iv) {
        m->mouse_irq_acc %= iv;
        m->mouse_irq_pending = 1;
    }
    mouseif_try_irq(m);
}

static void vsync_advance(pc98_machine_t *m)
{
    uint64_t now_ns;
    uint64_t frame;
    if (!m->cfg.gdc_vsync)
        return;
    now_ns = vsync_clock_ns();
    frame = now_ns / VSYNC_FRAME_NS;
    if (frame != m->vsync_frame) {
        m->vsync_frame = frame;
        m->vsync_pulse_end_ns = now_ns + VSYNC_PULSE_NS;
        m->vsync_pulse_seen = 0;
        mouseif_sync(m);
        if (m->vsync_armed) {
            m->vsync_armed = 0;
            m->vsync_pending = 1;
        }
    } else if (m->vsync_pulse_seen) {
        /* Close the pulse once the guest has observed it and advanced a slice,
         * so fast CPUs do not burn through VSYNC-polled loops without PRAM 70h. */
        m->vsync_pulse_end_ns = 0;
        m->vsync_pulse_seen = 0;
    }
    if (!m->vsync_pending || m->irq2_in_service || m->irq0_in_service ||
        !m->pic[0].has_mask || (m->pic[0].mask & 4u))
        return;
    if (!wait_for_if(m))
        return;
    m->vsync_pending = 0;
    m->irq2_in_service = 1;
    deliver_hw_irq(m, pic_irq_vec(m, 0, 2));
}

static void opna_advance_machine(pc98_machine_t *m)
{
    if (!m->opna)
        return;
    opna_advance(m->opna);
    opna_sync_irq(m);
    if (!m->opna_irq_pending || slave_pic_in_service(m) ||
        m->irq0_in_service || m->irq2_in_service || !m->pic[0].has_mask ||
        !m->pic[1].has_mask || (m->pic[0].mask & 0x80u) ||
        (m->pic[1].mask & 0x10u))
        return;
    if (!wait_for_if(m))
        return;
    m->opna_irq_pending = 0;
    m->opna_slave_isr = m->opna_master_isr = 1;
    deliver_hw_irq(m, pic_irq_vec(m, 1, 4));
}

static void fdc_try_irq(pc98_machine_t *m)
{
    if (!m->fdc.irq_pending || slave_pic_in_service(m) ||
        m->irq0_in_service || m->irq2_in_service)
        return;
    if (m->fdc.latency_enabled && m->fdc.ready_ns > 0) {
        if (fdc_clock_ns() < m->fdc.ready_ns)
            return;
        m->fdc.ready_ns = 0;
    }
    if (!m->pic[0].has_mask || !m->pic[1].has_mask ||
        (m->pic[0].mask & 0x80u) || (m->pic[1].mask & 0x08u))
        return;
    if (!wait_for_if(m))
        return;
    m->fdc.irq_pending = 0;
    m->fdc_slave_isr = m->fdc_master_isr = 1;
    /* PC-98 slave PIC IR3 (default INT 13h, or remapped ICW2 base + 3). */
    deliver_hw_irq(m, pic_irq_vec(m, 1, 3));
}

static void mpu_try_irq(pc98_machine_t *m)
{
    if (!m->mpu_irq_pending || m->mpu_irq_in_service ||
        m->irq0_in_service || m->irq2_in_service)
        return;
    if (!m->pic[0].has_mask || (m->pic[0].mask & 0x40u))
        return;                 /* master IR6 (INT 2) is masked */
    if (!wait_for_if(m))
        return;
    m->mpu_irq_pending = 0;
    m->mpu_irq_in_service = 1;
    /* PC-98 MPU-PC98 default: master PIC IR6 (INT 2, vector 0Eh). */
    deliver_hw_irq(m, pic_irq_vec(m, 0, 6));
}

static void mpu_advance(pc98_machine_t *m, uint64_t count)
{
    uint64_t numer, denom, iv;
    if ((!atomic_load_explicit(&m->mpu_enabled, memory_order_acquire) &&
         !atomic_load_explicit(&m->sb16_enabled, memory_order_acquire)) ||
        m->mpu_uart || !m->mpu_cth_enabled ||
        m->mpu_cth_rate == 0) {
        m->mpu_cth_acc = 0;
        if (m->cfg.timer_irq == 2)
            m->mpu_last_ns = vsync_clock_ns();
        return;
    }
    numer = (uint64_t)(m->mpu_tempo ? m->mpu_tempo : 100u) *
            (uint64_t)(m->mpu_timebase ? m->mpu_timebase : 120u);
    denom = 60ULL * (uint64_t)m->mpu_cth_rate;
    if (m->cfg.timer_irq == 2) {
        uint64_t now = vsync_clock_ns();
        uint64_t dt = now >= m->mpu_last_ns ? now - m->mpu_last_ns : 0;
        m->mpu_last_ns = now;
        iv = (1000000000ULL * denom) / numer;
        if (iv == 0)
            iv = 1;
        if (dt > iv * 2u)
            dt = iv * 2u;
        m->mpu_cth_acc += dt;
    } else {
        iv = ((uint64_t)m->cfg.timer_cpu_hz * denom) / numer;
        if (iv == 0)
            iv = 1;
        m->mpu_cth_acc += count;
    }
    if (m->mpu_cth_acc >= iv) {
        m->mpu_cth_acc %= iv;
        if (!m->mpu_irq_pending && m->mpu_rx_len < 64u) {
            m->mpu_rx_q[m->mpu_rx_head] = 0xFDu;
            m->mpu_rx_head = (m->mpu_rx_head + 1u) & 63u;
            m->mpu_rx_len++;
            m->mpu_irq_pending = 1;
        }
    }
    mpu_try_irq(m);
}

static void sb16_advance_machine(pc98_machine_t *m)
{
    uint32_t want;
    uint8_t irq_sel;
    int is_slave = 0;
    uint8_t ir = 5;

    if (!m->sb16 || !atomic_load_explicit(&m->sb16_enabled, memory_order_acquire))
        return;

    want = sb16_dma_needs_bytes(m->sb16);
    if (want > 0 && m->uc) {
        uint8_t tmp[512];
        int chan = sb16_dma_channel(m->sb16);
        if (want > sizeof(tmp))
            want = sizeof(tmp);
        if (dmac_phase(&m->dmac, m->uc, chan, want, NULL, tmp) == 0)
            sb16_dma_feed(m->sb16, tmp, want);
    }

    if (!sb16_irq_pending(m->sb16) || m->sb16_irq_in_service ||
        m->irq0_in_service || m->irq2_in_service)
        return;

    irq_sel = sb16_irq_select(m->sb16);
    if (irq_sel & 0x01u) {
        is_slave = 0; ir = 3; /* PC-98 INT0 (Master IR3) */
    } else if (irq_sel & 0x02u) {
        is_slave = 0; ir = 5; /* PC-98 INT1 (Master IR5, default) */
    } else if (irq_sel & 0x04u) {
        is_slave = 1; ir = 2; /* PC-98 INT41 (Slave IR2 / IRQ10) */
    } else if (irq_sel & 0x08u) {
        is_slave = 1; ir = 4; /* PC-98 INT5 (Slave IR4 / IRQ12) */
    } else {
        return;
    }

    if (!m->pic[0].has_mask)
        return;
    if (is_slave) {
        if (slave_pic_in_service(m) || !m->pic[1].has_mask ||
            (m->pic[0].mask & 0x80u) || (m->pic[1].mask & (1u << ir)))
            return;
    } else {
        if (m->pic[0].mask & (1u << ir))
            return;
    }
    if (!wait_for_if(m))
        return;
    m->sb16_irq_in_service = 1;
    m->sb16_irq_is_slave = is_slave;
    m->sb16_irq_ir = ir;
    deliver_hw_irq(m, pic_irq_vec(m, is_slave ? 1 : 0, ir));
}

static void timer_advance(pc98_machine_t *m, uint64_t count)
{
    uint64_t iv;
    if (!m->was_stopped)
        vsync_advance(m);
    if (!m->was_stopped)
        fdc_try_irq(m);
    if (!m->was_stopped)
        opna_advance_machine(m);
    if (!m->was_stopped)
        mpu_advance(m, count);
    if (!m->was_stopped)
        sb16_advance_machine(m);
    if (!m->was_stopped)
        mouseif_advance(m, count);
    if (!m->was_stopped && m->cfg.timer_irq && !m->timer_suspend) {
        if (m->cfg.timer_irq == 2) {
            uint64_t now = vsync_clock_ns();
            uint64_t dt = now - m->pit_last_ns;
            m->pit_last_ns = now;
            m->pit_elapsed += dt;
            iv = timer_interval_ns(m);
            if (m->pit_elapsed >= iv) {
                m->pit_elapsed %= iv;
                m->irq0_pending = 1;
            }
        } else {
            m->pit_elapsed += count;
            iv = timer_interval(m);
            while (m->pit_elapsed >= iv) {
                m->pit_elapsed -= iv;
                m->irq0_pending = 1;
            }
        }
        try_irq0(m);
    }
}

static void apply_soft_reset(pc98_machine_t *m)
{
    uint16_t z = 0, cs = 0xFFFFu, ip = 0x0000u;
    uint32_t flags = 0x0002u, cr0 = 0, cr3 = 0;
    m->soft_reset_pending = 0;
    m->pm_ss_fixup = 0;
    m->clear_old_excp = 0;
    m->dos_idle_yield = 0;
    uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
    if (cr0 & 0x80000001u) {
        cr0 &= ~0x80000001u; /* Clear PG and PE to return to real mode. */
        uc_reg_write(m->uc, UC_X86_REG_CR0, &cr0);
        uc_reg_write(m->uc, UC_X86_REG_CR3, &cr3);
    }
    pc98_set_a20(m, 0);
    pc98_set_window(m, 4);
    if (m->sys_port_c & 0x80u) {
        memset(&m->dmac, 0, sizeof(m->dmac));
        m->dmac.mask = 0xFFu;
        fdc_reset(&m->fdc);
        m->fdc.mode = 0;
        m->fdc.ctrl = 0;
        memset(m->pic, 0, sizeof(m->pic));
        m->pic[0].mask = 0xFFu;
        m->pic[1].mask = 0xFFu;
        if (m->gfx)
            gfx_reset(m->gfx);
    }
    uc_reg_write(m->uc, UC_X86_REG_AX, &z);
    uc_reg_write(m->uc, UC_X86_REG_BX, &z);
    uc_reg_write(m->uc, UC_X86_REG_CX, &z);
    uc_reg_write(m->uc, UC_X86_REG_DX, &z);
    uc_reg_write(m->uc, UC_X86_REG_SI, &z);
    uc_reg_write(m->uc, UC_X86_REG_DI, &z);
    uc_reg_write(m->uc, UC_X86_REG_BP, &z);
    uc_reg_write(m->uc, UC_X86_REG_SP, &z);
    uc_reg_write(m->uc, UC_X86_REG_DS, &z);
    uc_reg_write(m->uc, UC_X86_REG_ES, &z);
    uc_reg_write(m->uc, UC_X86_REG_SS, &z);
    uc_reg_write(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_write(m->uc, UC_X86_REG_IP, &ip);
    uc_reg_write(m->uc, UC_X86_REG_EFLAGS, &flags);
}

static void cb_probe_intr_stop(uc_engine *uc, uint32_t intno, void *user_data)
{
    (void)intno;
    (void)user_data;
    uc_emu_stop(uc);
}

static int detect_old_excp_offset(void)
{
    static int cached_off = -2;
    uc_engine *tmp = NULL;
    uc_context *c0 = NULL, *c1 = NULL;
    uc_hook h = 0;
    size_t sz, off;
    int found = -1, nfound = 0;
    uint8_t code[2] = { 0xF7u, 0xF0u }; /* div ax -> #DE (0) when ax == 0 */
    uint16_t ax = 0, ip = 0x1002u;

    if (cached_off != -2)
        return cached_off;
    cached_off = -1;
    if (uc_open(UC_ARCH_X86, UC_MODE_16, &tmp) != UC_ERR_OK || !tmp)
        return -1;
    if (uc_mem_map(tmp, 0, 0x10000u, UC_PROT_ALL) != UC_ERR_OK) {
        uc_close(tmp);
        return -1;
    }
    uc_mem_write(tmp, 0x1002u, code, sizeof(code));
    uc_reg_write(tmp, UC_X86_REG_AX, &ax);
    uc_reg_write(tmp, UC_X86_REG_IP, &ip);
    sz = uc_context_size(tmp);
    if (uc_context_alloc(tmp, &c0) == UC_ERR_OK &&
        uc_context_alloc(tmp, &c1) == UC_ERR_OK &&
        uc_context_save(tmp, c0) == UC_ERR_OK &&
        uc_hook_add(tmp, &h, UC_HOOK_INTR, (void *)cb_probe_intr_stop, NULL, 1, 0) == UC_ERR_OK) {
        uc_emu_start(tmp, 0x1002u, 0x1004u, 0, 1);
        if (uc_context_save(tmp, c1) == UC_ERR_OK) {
            const uint8_t *b0 = (const uint8_t *)c0;
            const uint8_t *b1 = (const uint8_t *)c1;
            for (off = 0; off + 4u <= sz; off += 4u) {
                int32_t v0, v1;
                memcpy(&v0, b0 + off, 4u);
                memcpy(&v1, b1 + off, 4u);
                if (v0 == -1 && v1 == 0) {
                    found = (int)off;
                    nfound++;
                }
            }
            if (nfound == 1)
                cached_off = found;
        }
    }
    if (c0) uc_context_free(c0);
    if (c1) uc_context_free(c1);
    uc_close(tmp);
    return cached_off;
}

static void clear_unicorn_old_exception(pc98_machine_t *m)
{
    int off;
    int32_t neg1 = -1;
    if (!m)
        return;
    m->diag_clear_excp++;
    m->clear_old_excp = 0;
    off = detect_old_excp_offset();
    if (off < 0 || !m->excp_ctx)
        return;
    if (uc_context_save(m->uc, m->excp_ctx) != UC_ERR_OK)
        return;
    memcpy((uint8_t *)m->excp_ctx + off, &neg1, 4u);
    uc_context_restore(m->uc, m->excp_ctx);
}

static int detect_irq_shadow_offset(uint32_t *out_mask)
{
    static int cached_off = -2;
    static uint32_t cached_mask = 0;
    uc_engine *tmp = NULL;
    uc_context *c0 = NULL, *c1 = NULL, *c2 = NULL, *cs1 = NULL, *cs2 = NULL;
    /* 90=nop, 8E D0=mov ss,ax, 90=nop, FA=cli, FB=sti, 90=nop */
    static const uint8_t code[] = { 0x90u, 0x8Eu, 0xD0u, 0x90u, 0xFAu, 0xFBu, 0x90u };
    uint32_t ax = 0, ss = 0, sp = 0x2000u, eflags = 0x0202u;
    size_t sz, off;
    int found = -1, nfound = 0;
    uint32_t found_mask = 0;

    if (cached_off != -2) {
        if (out_mask)
            *out_mask = cached_mask;
        return cached_off;
    }
    cached_off = -1;
    cached_mask = 0;
    if (uc_open(UC_ARCH_X86, UC_MODE_16, &tmp) != UC_ERR_OK || !tmp)
        return -1;
    if (uc_mem_map(tmp, 0, 0x10000u, UC_PROT_ALL) != UC_ERR_OK) {
        uc_close(tmp);
        return -1;
    }
    uc_mem_write(tmp, 0x1000u, code, sizeof(code));
    uc_reg_write(tmp, UC_X86_REG_AX, &ax);
    uc_reg_write(tmp, UC_X86_REG_SS, &ss);
    uc_reg_write(tmp, UC_X86_REG_SP, &sp);
    uc_reg_write(tmp, UC_X86_REG_EFLAGS, &eflags);
    sz = uc_context_size(tmp);
    if (uc_context_alloc(tmp, &c0) == UC_ERR_OK &&
        uc_context_alloc(tmp, &c1) == UC_ERR_OK &&
        uc_context_alloc(tmp, &c2) == UC_ERR_OK &&
        uc_context_alloc(tmp, &cs1) == UC_ERR_OK &&
        uc_context_alloc(tmp, &cs2) == UC_ERR_OK) {
        if (uc_emu_start(tmp, 0x1000u, 0, 0, 1) == UC_ERR_OK &&
            uc_context_save(tmp, c0) == UC_ERR_OK &&
            uc_emu_start(tmp, 0x1001u, 0, 0, 1) == UC_ERR_OK &&
            uc_context_save(tmp, c1) == UC_ERR_OK &&
            uc_emu_start(tmp, 0x1003u, 0, 0, 1) == UC_ERR_OK &&
            uc_context_save(tmp, c2) == UC_ERR_OK &&
            uc_emu_start(tmp, 0x1004u, 0, 0, 1) == UC_ERR_OK &&
            uc_emu_start(tmp, 0x1005u, 0, 0, 1) == UC_ERR_OK &&
            uc_context_save(tmp, cs1) == UC_ERR_OK &&
            uc_emu_start(tmp, 0x1006u, 0, 0, 1) == UC_ERR_OK &&
            uc_context_save(tmp, cs2) == UC_ERR_OK) {
            const uint8_t *b0 = (const uint8_t *)c0;
            const uint8_t *b1 = (const uint8_t *)c1;
            const uint8_t *b2 = (const uint8_t *)c2;
            const uint8_t *bs1 = (const uint8_t *)cs1;
            const uint8_t *bs2 = (const uint8_t *)cs2;
            for (off = 0; off + 4u <= sz; off += 4u) {
                uint32_t v0, v1, v2, d, vs1, vs2;
                memcpy(&v0, b0 + off, 4u);
                memcpy(&v1, b1 + off, 4u);
                memcpy(&v2, b2 + off, 4u);
                if (v0 != v2 || v1 == v0)
                    continue;
                d = v1 ^ v0;
                if ((d & (d - 1u)) != 0 || (v1 & d) == 0)
                    continue;
                memcpy(&vs1, bs1 + off, 4u);
                memcpy(&vs2, bs2 + off, 4u);
                if ((vs1 & d) != 0 && (vs2 & d) == 0) {
                    found = (int)off;
                    found_mask = d;
                    nfound++;
                }
            }
            if (nfound == 1) {
                cached_off = found;
                cached_mask = found_mask;
            }
        }
    }
    if (c0) uc_context_free(c0);
    if (c1) uc_context_free(c1);
    if (c2) uc_context_free(c2);
    if (cs1) uc_context_free(cs1);
    if (cs2) uc_context_free(cs2);
    uc_close(tmp);
    if (out_mask)
        *out_mask = cached_mask;
    return cached_off;
}

static int is_in_irq_shadow(pc98_machine_t *m)
{
    uint32_t mask = 0, v = 0;
    int off = detect_irq_shadow_offset(&mask);
    if (off < 0 || !m || !m->excp_ctx)
        return 0;
    if (uc_context_save(m->uc, m->excp_ctx) != UC_ERR_OK)
        return 0;
    memcpy(&v, (const uint8_t *)m->excp_ctx + off, 4u);
    return (v & mask) != 0;
}

static void pc98_remove_tb_cache(pc98_machine_t *m, uint64_t lo, uint64_t hi)
{
    if (!m || !m->uc || lo >= hi)
        return;
    uc_ctl_remove_cache(m->uc, lo, hi);
    m->dmac.tb_inv_count++;
#ifdef uc_ctl_flush_tb
    /* Unicorn 2.1.4 on Windows does not reclaim QEMU TCG's code_gen_buffer on
     * uc_ctl_remove_cache(); after enough invalidations it hits the guard page
     * with 0xc0000005 in tcg_out_opc. Periodically flush TBs outside
     * uc_emu_start() to reset code_gen_ptr cleanly. */
    if (m->dmac.tb_inv_count >= 4096u) {
        m->dmac.tb_inv_count = 0;
        uc_ctl_flush_tb(m->uc);
    }
#endif
}

static void apply_pm_ss_fixup(pc98_machine_t *m)
{
    uint32_t cr0 = 0, cr3 = 0, eip = 0, cs_base = 0, saved_eax = 0;
    uint16_t cs = 0, ss0 = m->pm_ss0;
    uint8_t saved_code[3], fix_code[3] = { 0x8Eu, 0xD0u, 0x90u }; /* mov ss, ax; nop */

    m->pm_ss_fixup = 0;
    if (m->clear_old_excp)
        clear_unicorn_old_exception(m);
    uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
    uc_reg_read(m->uc, UC_X86_REG_CR3, &cr3);
    uc_reg_read(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_read(m->uc, UC_X86_REG_EIP, &eip);
    if (x86_read_desc_base(m->uc, cr0, cr3, cs, &cs_base) != 0)
        return;
    if (x86_mem_rw_lin(m->uc, cr0, cr3, cs_base + eip, saved_code, 3, 0) != 0)
        return;
    uc_reg_read(m->uc, UC_X86_REG_EAX, &saved_eax);
    m->diag_fixups++;
    x86_mem_rw_lin(m->uc, cr0, cr3, cs_base + eip, fix_code, 3, 1);
    pc98_remove_tb_cache(m, (uint64_t)cs_base + eip, (uint64_t)cs_base + eip + 4u);
    uc_reg_write(m->uc, UC_X86_REG_AX, &ss0);
    uc_emu_start(m->uc, ((uint64_t)cs << 4) + eip, (uint64_t)cs_base + eip + 3u, 0, 2);
    x86_mem_rw_lin(m->uc, cr0, cr3, cs_base + eip, saved_code, 3, 1);
    pc98_remove_tb_cache(m, (uint64_t)cs_base + eip, (uint64_t)cs_base + eip + 4u);
    uc_reg_write(m->uc, UC_X86_REG_EAX, &saved_eax);
    uc_reg_write(m->uc, UC_X86_REG_EIP, &eip);
    m->was_stopped = 0;
}

static void machine_queue_tb_inv(pc98_machine_t *m, uint32_t lo, uint32_t hi)
{
    if (m)
        dmac_queue_tb_inv(&m->dmac, lo, hi);
}

static void flush_pending_tb_inv(pc98_machine_t *m)
{
    if (m && m->dmac.tb_inv_pending && m->uc) {
        uint64_t lo = m->dmac.tb_inv_min;
        uint64_t hi = m->dmac.tb_inv_max;
        m->dmac.tb_inv_pending = 0;
        m->dmac.tb_inv_min = 0xFFFFFFFFu;
        m->dmac.tb_inv_max = 0;
        if (lo < hi)
            pc98_remove_tb_cache(m, lo, hi);
        m->rep_fixup = 1;
    }
}

static int debug_execute(pc98_machine_t *m, uint64_t count)
{
    uc_err err = uc_emu_start(m->uc, pc98_current_pc(m), 0, 0, count);
    flush_pending_tb_inv(m);
    if (err == UC_ERR_OK)
        return 0;
    if (!m->was_stopped) {
        m->was_stopped = 1;
        m->stopped_addr = (uint32_t)pc98_current_lin(m);
        m->last_stop.reason = PC98_STOP_CPU_ERROR;
        m->last_stop.phys_addr = m->stopped_addr;
        m->last_stop.value = (uint16_t)err;
        debug_record(m, DBG_ERROR, m->stopped_addr, err, 0, 0);
    }
    return -1;
}

static void pc98_run_loop(pc98_machine_t *m, uint64_t budget)
{
    uint64_t remaining = budget;
    m->dos_idle_yield = 0;
    if ((!m->cfg.timer_irq || m->timer_suspend) && !m->cfg.gdc_vsync && !m->opna) {
        while (remaining > 0) {
            uint64_t chunk = (m->worker_in_slice && remaining > 4096u) ? 4096u : remaining;
            if (debug_execute(m, chunk))
                break;
            if (m->soft_reset_pending) {
                uint64_t cost = chunk < 500u ? chunk : 500u;
                apply_soft_reset(m);
                remaining -= cost;
                continue;
            }
            if (m->rep_fixup) {
                uint64_t cost = chunk < 2u ? chunk : 2u;
                m->rep_fixup = 0;
                remaining -= cost;
                continue;
            }
            if (m->pm_ss_fixup) {
                uint64_t cost = chunk < 500u ? chunk : 500u;
                apply_pm_ss_fixup(m);
                remaining -= cost;
                try_irq1(m);
                if (m->dos_idle_yield) {
                    m->dos_idle_yield = 0;
                    break;
                }
                continue;
            }
            if (m->clear_old_excp) {
                uint64_t cost = chunk < 500u ? chunk : 500u;
                clear_unicorn_old_exception(m);
                remaining -= cost;
                try_irq1(m);
                continue;
            }
            if (m->dos_idle_yield) {
                m->dos_idle_yield = 0;
                try_irq1(m);
                break;
            }
            if (m->worker_in_slice &&
                atomic_load_explicit(&m->emu_contended, memory_order_relaxed) > 0)
                break;
            remaining -= chunk;
            fdc_try_irq(m);
            try_irq1(m);
            if (m->was_stopped)
                break;
        }
        return;
    }
    while (remaining > 0) {
        uint64_t iv = timer_interval(m);
        uint64_t chunk = remaining < iv ? remaining : iv;
        if ((m->opna || m->fdc.irq_pending) && chunk > 512u)
            chunk = 512u;
        if ((m->cfg.gdc_vsync || m->cfg.timer_irq == 2) && chunk > 4096u)
            chunk = 4096u;
        if (debug_execute(m, chunk))
            break;
        if (m->soft_reset_pending) {
            uint64_t cost = chunk < 500u ? chunk : 500u;
            apply_soft_reset(m);
            remaining -= cost;
            continue;
        }
        if (m->rep_fixup) {
            uint64_t cost = chunk < 2u ? chunk : 2u;
            m->rep_fixup = 0;
            remaining -= cost;
            timer_advance(m, cost);
            if (m->pm_ss_fixup)
                apply_pm_ss_fixup(m);
            try_irq1(m);
            if (m->was_stopped)
                break;
            continue;
        }
        if (m->pm_ss_fixup) {
            uint64_t cost = chunk < 500u ? chunk : 500u;
            apply_pm_ss_fixup(m);
            remaining -= cost;
            timer_advance(m, cost);
            if (m->pm_ss_fixup)
                apply_pm_ss_fixup(m);
            try_irq1(m);
            if (m->was_stopped)
                break;
            if (m->dos_idle_yield) {
                m->dos_idle_yield = 0;
                timer_advance(m, chunk);
                if (m->pm_ss_fixup)
                    apply_pm_ss_fixup(m);
                break;
            }
            continue;
        }
        if (m->clear_old_excp) {
            uint64_t cost = chunk < 500u ? chunk : 500u;
            clear_unicorn_old_exception(m);
            remaining -= cost;
            timer_advance(m, cost);
            if (m->pm_ss_fixup)
                apply_pm_ss_fixup(m);
            try_irq1(m);
            if (m->was_stopped)
                break;
            continue;
        }
        if (m->dos_idle_yield) {
            m->dos_idle_yield = 0;
            timer_advance(m, chunk);
            if (m->pm_ss_fixup)
                apply_pm_ss_fixup(m);
            try_irq1(m);
            break;
        }
        if (m->fdc_spin_yield) {
            timer_advance(m, chunk);
            if (m->pm_ss_fixup)
                apply_pm_ss_fixup(m);
            try_irq1(m);
            break;
        }
        if (m->worker_in_slice &&
            atomic_load_explicit(&m->emu_contended, memory_order_relaxed) > 0)
            break;
        remaining -= chunk;
        timer_advance(m, chunk);
        if (m->pm_ss_fixup)
            apply_pm_ss_fixup(m);
        try_irq1(m);
        if (m->was_stopped)
            break;
    }
}

void pc98_run(pc98_machine_t *m, uint16_t cs, uint16_t ip, uint64_t budget)
{
    if (!m) return;
    m->was_stopped = 0;
    m->stopped_addr = 0;
    m->stopped_magic = 0;
    memset(&m->last_stop, 0, sizeof(m->last_stop));
    uc_reg_write(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_write(m->uc, UC_X86_REG_IP, &ip);
    pc98_run_loop(m, budget);
}

void pc98_invoke(pc98_machine_t *m, uint16_t seg, uint16_t off, uint64_t budget)
{
    uint8_t hlt = 0xF4;
    uint16_t ss = 0x0900, sp = 0x8000 - 6;
    uint8_t stk[6] = {0x00, 0x00, 0x00, 0x08, 0x02, 0x02};
    uint32_t stop = 0x8000u;
    int prev_suspend;
    if (!m) return;
    uc_mem_write(m->uc, stop, &hlt, 1);
    uc_mem_write(m->uc, (uint32_t)ss * 16u + sp, stk, 6);
    uc_reg_write(m->uc, UC_X86_REG_SS, &ss);
    uc_reg_write(m->uc, UC_X86_REG_SP, &sp);
    pc98_set_stop_addrs(m, &stop, 1);
    prev_suspend = m->timer_suspend;
    m->timer_suspend = 1;
    pc98_run(m, seg, off, budget);
    m->timer_suspend = prev_suspend;
    pc98_set_stop_addrs(m, NULL, 0);
}

void pc98_raise_int(pc98_machine_t *m, uint8_t intno)
{
    if (m && m->uc)
        cb_intr(m->uc, intno, m);
}

uint32_t pc98_port_log_len(const pc98_machine_t *m)
{
    return m ? m->port_log_len : 0;
}

uint32_t pc98_port_log_copy(const pc98_machine_t *m,
                            pc98_port_log_entry_t *out, uint32_t cap)
{
    uint32_t n;
    if (!m || !out || cap == 0) return 0;
    n = m->port_log_len < cap ? m->port_log_len : cap;
    memcpy(out, m->port_log, n * sizeof(*out));
    return n;
}

void pc98_port_log_clear(pc98_machine_t *m)
{
    if (m) m->port_log_len = 0;
}

void pc98_get_pic(const pc98_machine_t *m, int which, pc98_pic_state_t *out)
{
    if (!m || !out || (which != 0 && which != 1)) return;
    *out = m->pic[which];
}

uint64_t pc98_get_timer_ticks(const pc98_machine_t *m)
{
    return m ? m->timer_ticks : 0;
}

int pc98_get_irq0_pending(const pc98_machine_t *m)
{
    return m ? m->irq0_pending : 0;
}

int pc98_get_irq0_in_service(const pc98_machine_t *m)
{
    return m ? m->irq0_in_service : 0;
}

uint32_t pc98_get_pit_divisor(const pc98_machine_t *m)
{
    return m ? m->pit_divisor : 0x10000u;
}

uint8_t pc98_get_mode1(const pc98_machine_t *m, int idx)
{
    if (!m || idx < 0 || idx >= 8) return 0;
    return m->mode1[idx];
}

void pc98_dmac_reset(pc98_machine_t *m)
{
    if (m) dmac_reset(&m->dmac);
}

uint8_t pc98_dmac_get_mask(const pc98_machine_t *m)
{
    return m ? m->dmac.mask : 0xFF;
}

void pc98_dmac_get_chan(const pc98_machine_t *m, int idx, uint16_t *base_addr,
                        uint16_t *base_count, uint32_t *now_count,
                        uint8_t *mode, uint8_t *page, uint8_t *bank_wrap)
{
    const dma_chan_t *ch;
    if (!m || idx < 0 || idx >= 4) return;
    ch = &m->dmac.chan[idx];
    if (base_addr) *base_addr = ch->base_addr;
    if (base_count) *base_count = ch->base_count;
    if (now_count) *now_count = ch->now_count;
    if (mode) *mode = ch->mode;
    if (page) *page = ch->page;
    if (bank_wrap) *bank_wrap = ch->bank_wrap;
}

/* ---- PC-98 bus mouse host feed ---------------------------------
 *
 * Mirrors what the real 8255 counters would see: dx/dy in mickeys,
 * buttons as a pressed mask (bit0 left, bit1 right, bit2 middle).
 * The 8255 interface itself (7FD9h-7FDFh) latches and nibble-selects
 * these values; the guest driver reads them through port A. */
void pc98_mouseif_move(pc98_machine_t *m, int dx, int dy, int buttons)
{
    uint8_t b = 0xE0u;          /* active low: 1 = released */
    if (!m)
        return;
    if (buttons & 1) b &= (uint8_t)~0x80u;   /* left */
    if (buttons & 2) b &= (uint8_t)~0x20u;   /* right */
    if (buttons & 4) b &= (uint8_t)~0x40u;   /* middle */
    atomic_store_explicit(&m->mouse_buttons, b, memory_order_release);
    if (dx != 0)
        mouse_atomic_add_clamped(&m->mouse_x, dx, -8192, 8192);
    if (dy != 0)
        mouse_atomic_add_clamped(&m->mouse_y, dy, -8192, 8192);
}

uint8_t pc98_cmt_latch_lo(const pc98_machine_t *m)
{
    return m ? m->cmt.latch_lo : 0;
}

uint32_t pc98_render_tvram_ascii(pc98_machine_t *m, char *out, uint32_t cap)
{
    uint8_t raw[0x4000];
    uint32_t i, n;
    if (!m || !out || cap == 0)
        return 0;
    uc_mem_read(m->uc, 0xA0000u, raw, sizeof(raw));
    n = cap - 1 < 2000u ? cap - 1 : 2000u;
    for (i = 0; i < n; i++) {
        uint8_t ch = raw[i * 2];
        out[i] = (ch >= 0x20 && ch < 0x7F) ? (char)ch : ' ';
    }
    out[n] = '\0';
    return n;
}

/* ---- BASIC CPU harness helpers ------------------------------ */
static void basic_put_pixel(uc_engine *uc, int x, int y, uint8_t c)
{
    uint32_t off;
    uint8_t mask;
    int plane;
    if (x < 0 || x >= 640 || y < 0 || y >= 400)
        return;
    off = (uint32_t)y * 80u + (uint32_t)(x >> 3);
    mask = (uint8_t)(0x80u >> (x & 7));
    for (plane = 0; plane < 3; plane++) {
        uint32_t addr = (0xA800u + (uint32_t)plane * 0x800u) * 16u + off;
        uint8_t old = 0, val;
        uc_mem_read(uc, addr, &old, 1);
        val = (c & (1u << plane)) ? (uint8_t)(old | mask)
                                  : (uint8_t)(old & (uint8_t)~mask);
        uc_mem_write(uc, addr, &val, 1);
    }
}

static int basic_in_arc(int x, int y, int cx, int cy, int sx, int sy,
                        int ex, int ey, uint8_t flags)
{
    int64_t ax, ay, bx, by, px, py, c1, c2, cross;
    if (!(flags & 1u))
        return 1;
    if ((flags & 0x10u) && sx == ex && sy == ey)
        return (x == sx && y == sy);
    ax = (int64_t)sx - cx; ay = (int64_t)cy - sy;
    bx = (int64_t)ex - cx; by = (int64_t)cy - ey;
    px = (int64_t)x - cx;  py = (int64_t)cy - y;
    c1 = ax * py - ay * px;
    c2 = px * by - py * bx;
    cross = ax * by - ay * bx;
    return (cross < 0) ? (c1 >= 0 || c2 >= 0) : (c1 >= 0 && c2 >= 0);
}

static int basic_round_dot(double v)
{
    return (int)(v >= 0.0 ? v + 0.5 : v - 0.5);
}

static void basic_gcircle(uc_engine *uc)
{
    uint16_t ds = 0, bx = 0;
    uint8_t raw[19];
    int16_t cx, cy, rx, ry, sx, sy, ex, ey;
    uint8_t colour, flags, fill;
    uc_reg_read(uc, UC_X86_REG_DS, &ds);
    uc_reg_read(uc, UC_X86_REG_BX, &bx);
    uc_mem_read(uc, (uint32_t)ds * 16u + bx, raw, 19);
    cx = (int16_t)(raw[0] | (raw[1] << 8));
    cy = (int16_t)(raw[2] | (raw[3] << 8));
    rx = (int16_t)(raw[4] | (raw[5] << 8));
    ry = (int16_t)(raw[6] | (raw[7] << 8));
    colour = raw[8];
    flags = raw[9];
    sx = (int16_t)(raw[10] | (raw[11] << 8));
    sy = (int16_t)(raw[12] | (raw[13] << 8));
    ex = (int16_t)(raw[14] | (raw[15] << 8));
    ey = (int16_t)(raw[16] | (raw[17] << 8));
    fill = raw[18];

    if (flags & 0x20u) {
        int yy, xx;
        int64_t rx2 = (int64_t)rx * rx;
        int64_t ry2 = (int64_t)ry * ry;
        int64_t lim = rx2 * ry2;
        for (yy = -ry; yy <= ry; yy++) {
            for (xx = -rx; xx <= rx; xx++) {
                if ((int64_t)xx * xx * ry2 + (int64_t)yy * yy * rx2 < lim &&
                    basic_in_arc(cx + xx, cy + yy, cx, cy, sx, sy, ex, ey, flags)) {
                    basic_put_pixel(uc, cx + xx, cy + yy, fill);
                }
            }
        }
    }

    if (rx == ry) {
        int x = rx, y = 0, d = 1 - rx;
        while (x >= y) {
            const int pts[8][2] = {
                {cx + x, cy + y}, {cx + y, cy + x},
                {cx - y, cy + x}, {cx - x, cy + y},
                {cx - x, cy - y}, {cx - y, cy - x},
                {cx + y, cy - x}, {cx + x, cy - y},
            };
            int k;
            for (k = 0; k < 8; k++) {
                if (basic_in_arc(pts[k][0], pts[k][1], cx, cy, sx, sy, ex, ey, flags))
                    basic_put_pixel(uc, pts[k][0], pts[k][1], colour);
            }
            y++;
            if (d <= 0) {
                d += 2 * y + 1;
            } else {
                x--;
                d += 2 * (y - x) + 1;
            }
        }
    } else {
        int deg;
        const double pi = 3.14159265358979323846;
        for (deg = 0; deg < 3600; deg++) {
            double ang = (double)deg * pi / 1800.0;
            int px = cx + basic_round_dot((double)rx * cos(ang));
            int py = cy - basic_round_dot((double)ry * sin(ang));
            if (basic_in_arc(px, py, cx, cy, sx, sy, ex, ey, flags))
                basic_put_pixel(uc, px, py, colour);
        }
    }

    if (flags & 2u) {
        int dx = abs(sx - cx), dy = abs(sy - cy);
        int steps = dx > dy ? dx : dy;
        int i;
        if (steps < 1) steps = 1;
        for (i = 0; i <= steps; i++) {
            int px = cx + (sx - cx) * i / steps;
            int py = cy + (sy - cy) * i / steps;
            basic_put_pixel(uc, px, py, colour);
        }
    }
    if (flags & 8u) {
        int dx = abs(ex - cx), dy = abs(ey - cy);
        int steps = dx > dy ? dx : dy;
        int i;
        if (steps < 1) steps = 1;
        for (i = 0; i <= steps; i++) {
            int px = cx + (ex - cx) * i / steps;
            int py = cy + (ey - cy) * i / steps;
            basic_put_pixel(uc, px, py, colour);
        }
    }
}

static void cb_basic_intr(uc_engine *uc, uint32_t intno, void *user_data)
{
    if (intno == 0xA8u) {
        basic_gcircle(uc);
        return;
    }
    cb_intr(uc, intno, user_data);
}

static void cb_basic_out_stop(uc_engine *uc, uc_mem_type type, uint64_t address,
                              int size, int64_t value, void *user_data)
{
    uint16_t target = (uint16_t)(uintptr_t)user_data;
    (void)type; (void)address; (void)size;
    if ((uint64_t)value >= target)
        uc_emu_stop(uc);
}

int pc98_basic_attach_intr(void *uc_engine_handle)
{
    uc_hook h;
    if (!uc_engine_handle)
        return -1;
    return uc_hook_add((uc_engine *)uc_engine_handle, &h, UC_HOOK_INTR,
                       (void *)cb_basic_intr, NULL, 1, 0) == UC_ERR_OK ? 0 : -1;
}

int pc98_basic_set_out_stop(void *uc_engine_handle, uint32_t out_len_phys,
                            uint16_t target_len)
{
    uc_hook h;
    if (!uc_engine_handle)
        return -1;
    return uc_hook_add((uc_engine *)uc_engine_handle, &h, UC_HOOK_MEM_WRITE,
                       (void *)cb_basic_out_stop, (void *)(uintptr_t)target_len,
                       out_len_phys, out_len_phys + 1u) == UC_ERR_OK ? 0 : -1;
}

struct pc98_basic_ctx {
    uc_engine *uc;
    uint8_t *mem;
    void *gfx;
    uint16_t break_regs[8];
    int has_break;
    uint8_t bank2[0x8000u];
    uint8_t bank7_hi[0x4000u];
};

static void cb_basic_out_43f(uc_engine *uc, uint32_t port, int size,
                             uint32_t value, void *user_data)
{
    pc98_basic_ctx_t *ctx = user_data;
    (void)uc; (void)size;
    if (port != 0x043Fu)
        return;
    if ((value & 0xFFu) == 0xE4u) {
        memcpy(ctx->mem + 0xF8000u, ctx->bank2, 0x8000u);
        uc_ctl_flush_tb(uc);
    } else if ((value & 0xFFu) == 0xEEu) {
        memcpy(ctx->mem + 0xFC000u, ctx->bank7_hi, 0x4000u);
        uc_ctl_flush_tb(uc);
    }
}

static void cb_basic_break(uc_engine *uc, uint64_t address, uint32_t size,
                           void *user_data)
{
    static const int reg_ids[8] = {
        UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX,
        UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP, UC_X86_REG_IP,
    };
    pc98_basic_ctx_t *ctx = user_data;
    int i;
    (void)address; (void)size;
    for (i = 0; i < 8; i++) {
        uint32_t v = 0;
        uc_reg_read(uc, reg_ids[i], &v);
        ctx->break_regs[i] = (uint16_t)v;
    }
    ctx->has_break = 1;
    uc_emu_stop(uc);
}

pc98_basic_ctx_t *pc98_basic_ctx_create(void)
{
    pc98_basic_ctx_t *ctx = calloc(1, sizeof(*ctx));
    uc_hook h;
    if (!ctx)
        return NULL;
    ctx->mem = calloc(1, 0x180000u);
    if (!ctx->mem) {
        free(ctx);
        return NULL;
    }
    if (uc_open(UC_ARCH_X86, UC_MODE_16, &ctx->uc) != UC_ERR_OK || !ctx->uc) {
        free(ctx->mem);
        free(ctx);
        return NULL;
    }
    if (uc_mem_map_ptr(ctx->uc, 0, 0x180000u, UC_PROT_ALL, ctx->mem) != UC_ERR_OK) {
        uc_close(ctx->uc);
        free(ctx->mem);
        free(ctx);
        return NULL;
    }
    uc_hook_add(ctx->uc, &h, UC_HOOK_INTR, (void *)cb_basic_intr, NULL, 1, 0);
    uc_hook_add(ctx->uc, &h, UC_HOOK_INSN, (void *)cb_basic_out_43f, ctx, 1, 0,
                UC_X86_INS_OUT);
    ctx->gfx = gfx_create();
    if (!ctx->gfx) {
        uc_close(ctx->uc);
        free(ctx->mem);
        free(ctx);
        return NULL;
    }
    gfx_attach(ctx->gfx, ctx->uc, 1);
    return ctx;
}

void pc98_basic_ctx_destroy(pc98_basic_ctx_t *ctx)
{
    if (!ctx)
        return;
    if (ctx->uc)
        uc_close(ctx->uc);
    if (ctx->gfx)
        gfx_destroy(ctx->gfx);
    free(ctx->mem);
    free(ctx);
}

int pc98_basic_ctx_write_rom(pc98_basic_ctx_t *ctx, uint32_t phys,
                             const uint8_t *data, uint32_t len)
{
    if (!ctx || !data || (uint64_t)phys + len > 0x180000u)
        return -1;
    memcpy(ctx->mem + phys, data, len);
    if (phys >= 0xF8000u && phys < 0xFC000u && phys + len <= 0x100000u) {
        memcpy(ctx->bank2 + (phys - 0xF8000u), data, len);
    } else if (phys >= 0xFC000u && phys + len <= 0x100000u) {
        memcpy(ctx->bank7_hi + (phys - 0xFC000u), data, len);
    }
    return 0;
}

int pc98_basic_ctx_run(pc98_basic_ctx_t *ctx, const pc98_basic_run_req_t *req,
                       pc98_basic_run_res_t *res)
{
    uint32_t zero = 0, cs = 0xE800u, ds = 0x0060u, ss = 0x0060u, sp = 0xF000u;
    uint32_t eflags = 2u, cur_cs = 0, cur_ip = 0;
    uint32_t i, out_n, ser_n;
    uint64_t start, end;
    uc_hook h_brk = 0;
    int brk_armed = 0;

    if (!ctx || !req || !res)
        return -1;
    memset(ctx->mem, 0, 0xE8000u);
    gfx_reset(ctx->gfx);
    ctx->has_break = 0;
    memset(ctx->break_regs, 0, sizeof(ctx->break_regs));

    if (req->image && req->image_len && 0x10000u + req->image_len <= 0xE8000u)
        memcpy(ctx->mem + 0x10000u, req->image, req->image_len);
    if (req->has_keys) {
        ctx->mem[0xC8000u] = 0;
        ctx->mem[0xC8001u] = 0;
        if (req->keys && req->keys_len && 0xC8010u + req->keys_len < 0xCA000u)
            memcpy(ctx->mem + 0xC8010u, req->keys, req->keys_len);
        ctx->mem[0xC8010u + req->keys_len] = 0;
    }
    if (req->has_serial_in) {
        ctx->mem[0xCE000u] = 0;
        ctx->mem[0xCE001u] = 0;
        ctx->mem[0xCE002u] = (uint8_t)(req->serial_in_len & 0xFFu);
        ctx->mem[0xCE003u] = (uint8_t)((req->serial_in_len >> 8) & 0xFFu);
        if (req->serial_in && req->serial_in_len &&
            0xCE010u + req->serial_in_len <= 0xE8000u)
            memcpy(ctx->mem + 0xCE010u, req->serial_in, req->serial_in_len);
    }
    for (i = 0; i < req->n_patches; i++) {
        uint32_t addr = req->patch_addrs[i];
        if (addr < 0x180000u)
            ctx->mem[addr] = req->patch_vals[i];
    }

    uc_reg_write(ctx->uc, UC_X86_REG_AX, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_BX, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_CX, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_DX, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_SI, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_DI, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_BP, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_ES, &zero);
    uc_reg_write(ctx->uc, UC_X86_REG_EFLAGS, &eflags);
    uc_reg_write(ctx->uc, UC_X86_REG_CS, &cs);
    uc_reg_write(ctx->uc, UC_X86_REG_DS, &ds);
    uc_reg_write(ctx->uc, UC_X86_REG_SS, &ss);
    uc_reg_write(ctx->uc, UC_X86_REG_SP, &sp);

    if (req->break_at != 0) {
        uc_hook_add(ctx->uc, &h_brk, UC_HOOK_CODE, (void *)cb_basic_break, ctx,
                    req->break_at, req->break_at);
        brk_armed = 1;
    }

    start = 0xE8000ULL + req->entry_off;
    end = 0xE8000ULL + req->halt_off;
    uc_emu_start(ctx->uc, start, end, 0, req->count);

    if (brk_armed)
        uc_hook_del(ctx->uc, h_brk);

    uc_reg_read(ctx->uc, UC_X86_REG_CS, &cur_cs);
    uc_reg_read(ctx->uc, UC_X86_REG_IP, &cur_ip);
    res->halted = ((uint64_t)cur_cs * 16ULL + cur_ip == end) ? 1 : 0;
    res->has_break = ctx->has_break;
    memcpy(res->regs, ctx->break_regs, sizeof(res->regs));

    out_n = (uint32_t)(ctx->mem[0xC0000u] | (ctx->mem[0xC0001u] << 8));
    res->out_len = out_n;
    if (res->out_buf && res->out_cap) {
        uint32_t cpy = out_n < res->out_cap ? out_n : res->out_cap;
        memcpy(res->out_buf, ctx->mem + 0xC0010u, cpy);
    }
    ser_n = (uint32_t)(ctx->mem[0xCC000u] | (ctx->mem[0xCC001u] << 8));
    res->ser_len = ser_n;
    if (res->ser_buf && res->ser_cap) {
        uint32_t cpy = ser_n < res->ser_cap ? ser_n : res->ser_cap;
        memcpy(res->ser_buf, ctx->mem + 0xCC010u, cpy);
    }
    if (req->capture_vram && res->vram_buf) {
        memcpy(res->vram_buf, ctx->mem + 0xA0000u, 0x20000u);
        res->c0002 = ctx->mem[0xC0002u];
    }
    return 0;
}

/* ---- Machine snapshot (fork-safe) --------------------------- */
struct pc98_snapshot {
    uint8_t low_buf[LOW_MEM_SIZE];
    uint16_t regs[14];
    int window;
    int a20_open;
    pc98_pic_state_t pic[2];
    uint64_t timer_ticks;
    uint32_t pit_divisor;
    uint8_t pit_access;
    int pit_has_latch;
    uint8_t pit_latch;
    uint64_t pit_elapsed;
    uint64_t pit_last_ns;
    int irq0_in_service;
    int irq0_pending;
    uint8_t cal_mode, cal_port, cal_cmd;
    uint64_t cal_out, cal_shift;
    int cal_shift_count;
    uint8_t cal_cmd_shift, cal_time[7];
    int vsync_armed, vsync_pending, irq2_in_service;
    uint8_t mode1[8], gaiji[GAIJI_SIZE];
    uint16_t cg_code;
    uint8_t cg_line, cg_right, kcg_dot;
    dmac_t dmac;
    uint8_t fdc_mode, fdc_ctrl;
    int fdc_ndma, fdc_dma_stalled, fdc_has_cmd;
    uint8_t fdc_cmd, fdc_params[8];
    int fdc_nparams, fdc_need;
    uint8_t fdc_result[8];
    int fdc_res_len, fdc_res_pos;
    uint8_t fdc_cyl[4], fdc_last_unit;
    int fdc_seek_done;
    pc98_port_log_entry_t *port_log;
    uint32_t port_log_len;
};

static const int k_snap_regs[14] = {
    UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX,
    UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP, UC_X86_REG_SP,
    UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS,
    UC_X86_REG_IP, UC_X86_REG_EFLAGS,
};

pc98_snapshot_t *pc98_snapshot_capture(pc98_machine_t *m)
{
    pc98_snapshot_t *s;
    int i;
    if (!m || !m->low_buf)
        return NULL;
    s = calloc(1, sizeof(*s));
    if (!s)
        return NULL;
    memcpy(s->low_buf, m->low_buf, LOW_MEM_SIZE);
    for (i = 0; i < 14; i++) {
        uint32_t v = 0;
        uc_reg_read(m->uc, k_snap_regs[i], &v);
        s->regs[i] = (uint16_t)v;
    }
    s->window = m->window;
    s->a20_open = m->a20_open;
    memcpy(s->pic, m->pic, sizeof(s->pic));
    s->timer_ticks = m->timer_ticks;
    s->pit_divisor = m->pit_divisor;
    s->pit_access = m->pit_access;
    s->pit_has_latch = m->pit_has_latch;
    s->pit_latch = m->pit_latch;
    s->pit_elapsed = m->pit_elapsed;
    s->irq0_in_service = m->irq0_in_service;
    s->irq0_pending = m->irq0_pending;
    s->cal_mode = m->cal_mode;
    s->cal_port = m->cal_port;
    s->cal_cmd = m->cal_cmd;
    s->cal_out = m->cal_out;
    s->cal_shift = m->cal_shift;
    s->cal_shift_count = m->cal_shift_count;
    s->cal_cmd_shift = m->cal_cmd_shift;
    memcpy(s->cal_time, m->cal_time, 7);
    s->vsync_armed = m->vsync_armed;
    s->vsync_pending = m->vsync_pending;
    s->irq2_in_service = m->irq2_in_service;
    memcpy(s->mode1, m->mode1, sizeof(s->mode1));
    memcpy(s->gaiji, m->gaiji, sizeof(s->gaiji));
    s->cg_code = m->cg_code;
    s->cg_line = m->cg_line;
    s->cg_right = m->cg_right;
    s->kcg_dot = m->kcg_dot;
    s->dmac = m->dmac;
    s->fdc_mode = m->fdc.mode;
    s->fdc_ctrl = m->fdc.ctrl;
    s->fdc_ndma = m->fdc.ndma;
    s->fdc_dma_stalled = m->fdc.dma_stalled;
    s->fdc_has_cmd = m->fdc.has_cmd;
    s->fdc_cmd = m->fdc.cmd;
    memcpy(s->fdc_params, m->fdc.params, 8);
    s->fdc_nparams = m->fdc.nparams;
    s->fdc_need = m->fdc.need;
    memcpy(s->fdc_result, m->fdc.result, 8);
    s->fdc_res_len = m->fdc.res_len;
    s->fdc_res_pos = m->fdc.res_pos;
    memcpy(s->fdc_cyl, m->fdc.cyl, 4);
    s->fdc_last_unit = m->fdc.last_unit;
    s->fdc_seek_done = m->fdc.seek_done;
    if (m->port_log_len > 0) {
        s->port_log = malloc(m->port_log_len * sizeof(*s->port_log));
        if (s->port_log) {
            memcpy(s->port_log, m->port_log,
                   m->port_log_len * sizeof(*s->port_log));
            s->port_log_len = m->port_log_len;
        }
    }
    return s;
}

int pc98_snapshot_restore(pc98_machine_t *m, const pc98_snapshot_t *s)
{
    int i;
    if (!m || !s || !m->low_buf)
        return -1;
    memcpy(m->low_buf, s->low_buf, LOW_MEM_SIZE);
    pc98_set_window(m, s->window);
    pc98_set_a20(m, s->a20_open);
    for (i = 0; i < 14; i++) {
        uint32_t v = s->regs[i];
        uc_reg_write(m->uc, k_snap_regs[i], &v);
    }
    memcpy(m->pic, s->pic, sizeof(s->pic));
    m->timer_ticks = s->timer_ticks;
    m->pit_divisor = s->pit_divisor;
    m->pit_access = s->pit_access;
    m->pit_has_latch = s->pit_has_latch;
    m->pit_latch = s->pit_latch;
    m->pit_elapsed = s->pit_elapsed;
    m->pit_last_ns = vsync_clock_ns();
    m->mouse_last_ns = m->pit_last_ns;
    m->mpu_last_ns = m->pit_last_ns;
    m->mpu_timebase = 120u;
    m->mpu_tempo = 100u;
    m->mpu_cth_rate = 1u;
    m->irq0_in_service = s->irq0_in_service;
    m->irq0_pending = s->irq0_pending;
    m->cal_mode = s->cal_mode;
    m->cal_port = s->cal_port;
    m->cal_cmd = s->cal_cmd;
    m->cal_out = s->cal_out;
    m->cal_shift = s->cal_shift;
    m->cal_shift_count = s->cal_shift_count;
    m->cal_cmd_shift = s->cal_cmd_shift;
    memcpy(m->cal_time, s->cal_time, 7);
    m->vsync_frame = vsync_clock_ns() / VSYNC_FRAME_NS;
    m->vsync_pulse_end_ns = vsync_clock_ns() + VSYNC_PULSE_NS;
    m->vsync_armed = s->vsync_armed;
    m->vsync_pending = s->vsync_pending;
    m->irq2_in_service = s->irq2_in_service;
    memcpy(m->mode1, s->mode1, sizeof(s->mode1));
    memcpy(m->gaiji, s->gaiji, sizeof(s->gaiji));
    m->cg_code = s->cg_code;
    m->cg_line = s->cg_line;
    m->cg_right = s->cg_right;
    m->kcg_dot = s->kcg_dot;
    m->dmac = s->dmac;
    m->fdc.mode = s->fdc_mode;
    m->fdc.ctrl = s->fdc_ctrl;
    m->fdc.ndma = s->fdc_ndma;
    m->fdc.dma_stalled = s->fdc_dma_stalled;
    m->fdc.has_cmd = s->fdc_has_cmd;
    m->fdc.cmd = s->fdc_cmd;
    memcpy(m->fdc.params, s->fdc_params, 8);
    m->fdc.nparams = s->fdc_nparams;
    m->fdc.need = s->fdc_need;
    memcpy(m->fdc.result, s->fdc_result, 8);
    m->fdc.res_len = s->fdc_res_len;
    m->fdc.res_pos = s->fdc_res_pos;
    memcpy(m->fdc.cyl, s->fdc_cyl, 4);
    m->fdc.last_unit = s->fdc_last_unit;
    m->fdc.seek_done = s->fdc_seek_done;
    if (m->gfx)
        gfx_reset(m->gfx);
    if (s->port_log_len > 0) {
        if (m->port_log_cap < s->port_log_len) {
            pc98_port_log_entry_t *p = realloc(
                m->port_log, s->port_log_len * sizeof(*p));
            if (p) {
                m->port_log = p;
                m->port_log_cap = s->port_log_len;
            }
        }
        if (m->port_log_cap >= s->port_log_len) {
            memcpy(m->port_log, s->port_log,
                   s->port_log_len * sizeof(*m->port_log));
            m->port_log_len = s->port_log_len;
        }
    } else {
        m->port_log_len = 0;
    }
    return 0;
}

void pc98_snapshot_free(pc98_snapshot_t *s)
{
    if (!s)
        return;
    free(s->port_log);
    free(s);
}

/* A restore must never discard a guest disk edit. Validate sector contents
 * before changing the machine. No saved sector pointers are dereferenced. */
static int debug_media(debug_slot_t *s, fdc_t *fdc, int save)
{
    for (int i = 0; i < 4; i++) {
        fd_media_t *d = &fdc->media[i], *old = &s->fdc.media[i];
        size_t n = 0;
        if (old->has_media != d->has_media || old->n_sectors != d->n_sectors ||
            old->default_n != d->default_n || old->write_protected != d->write_protected ||
            strcmp(old->img_path, d->img_path))
            return -1;
        for (size_t j = 0; j < d->n_sectors; j++)
            n += 6u + d->sectors[j].len;
        if (save && n && !(s->media[i] = malloc(n))) return -1;
        uint8_t *pos = s->media[i];
        for (size_t j = 0; j < d->n_sectors; j++) {
            fd_sector_t *sec = d->sectors + j;
            uint8_t id[6] = {sec->c, sec->h, sec->r, sec->phys_track,
                             (uint8_t)sec->len, (uint8_t)(sec->len >> 8)};
            if (save) {
                memcpy(pos, id, sizeof(id));
                memcpy(pos + sizeof(id), sec->data, sec->len);
            } else if (memcmp(pos, id, sizeof(id)) ||
                       memcmp(pos + sizeof(id), sec->data, sec->len))
                return -1;
            pos += sizeof(id) + sec->len;
        }
    }
    return 0;
}

static uint8_t *debug_copy(const uint8_t *src, size_t len)
{
    if (!src || !len) return NULL;
    uint8_t *dst = malloc(len);
    if (dst) memcpy(dst, src, len);
    return dst;
}

/* Clone all owned buffers before installing any of them. A slot can be
 * restored repeatedly, even after the guest consumed or replaced a buffer. */
static int debug_buffers(debug_slot_t *s, const fdc_t *f, const cmt_t *c,
                         const sasi_t *d, const uint8_t *printer, uint32_t len,
                         const uint8_t *com, uint32_t head, uint32_t count, uint32_t cap)
{
    s->fdc = *f;
    s->fdc.data_in = debug_copy(f->data_in, f->data_in_need);
    s->fdc.data_out = debug_copy(f->data_out, f->data_out_len);
    s->tape = *c;
    s->tape.stream = debug_copy(c->stream, c->stream_len);
    s->tape.tx = debug_copy(c->tx, c->tx_len);
    s->tape.tx_cap = c->tx_len;
    s->tape.latches = debug_copy(c->latches, c->latches_len);
    s->tape.latches_cap = c->latches_len;
    s->sasi = *d;
    s->sasi.buf = debug_copy(d->buf, d->buf_cap);
    s->prt_len = len;
    s->printer = debug_copy(printer, len);
    s->com_len = count;
    s->com = count ? malloc(count) : NULL;
    if (s->com)
        for (uint32_t i = 0; i < count; ++i)
            s->com[i] = com[(head + i) % cap];
    return (f->data_in_need && !s->fdc.data_in) ||
           (f->data_out_len && !s->fdc.data_out) ||
           (c->stream_len && !s->tape.stream) ||
           (c->tx_len && !s->tape.tx) ||
           (c->latches_len && !s->tape.latches) ||
           (d->buf_cap && !s->sasi.buf) || (len && !s->printer) || (count && !s->com);
}

static void debug_install_buffers(pc98_machine_t *m, debug_slot_t *copy)
{
    free(m->fdc.data_in);
    free(m->fdc.data_out);
    memcpy(copy->fdc.media, m->fdc.media, sizeof(m->fdc.media));
    m->fdc = copy->fdc;
    free(m->cmt.stream);
    free(m->cmt.tx);
    free(m->cmt.latches);
    m->cmt = copy->tape;
    free(m->sasi.buf);
    memcpy(&m->sasi, &copy->sasi, offsetof(sasi_t, img_fp));
    free(m->prt_data);
    m->prt_data = copy->printer;
    m->prt_len = m->prt_cap = copy->prt_len;
    free(m->com_rx);
    m->com_rx = copy->com;
    m->com_head = 0;
    m->com_len = m->com_cap = copy->com_len;
    free(copy); /* buffer ownership transferred to the machine */
}

static void debug_devices(pc98_machine_t *m, debug_slot_t *s, int save)
{
    uint8_t *base = (uint8_t *)m;
#define TRANSFER(field, member) do {                                         \
    void *ptr = base + offsetof(pc98_machine_t, member);                      \
    if (save) memcpy(s->field, ptr, sizeof(s->field));                       \
    else memcpy(ptr, s->field, sizeof(s->field));                            \
} while (0)
    pthread_mutex_lock(&m->beep_lock);
    TRANSFER(timers, fdc_slave_isr);
    TRANSFER(keyboard, kbd_cmd_wait);
    TRANSFER(control, sys_port_c);
    TRANSFER(display, tgdc_cmd);
#undef TRANSFER
    if (save) {
        s->captured_ns = vsync_clock_ns();
        s->pp = m->pp1284;
        s->prt_ready = m->prt_ready;
        s->fdc_spin_yield = m->fdc_spin_yield;
    } else {
        m->pp1284 = s->pp;
        m->prt_ready = s->prt_ready;
        m->fdc_spin_yield = s->fdc_spin_yield;
        uint64_t now = vsync_clock_ns();
        uint64_t dt = now >= s->captured_ns ? now - s->captured_ns : 0;
        m->pit_last_ns = now;
        m->mouse_last_ns = now;
        m->vsync_frame = now / VSYNC_FRAME_NS;
        if (m->vsync_pulse_end_ns) m->vsync_pulse_end_ns += dt;
        if (m->fdc.ready_ns) m->fdc.ready_ns += dt;
        if (m->beep_mix_ns) m->beep_mix_ns += dt;
        for (unsigned i = 0; i < 1024; i++)
            if (m->beep_events[i].time_ns) m->beep_events[i].time_ns += dt;
    }
    pthread_mutex_unlock(&m->beep_lock);
}

int pc98_debug_slot(pc98_machine_t *m, unsigned slot, int save)
{
    if (!m || slot >= 9 || atomic_load(&m->worker_running)) return -1;
    size_t ext = m->ext_buf ? (size_t)m->cfg.ext_mib << 20 : 0;
    debug_slot_t *s = m->slots[slot];
    if (save) {
        s = calloc(1, sizeof(*s));
        if (!s) return -1;
        debug_devices(m, s, 1);
        if (debug_buffers(s, &m->fdc, &m->cmt, &m->sasi, m->prt_data, m->prt_len,
                          m->com_rx, m->com_head, m->com_len, m->com_cap)) {
            debug_free(s);
            return -1;
        }
        s->disk_epoch = m->disk_epoch;
        s->ide = m->ide;
        s->opna_irq_level = m->opna_irq_level;
        s->opna_irq_pending = m->opna_irq_pending;
        s->opna_slave_isr = m->opna_slave_isr;
        s->opna_master_isr = m->opna_master_isr;
        s->key_count = m->kbd_len;
        if (!(s->base = pc98_snapshot_capture(m)) ||
            uc_context_alloc(m->uc, &s->cpu) != UC_ERR_OK ||
            uc_context_save(m->uc, s->cpu) != UC_ERR_OK ||
            (m->opna && !(s->audio = opna_debug_save(m->opna))) ||
            (m->gfx && !(s->gfx = gfx_debug_save(m->gfx))) ||
            (ext && !(s->ext = malloc(ext))) ||
            (s->key_count && !(s->keys = malloc(s->key_count))) ||
            debug_media(s, &m->fdc, 1)) {
            debug_free(s);
            return -1;
        }
        if (ext) memcpy(s->ext, m->ext_buf, ext);
        pc98_kbd_peek(m, s->keys, s->key_count);
        debug_free(m->slots[slot]);
        m->slots[slot] = s;
        return 0;
    }
    if (!s) return -1;
    if (!!m->opna != !!s->audio) return -4;
    if (s->disk_epoch != m->disk_epoch || s->sasi.writes != m->sasi.writes ||
        debug_media(s, &m->fdc, 0)) return -3;
    debug_slot_t *copy = calloc(1, sizeof(*copy));
    if (!copy) return -1;
    if (debug_buffers(copy, &s->fdc, &s->tape, &s->sasi, s->printer, s->prt_len,
                      s->com, 0, s->com_len, s->com_len) ||
        pc98_snapshot_restore(m, s->base) ||
        uc_context_restore(m->uc, s->cpu) != UC_ERR_OK) {
        debug_free(copy);
        return -1;
    }
    debug_install_buffers(m, copy);
    debug_devices(m, s, 0);
    /* Preserve file handles, mutable image buffers and sector indexes. */
    for (int i = 0; i < 2; ++i)
        memcpy(&m->ide.drive[i], &s->ide.drive[i], offsetof(ide_drive_t, img_fp));
    memcpy(&m->ide.device, &s->ide.device, sizeof(ide_t) - offsetof(ide_t, device));
    if (ext) memcpy(m->ext_buf, s->ext, ext);
    if (m->opna) opna_debug_restore(m->opna, s->audio);
    m->opna_irq_level = s->opna_irq_level;
    m->opna_irq_pending = s->opna_irq_pending;
    m->opna_slave_isr = s->opna_slave_isr;
    m->opna_master_isr = s->opna_master_isr;
    if (m->gfx) gfx_debug_restore(m->gfx, s->gfx);
    pc98_kbd_clear(m);
    pc98_kbd_push(m, s->keys, s->key_count);
    m->worker_stop_pending = m->was_stopped = 0;
    memset(&m->last_stop, 0, sizeof(m->last_stop));
    memset(&m->last_wp_hit, 0, sizeof(m->last_wp_hit));
    m->history_len = m->block_len = 0;
    pc98_trace_clear(m);
    uc_ctl_flush_tb(m->uc);
    return 0;
}

/* ---- GUI Back Console & Debugger ABI (#43) ---- */
static void cb_exec_bp(uc_engine *uc, uint64_t address, uint32_t size,
                       void *user_data)
{
    pc98_machine_t *m = user_data;
    (void)size;
    m->was_stopped = 1;
    m->stopped_addr = (uint32_t)address;
    m->stopped_magic = 0;
    m->last_stop.reason = PC98_STOP_EXEC_BP;
    m->last_stop.phys_addr = (uint32_t)address;
    m->last_stop.port = 0;
    m->last_stop.value = 0;
    m->last_stop.is_out = 0;
    uc_emu_stop(uc);
}

void pc98_stop_emu(pc98_machine_t *m)
{
    if (!m || !m->uc)
        return;
    m->was_stopped = 1;
    m->last_stop.reason = PC98_STOP_USER;
    uc_emu_stop(m->uc);
}

void pc98_run_continue(pc98_machine_t *m, uint64_t budget)
{
    uint32_t cr0 = 0, cr3 = 0, eflags = 0, eip = 0;
    uint16_t ip = 0;
    uint8_t op = 0;
    uint64_t pc;
    if (!m || !m->uc)
        return;
    pc = pc98_current_lin(m);
    uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
    uc_reg_read(m->uc, UC_X86_REG_CR3, &cr3);
    uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
    if (!(eflags & 0x20000u) &&
        x86_mem_rw_lin(m->uc, cr0, cr3, (uint32_t)pc, &op, 1, 0) == 0 &&
        op == 0xF4u) { /* HLT: wake on slice/interrupt (not in V86: #GP) */
        if (cr0 & 1u) {
            uc_reg_read(m->uc, UC_X86_REG_EIP, &eip);
            eip += 1u;
            uc_reg_write(m->uc, UC_X86_REG_EIP, &eip);
        } else {
            uc_reg_read(m->uc, UC_X86_REG_IP, &ip);
            ip = (uint16_t)(ip + 1u);
            uc_reg_write(m->uc, UC_X86_REG_IP, &ip);
        }
    }
    try_irq1(m);
    m->was_stopped = 0;
    m->stopped_addr = 0;
    m->stopped_magic = 0;
    memset(&m->last_stop, 0, sizeof(m->last_stop));
    pc98_run_loop(m, budget);
    if (m->was_stopped && m->last_stop.reason == PC98_STOP_NONE) {
        m->last_stop.reason = m->stopped_magic ? PC98_STOP_MAGIC : PC98_STOP_USER;
        m->last_stop.phys_addr = m->stopped_addr;
    }
}

int pc98_step_into(pc98_machine_t *m)
{
    uint16_t cs = 0, ip = 0;
    if (!m || !m->uc)
        return PC98_STOP_NONE;
    m->was_stopped = 0;
    m->stopped_addr = 0;
    m->stopped_magic = 0;
    memset(&m->last_stop, 0, sizeof(m->last_stop));
    if (debug_execute(m, 1))
        return m->last_stop.reason;
    m->dos_idle_yield = 0;
    if (m->clear_old_excp)
        clear_unicorn_old_exception(m);
    if (m->soft_reset_pending)
        apply_soft_reset(m);
    if (m->pm_ss_fixup)
        apply_pm_ss_fixup(m);
    if ((m->cfg.timer_irq && !m->timer_suspend) || m->cfg.gdc_vsync || m->opna)
        timer_advance(m, 1);
    if (m->last_stop.reason == PC98_STOP_NONE) {
        uc_reg_read(m->uc, UC_X86_REG_CS, &cs);
        uc_reg_read(m->uc, UC_X86_REG_IP, &ip);
        m->last_stop.reason = PC98_STOP_STEP;
        m->last_stop.phys_addr = ((uint32_t)cs << 4) + ip;
    }
    return (int)m->last_stop.reason;
}

int pc98_step_over(pc98_machine_t *m, uint32_t next_phys, uint64_t budget)
{
    int added;
    if (!m || !m->uc)
        return PC98_STOP_NONE;
    added = (pc98_bp_add(m, next_phys) == 0);
    pc98_run_continue(m, budget);
    if (added)
        pc98_bp_remove(m, next_phys);
    return (int)m->last_stop.reason;
}

void pc98_reset_cpu(pc98_machine_t *m)
{
    uint16_t z = 0, cs = 0xFFFFu, ip = 0x0000u;
    uint32_t flags = 0x0002u;
    if (!m || !m->uc)
        return;
    uc_reg_write(m->uc, UC_X86_REG_AX, &z);
    uc_reg_write(m->uc, UC_X86_REG_BX, &z);
    uc_reg_write(m->uc, UC_X86_REG_CX, &z);
    uc_reg_write(m->uc, UC_X86_REG_DX, &z);
    uc_reg_write(m->uc, UC_X86_REG_SI, &z);
    uc_reg_write(m->uc, UC_X86_REG_DI, &z);
    uc_reg_write(m->uc, UC_X86_REG_BP, &z);
    uc_reg_write(m->uc, UC_X86_REG_SP, &z);
    uc_reg_write(m->uc, UC_X86_REG_DS, &z);
    uc_reg_write(m->uc, UC_X86_REG_ES, &z);
    uc_reg_write(m->uc, UC_X86_REG_SS, &z);
    uc_reg_write(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_write(m->uc, UC_X86_REG_IP, &ip);
    uc_reg_write(m->uc, UC_X86_REG_EFLAGS, &flags);
    m->was_stopped = 0;
    m->stopped_addr = 0;
    m->stopped_magic = 0;
    m->sys_port_c = 0xFFu;
    m->pit1_divisor = 1229u;
    m->pit1_access = 3;
    m->pit1_ctrl = 0x76;
    m->pit1_wr_lo = 1;
    m->beep_phase = 0;
    m->beep_gate = 0;
    m->beep_ev_gate = 0;
    m->beep_ev_divisor = 1229u;
    m->beep_mix_ns = 0;
    m->beep_ev_head = 0;
    m->beep_ev_tail = 0;
    m->soft_reset_pending = 0;
    m->pm_ss_fixup = 0;
    m->clear_old_excp = 0;
    m->dos_idle_yield = 0;
    memset(&m->last_stop, 0, sizeof(m->last_stop));
    memset(&m->counters, 0, sizeof(m->counters));
    m->vsync_frame = vsync_clock_ns() / VSYNC_FRAME_NS;
    m->vsync_pulse_end_ns = vsync_clock_ns() + VSYNC_PULSE_NS;
    m->vsync_armed = m->vsync_pending = m->irq2_in_service = 0;
    m->pit_elapsed = 0;
    m->pit_last_ns = vsync_clock_ns();
    m->mouse_last_ns = m->pit_last_ns;
    m->mpu_last_ns = m->pit_last_ns;
    m->mpu_timebase = 120u;
    m->mpu_tempo = 100u;
    m->mpu_cth_rate = 1u;
    opna_reset(m->opna);
    m->opna_irq_level = m->opna_irq_pending = 0;
    m->opna_master_isr = m->opna_slave_isr = 0;
    m->fdc_master_isr = m->fdc_slave_isr = 0;
    m->mouse_slave_isr = m->mouse_master_isr = 0;
    m->mpu_irq_pending = m->mpu_irq_in_service = 0;
    m->mpu_cmd_pending = m->mpu_data_expect = 0;
    m->mpu_wtsd_active = m->mpu_wtsd_sysex = 0;
    m->mpu_cth_enabled = 0;
    m->mpu_cth_acc = 0;
    m->mpu_last_ns = m->pit_last_ns;
    m->pic_read_isr[0] = m->pic_read_isr[1] = 0;
    if (m->gfx)
        gfx_reset(m->gfx);
}

int pc98_get_regs(pc98_machine_t *m, pc98_regs_t *out)
{
    uint32_t eflags = 0;
    if (!m || !m->uc || !out)
        return -1;
    uc_reg_read(m->uc, UC_X86_REG_AX, &out->ax);
    uc_reg_read(m->uc, UC_X86_REG_BX, &out->bx);
    uc_reg_read(m->uc, UC_X86_REG_CX, &out->cx);
    uc_reg_read(m->uc, UC_X86_REG_DX, &out->dx);
    uc_reg_read(m->uc, UC_X86_REG_SI, &out->si);
    uc_reg_read(m->uc, UC_X86_REG_DI, &out->di);
    uc_reg_read(m->uc, UC_X86_REG_BP, &out->bp);
    uc_reg_read(m->uc, UC_X86_REG_SP, &out->sp);
    uc_reg_read(m->uc, UC_X86_REG_CS, &out->cs);
    uc_reg_read(m->uc, UC_X86_REG_DS, &out->ds);
    uc_reg_read(m->uc, UC_X86_REG_ES, &out->es);
    uc_reg_read(m->uc, UC_X86_REG_SS, &out->ss);
    uc_reg_read(m->uc, UC_X86_REG_IP, &out->ip);
    uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
    out->flags = (uint16_t)(eflags & 0xFFFFu);
    return 0;
}

void pc98_get_mode(pc98_machine_t *m, pc98_mode_t *out)
{
    uint32_t cr0 = 0, cr3 = 0, eflags = 0, cr2 = 0;
    uint16_t cs = 0, ip = 0;
    if (!out)
        return;
    memset(out, 0, sizeof(*out));
    if (!m || !m->uc)
        return;
    uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
    uc_reg_read(m->uc, UC_X86_REG_CR3, &cr3);
    uc_reg_read(m->uc, UC_X86_REG_EFLAGS, &eflags);
    uc_reg_read(m->uc, UC_X86_REG_CR2, &cr2);
    uc_reg_read(m->uc, UC_X86_REG_CS, &cs);
    uc_reg_read(m->uc, UC_X86_REG_IP, &ip);
    out->cr0 = cr0;
    out->cr3 = cr3;
    out->eflags = eflags;
    out->cr2 = cr2;
    out->cs = cs;
    out->ip = ip;
    out->paging = (uint8_t)((cr0 & 0x80000000u) ? 1 : 0);
    out->is_pm = (uint8_t)((cr0 & 1u) ? 1 : 0);
    out->is_v86 = (uint8_t)((eflags & 0x20000u) ? 1 : 0);
}

int pc98_mem_read_linear(pc98_machine_t *m, uint32_t linear, uint8_t *buf,
                         uint32_t len)
{
    uint32_t cr0 = 0, cr3 = 0;
    if (!m || !m->uc || !buf)
        return -1;
    uc_reg_read(m->uc, UC_X86_REG_CR0, &cr0);
    if (!(cr0 & 0x80000000u))
        return uc_mem_read(m->uc, linear, buf, len) == UC_ERR_OK ? 0 : -1;
    uc_reg_read(m->uc, UC_X86_REG_CR3, &cr3);
    return x86_mem_rw_lin(m->uc, cr0, cr3, linear, buf, len, 0) == 0 ? 0 : -1;
}

int pc98_bp_add(pc98_machine_t *m, uint32_t phys_addr)
{
    uint32_t i;
    uc_hook h = 0;
    if (!m || !m->uc)
        return -1;
    for (i = 0; i < m->n_bps; i++) {
        if (m->bp_addrs[i] == phys_addr)
            return 1; /* already present */
    }
    if (m->n_bps == m->cap_bps) {
        uint32_t ncap = m->cap_bps ? m->cap_bps * 2u : 16u;
        uint32_t *na = realloc(m->bp_addrs, ncap * sizeof(*na));
        uc_hook *nh = realloc(m->bp_hooks, ncap * sizeof(*nh));
        if (!na || !nh) {
            if (na) m->bp_addrs = na;
            if (nh) m->bp_hooks = nh;
            return -1;
        }
        m->bp_addrs = na;
        m->bp_hooks = nh;
        m->cap_bps = ncap;
    }
    if (uc_hook_add(m->uc, &h, UC_HOOK_CODE, (void *)cb_exec_bp, m,
                    phys_addr, phys_addr) != UC_ERR_OK)
        return -1;
    m->bp_addrs[m->n_bps] = phys_addr;
    m->bp_hooks[m->n_bps] = h;
    m->n_bps++;
    return 0;
}

int pc98_bp_remove(pc98_machine_t *m, uint32_t phys_addr)
{
    uint32_t i;
    if (!m || !m->uc)
        return -1;
    for (i = 0; i < m->n_bps; i++) {
        if (m->bp_addrs[i] == phys_addr) {
            uc_hook_del(m->uc, m->bp_hooks[i]);
            m->bp_addrs[i] = m->bp_addrs[m->n_bps - 1u];
            m->bp_hooks[i] = m->bp_hooks[m->n_bps - 1u];
            m->n_bps--;
            return 0;
        }
    }
    return -1;
}

void pc98_bp_clear(pc98_machine_t *m)
{
    uint32_t i;
    if (!m || !m->uc)
        return;
    for (i = 0; i < m->n_bps; i++)
        uc_hook_del(m->uc, m->bp_hooks[i]);
    m->n_bps = 0;
}

int pc98_io_bp_add(pc98_machine_t *m, uint16_t port_start, uint16_t port_end,
                   uint8_t dir_mask, uint16_t value, uint16_t value_mask)
{
    int id;
    if (!m)
        return -1;
    if (m->n_io_bps == m->cap_io_bps) {
        uint32_t ncap = m->cap_io_bps ? m->cap_io_bps * 2u : 16u;
        void *np = realloc(m->io_bps, ncap * sizeof(*m->io_bps));
        if (!np)
            return -1;
        m->io_bps = np;
        m->cap_io_bps = ncap;
    }
    id = ++m->next_io_bp_id;
    m->io_bps[m->n_io_bps].id = id;
    m->io_bps[m->n_io_bps].port_start = port_start;
    m->io_bps[m->n_io_bps].port_end = port_end;
    m->io_bps[m->n_io_bps].dir_mask = dir_mask ? dir_mask : 3u;
    m->io_bps[m->n_io_bps].value = value;
    m->io_bps[m->n_io_bps].value_mask = value_mask;
    m->n_io_bps++;
    return id;
}

int pc98_io_bp_remove(pc98_machine_t *m, int bp_id)
{
    uint32_t i;
    if (!m)
        return -1;
    for (i = 0; i < m->n_io_bps; i++) {
        if (m->io_bps[i].id == bp_id) {
            m->io_bps[i] = m->io_bps[m->n_io_bps - 1u];
            m->n_io_bps--;
            return 0;
        }
    }
    return -1;
}

void pc98_io_bp_clear(pc98_machine_t *m)
{
    if (m)
        m->n_io_bps = 0;
}

void pc98_last_stop_reason(const pc98_machine_t *m, pc98_stop_info_t *out)
{
    if (!out)
        return;
    if (!m) {
        memset(out, 0, sizeof(*out));
        return;
    }
    *out = m->last_stop;
}

#define PC98_TRACE_RING_CAP 4096u
#define PC98_INT_LOG_CAP 512u

static void cb_mem_wp(uc_engine *uc, uc_mem_type type, uint64_t address,
                      int size, int64_t value, void *user_data)
{
    pc98_machine_t *m = user_data;
    uint16_t cs = 0, ip = 0;
    (void)type;
    uc_reg_read(uc, UC_X86_REG_CS, &cs);
    uc_reg_read(uc, UC_X86_REG_IP, &ip);
    m->last_wp_hit.phys_addr = (uint32_t)address;
    m->last_wp_hit.value = (uint32_t)value;
    m->last_wp_hit.cs = cs;
    m->last_wp_hit.ip = ip;
    m->last_wp_hit.size = (uint8_t)(size & 0xFF);
    m->was_stopped = 1;
    m->stopped_addr = ((uint32_t)cs << 4) + ip;
    m->stopped_magic = 0;
    m->last_stop.reason = PC98_STOP_MEM_WP;
    m->last_stop.phys_addr = (uint32_t)address;
    m->last_stop.port = 0;
    m->last_stop.value = (uint16_t)(value & 0xFFFFu);
    m->last_stop.is_out = 0;
    uc_emu_stop(uc);
}

static void cb_trace_code(uc_engine *uc, uint64_t address, uint32_t size,
                          void *user_data)
{
    pc98_machine_t *m = user_data;
    pc98_trace_entry_t *e;
    (void)address;
    (void)size;
    if (!m || !m->trace_enabled || !m->trace_ring)
        return;
    if (m->worker_in_slice &&
        atomic_load_explicit(&m->emu_contended, memory_order_relaxed) > 0) {
        uc_emu_stop(uc);
        return;
    }
    e = &m->trace_ring[m->trace_head];
    uc_reg_read(uc, UC_X86_REG_CS, &e->cs);
    uc_reg_read(uc, UC_X86_REG_IP, &e->ip);
    uc_reg_read(uc, UC_X86_REG_AX, &e->ax);
    uc_reg_read(uc, UC_X86_REG_BX, &e->bx);
    uc_reg_read(uc, UC_X86_REG_CX, &e->cx);
    uc_reg_read(uc, UC_X86_REG_DX, &e->dx);
    uc_reg_read(uc, UC_X86_REG_SS, &e->ss);
    uc_reg_read(uc, UC_X86_REG_SP, &e->sp);
    m->trace_head = (m->trace_head + 1u) % PC98_TRACE_RING_CAP;
    if (m->trace_len < PC98_TRACE_RING_CAP)
        m->trace_len++;
    if (m->trace_stop_cs >= 0 || m->trace_stop_sp >= 0) {
        uint32_t cs32 = e->cs;
        if (m->trace_stop_sp >= 0 && (int)e->sp <= m->trace_stop_sp &&
            (m->trace_stop_cs < 0 ||
             (int)(cs32 & 0xFFFFu) == m->trace_stop_cs)) {
            m->was_stopped = 1;
            m->last_stop.reason = PC98_STOP_EXEC_BP;
            m->last_stop.phys_addr =
                (uint32_t)((uint32_t)e->ss << 4) + e->sp;
            uc_emu_stop(uc);
            return;
        }
        if (m->trace_stop_cs >= 0 &&
            (int)(cs32 & 0xFFFFu) == m->trace_stop_cs &&
            (m->trace_stop_ip < 0 || (int)e->ip >= m->trace_stop_ip)) {
            m->was_stopped = 1;
            m->last_stop.reason = PC98_STOP_EXEC_BP;
            m->last_stop.phys_addr =
                (uint32_t)((cs32 & 0xFFFFu) << 4) + e->ip;
            uc_emu_stop(uc);
        }
    }
}

int pc98_wp_add(pc98_machine_t *m, uint32_t phys_start, uint32_t phys_end)
{
    uc_hook h = 0;
    int id;
    if (!m || !m->uc || phys_end < phys_start)
        return -1;
    if (m->n_wps == m->cap_wps) {
        uint32_t ncap = m->cap_wps ? m->cap_wps * 2u : 8u;
        void *np = realloc(m->wps, ncap * sizeof(*m->wps));
        if (!np)
            return -1;
        m->wps = np;
        m->cap_wps = ncap;
    }
    if (uc_hook_add(m->uc, &h, UC_HOOK_MEM_WRITE, (void *)cb_mem_wp, m,
                    phys_start, phys_end) != UC_ERR_OK)
        return -1;
    id = ++m->next_wp_id;
    m->wps[m->n_wps].id = id;
    m->wps[m->n_wps].start = phys_start;
    m->wps[m->n_wps].end = phys_end;
    m->wps[m->n_wps].hook = h;
    m->n_wps++;
    return id;
}

int pc98_wp_remove(pc98_machine_t *m, int wp_id)
{
    uint32_t i;
    if (!m || !m->uc)
        return -1;
    for (i = 0; i < m->n_wps; i++) {
        if (m->wps[i].id == wp_id) {
            uc_hook_del(m->uc, m->wps[i].hook);
            m->wps[i] = m->wps[m->n_wps - 1u];
            m->n_wps--;
            return 0;
        }
    }
    return -1;
}

void pc98_wp_clear(pc98_machine_t *m)
{
    uint32_t i;
    if (!m || !m->uc)
        return;
    for (i = 0; i < m->n_wps; i++)
        uc_hook_del(m->uc, m->wps[i].hook);
    m->n_wps = 0;
}

void pc98_wp_last_hit(const pc98_machine_t *m, pc98_wp_hit_t *out)
{
    if (!out)
        return;
    if (!m) {
        memset(out, 0, sizeof(*out));
        return;
    }
    *out = m->last_wp_hit;
}

void pc98_trace_enable(pc98_machine_t *m, int enable)
{
    if (!m || !m->uc)
        return;
    if (enable) {
        if (!m->trace_ring)
            m->trace_ring = calloc(PC98_TRACE_RING_CAP, sizeof(*m->trace_ring));
        if (!m->int_ring)
            m->int_ring = calloc(PC98_INT_LOG_CAP, sizeof(*m->int_ring));
        if (!m->trace_ring || !m->int_ring)
            return;
        if (!m->h_trace) {
            if (uc_hook_add(m->uc, &m->h_trace, UC_HOOK_CODE,
                            (void *)cb_trace_code, m, 1, 0) != UC_ERR_OK)
                return;
        }
        m->trace_enabled = 1;
    } else {
        m->trace_enabled = 0;
        if (m->h_trace) {
            uc_hook_del(m->uc, m->h_trace);
            m->h_trace = 0;
        }
    }
}

void pc98_trace_stop_cs(pc98_machine_t *m, int cs)
{
    if (m)
        m->trace_stop_cs = cs;
}

void pc98_trace_stop_ip(pc98_machine_t *m, int ip)
{
    if (m)
        m->trace_stop_ip = ip;
}

void pc98_trace_stop_sp(pc98_machine_t *m, int sp)
{
    if (m)
        m->trace_stop_sp = sp;
}

void pc98_trace_clear(pc98_machine_t *m)
{
    if (!m)
        return;
    m->trace_head = 0;
    m->trace_len = 0;
    m->int_head = 0;
    m->int_len = 0;
}

uint32_t pc98_trace_read(const pc98_machine_t *m, pc98_trace_entry_t *out,
                         uint32_t cap)
{
    uint32_t count, start, i;
    if (!m || !out || !m->trace_ring || cap == 0 || m->trace_len == 0)
        return 0;
    count = m->trace_len < cap ? m->trace_len : cap;
    start = (m->trace_head + PC98_TRACE_RING_CAP - count) % PC98_TRACE_RING_CAP;
    for (i = 0; i < count; i++)
        out[i] = m->trace_ring[(start + i) % PC98_TRACE_RING_CAP];
    return count;
}

uint32_t pc98_int_log_read(const pc98_machine_t *m, pc98_int_log_entry_t *out,
                           uint32_t cap)
{
    uint32_t count, start, i;
    if (!m || !out || !m->int_ring || cap == 0 || m->int_len == 0)
        return 0;
    count = m->int_len < cap ? m->int_len : cap;
    start = (m->int_head + PC98_INT_LOG_CAP - count) % PC98_INT_LOG_CAP;
    for (i = 0; i < count; i++)
        out[i] = m->int_ring[(start + i) % PC98_INT_LOG_CAP];
    return count;
}

void pc98_get_access_counters(const pc98_machine_t *m,
                              pc98_access_counters_t *out)
{
    if (!out)
        return;
    if (!m) {
        memset(out, 0, sizeof(*out));
        return;
    }
    *out = m->counters;
    out->fixups = m->diag_fixups;
    out->irq0 = m->diag_irq0;
    out->irq1 = m->diag_irq1;
    out->clear_excp = m->diag_clear_excp;
}

int pc98_enable_opna(pc98_machine_t *m)
{
    if (!m)
        return -1;
    if (!m->opna) {
        const uint8_t memsw4 = 0x08; /* FM music enabled by default. */
        m->opna = opna_create();
        if (m->opna)
            uc_mem_write(m->uc, 0xA3FEEu, &memsw4, sizeof(memsw4));
    }
    return m->opna ? 0 : -1;
}

static void beep_mix_pcm(pc98_machine_t *m, int16_t *pcm, size_t frames)
{
    uint8_t clk = 0;
    uint32_t base_hz;
    uint32_t cur_div = 0;
    uint64_t inc = 0;
    uint64_t now_ns, start_ns, span_ns;
    size_t i;

    if (!m || !pcm || !frames)
        return;
    clk = m->sys_clk_501;
    base_hz = (clk & 0x80u) ? 1996800u : 2457600u;

    now_ns = vsync_clock_ns();
    span_ns = ((uint64_t)frames * 1000000000ull) / 48000ull;
    {
        uint64_t drift = (now_ns >= m->beep_mix_ns)
                             ? (now_ns - m->beep_mix_ns)
                             : (m->beep_mix_ns - now_ns);
        if (m->beep_mix_ns == 0u || drift > 250000000ull) {
            start_ns = (now_ns > span_ns) ? (now_ns - span_ns) : 0u;
        } else {
            start_ns = m->beep_mix_ns;
        }
    }

    for (i = 0; i < frames; i++) {
        uint64_t t_ns = start_ns + ((uint64_t)i * 1000000000ull) / 48000ull;
        int32_t sum = 0;
        int32_t l, r;
        unsigned k;

        while (m->beep_ev_tail != m->beep_ev_head &&
               m->beep_events[m->beep_ev_tail].time_ns <= t_ns) {
            m->beep_ev_gate = m->beep_events[m->beep_ev_tail].gate;
            m->beep_ev_divisor = m->beep_events[m->beep_ev_tail].divisor;
            m->beep_ev_tail = (m->beep_ev_tail + 1u) & 1023u;
        }
        if (!m->beep_ev_gate || m->beep_ev_divisor == 0u ||
            (m->beep_ev_divisor & 0xFF80u) == 0u) {
            m->beep_gate = 0;
            m->beep_phase = 0;
            continue;
        }
        if (!m->beep_gate) {
            m->beep_gate = 1;
            m->beep_phase = 0;
        }
        if (cur_div != m->beep_ev_divisor) {
            cur_div = m->beep_ev_divisor;
            /* Beep frequency is base_hz / divisor (NP21W beep_hzset); 4x
             * oversampled square wave per 48 kHz output frame, peak ~2048
             * (matches NP21W's default beeper volume). */
            inc = ((uint64_t)base_hz << 32) / ((uint64_t)cur_div * 192000ull);
        }
        for (k = 0; k < 4u; k++) {
            m->beep_phase += (uint32_t)inc;
            sum += (m->beep_phase & 0x80000000u) ? 1 : -1;
        }
        sum *= 512;
        l = (int32_t)pcm[2 * i] + sum;
        r = (int32_t)pcm[2 * i + 1] + sum;
        pcm[2 * i] = (int16_t)(l < -32768 ? -32768 : (l > 32767 ? 32767 : l));
        pcm[2 * i + 1] = (int16_t)(r < -32768 ? -32768 : (r > 32767 ? 32767 : r));
    }
    m->beep_mix_ns = start_ns + span_ns;
}

size_t pc98_read_opna_pcm(pc98_machine_t *m, int16_t *pcm, size_t frames)
{
    size_t got;
    if (!m || !pcm || !frames)
        return 0;
    if (m->opna) {
        got = opna_read_pcm(m->opna, pcm, frames);
    } else {
        memset(pcm, 0, frames * 2u * sizeof(*pcm));
        got = frames;
    }
    pthread_mutex_lock(&m->beep_lock);
    beep_mix_pcm(m, pcm, got);
    pthread_mutex_unlock(&m->beep_lock);
    if (m->sb16 && atomic_load_explicit(&m->sb16_enabled, memory_order_acquire))
        sb16_mix_pcm(m->sb16, pcm, got);
    return got;
}

void pc98_set_opna_mix(pc98_machine_t *m, int fm_percent, int ssg_percent)
{
    opna_set_mix(m ? m->opna : NULL, fm_percent, ssg_percent);
}
void pc98_set_gdc_clock_override(pc98_machine_t *m, int v)
{
    gfx_set_clock_override(m ? m->gfx : NULL, v);
}
int pc98_get_gdc_clock_override(const pc98_machine_t *m)
{
    return gfx_clock_override(m ? m->gfx : NULL);
}
int pc98_get_gdc_clock(const pc98_machine_t *m)
{
    return gfx_clock_effective(m ? m->gfx : NULL);
}

void pc98_set_machine_model(pc98_machine_t *m, int model)
{
    if (!m)
        return;
    if (model < 0 || model > 2)
        model = 2;
    m->cfg.machine_model = model;
    if (m->gfx)
        gfx_set_machine_model(m->gfx, model);
}

int pc98_get_machine_model(const pc98_machine_t *m)
{
    if (!m)
        return 2;
    return m->cfg.machine_model;
}

void pc98_set_dipsw(pc98_machine_t *m, const uint8_t dipsw[3])
{
    if (!m || !dipsw)
        return;
    m->dipsw[0] = dipsw[0];
    m->dipsw[1] = dipsw[1];
    m->dipsw[2] = dipsw[2];
}

void pc98_get_dipsw(const pc98_machine_t *m, uint8_t out[3])
{
    if (!out)
        return;
    if (!m) {
        out[0] = 0x3Eu;
        out[1] = 0x73u;
        out[2] = 0x7Bu;
        return;
    }
    out[0] = m->dipsw[0];
    out[1] = m->dipsw[1];
    out[2] = m->dipsw[2];
}

void pc98_set_midi_enabled(pc98_machine_t *m, int enabled)
{
    if (!m)
        return;
    atomic_store_explicit(&m->mpu_enabled, enabled ? 1 : 0, memory_order_release);
    if (!enabled) {
        m->mpu_uart = 0;
        m->mpu_cmd_pending = 0;
        m->mpu_data_expect = 0;
        m->mpu_wtsd_active = 0;
        m->mpu_wtsd_sysex = 0;
        m->mpu_cth_enabled = 0;
        m->mpu_cth_acc = 0;
        m->mpu_irq_pending = 0;
        m->mpu_irq_in_service = 0;
        m->mpu_rx_head = m->mpu_rx_tail = m->mpu_rx_len = 0;
        atomic_store_explicit(&m->mpu_tx_head, 0u, memory_order_release);
        atomic_store_explicit(&m->mpu_tx_tail, 0u, memory_order_release);
    }
}

int pc98_get_midi_enabled(const pc98_machine_t *m)
{
    return m ? atomic_load_explicit(&m->mpu_enabled, memory_order_acquire) : 0;
}

uint32_t pc98_read_midi_tx(pc98_machine_t *m, uint8_t *out, uint32_t cap)
{
    uint32_t n = 0;
    uint32_t head, tail;
    if (!m || !out || cap == 0)
        return 0;
    head = atomic_load_explicit(&m->mpu_tx_head, memory_order_acquire);
    tail = atomic_load_explicit(&m->mpu_tx_tail, memory_order_relaxed);
    while (n < cap && tail != head) {
        out[n++] = m->mpu_tx_q[tail];
        tail = (tail + 1u) & 4095u;
    }
    if (n > 0)
        atomic_store_explicit(&m->mpu_tx_tail, tail, memory_order_release);
    return n;
}

void pc98_set_sb16_enabled(pc98_machine_t *m, int enabled)
{
    if (!m)
        return;
    if (enabled && !m->sb16) {
        m->sb16 = sb16_create();
        if (!m->sb16)
            return;
    }
    atomic_store_explicit(&m->sb16_enabled, enabled ? 1 : 0, memory_order_release);
    if (!enabled) {
        m->sb16_irq_in_service = 0;
        if (m->sb16)
            sb16_reset(m->sb16);
    }
}

int pc98_get_sb16_enabled(const pc98_machine_t *m)
{
    return m ? atomic_load_explicit(&m->sb16_enabled, memory_order_acquire) : 0;
}

void pc98_get_sb16_debug(const pc98_machine_t *m, uint8_t out[72])
{
    if (!out)
        return;
    if (!m || !m->sb16) {
        memset(out, 0, 72);
        return;
    }
    sb16_debug(m->sb16, out);
    out[0] = (uint8_t)(atomic_load_explicit(&m->sb16_enabled, memory_order_acquire) ? 1 : 0);
}

static int normalize_mouse_irq_rate(int hz)
{
    if (hz == 15 || hz == 30 || hz == 60 || hz == 120)
        return hz;
    return 120;
}

void pc98_set_mouse_irq_rate(pc98_machine_t *m, int hz)
{
    if (!m)
        return;
    atomic_store_explicit(&m->mouse_irq_rate_cap, normalize_mouse_irq_rate(hz),
                          memory_order_release);
}

int pc98_get_mouse_irq_rate(const pc98_machine_t *m)
{
    int cap;
    if (!m)
        return 120;
    cap = atomic_load_explicit(&m->mouse_irq_rate_cap, memory_order_acquire);
    return cap > 0 ? cap : 120;
}

void pc98_set_memsw(pc98_machine_t *m, const uint8_t memsw[8])
{
    unsigned i;
    if (!m || !m->uc || !memsw)
        return;
    for (i = 0; i < 8; i++)
        uc_mem_write(m->uc, 0xA3FE2u + 4u * i, &memsw[i], 1);
}

void pc98_get_memsw(const pc98_machine_t *m, uint8_t out[8])
{
    unsigned i;
    if (!out)
        return;
    if (!m || !m->uc) {
        static const uint8_t def_memsw[8] = {
            0x48u, 0x05u, 0x04u, 0x00u, 0x01u, 0x00u, 0x00u, 0x6Eu
        };
        memcpy(out, def_memsw, 8);
        return;
    }
    for (i = 0; i < 8; i++)
        uc_mem_read(m->uc, 0xA3FE2u + 4u * i, &out[i], 1);
}

int pc98_load_opna_rhythm_rom(pc98_machine_t *m, const uint8_t *data, uint32_t len)
{
    return opna_load_rhythm_rom(m ? m->opna : NULL, data, len);
}

void pc98_get_opna_ssg_debug(const pc98_machine_t *m, uint8_t out[14])
{
    if (out)
        opna_ssg_debug(m ? m->opna : NULL, out);
}

void pc98_get_opna_adpcm_debug(const pc98_machine_t *m, uint8_t out[8])
{
    if (out)
        opna_adpcm_debug(m ? m->opna : NULL, out);
}

void pc98_get_opna_rhythm_debug(pc98_machine_t *m, uint8_t out[8])
{
    if (out)
        opna_rhythm_debug(m ? m->opna : NULL, out);
}

void pc98_get_opna_pcm86_debug(pc98_machine_t *m, uint8_t out[8])
{
    if (out)
        opna_pcm86_debug(m ? m->opna : NULL, out);
}

void pc98_get_opna_debug(const pc98_machine_t *m, uint8_t out[24])
{
    if (out)
        opna_debug(m ? m->opna : NULL, out);
}

unsigned pc98_debug_flags(const pc98_machine_t *m)
{
    return gfx_debug_flags(m ? m->gfx : NULL);
}

void pc98_get_gdc_debug(const pc98_machine_t *m, uint8_t out[72])
{
    if (out)
        gfx_debug_state(m ? m->gfx : NULL, out);
}

int pc98_get_pegc_state(const pc98_machine_t *m, uint8_t out[768])
{
    return gfx_pegc_state(m ? m->gfx : NULL, out);
}

void pc98_get_crt_info(const pc98_machine_t *m, pc98_crt_info_t *out)
{
    if (!out)
        return;
    memset(out, 0, sizeof(*out));
    if (!m)
        return;
    if (m->gfx) {
        out->mode_68 = (uint8_t)gfx_mode_68(m->gfx);
        out->mode_6a = (uint8_t)gfx_mode_6a(m->gfx);
        out->grcg_mode = (uint8_t)gfx_grcg_mode(m->gfx);
        out->disp_bank = (uint8_t)gfx_disp_bank(m->gfx);
        out->draw_bank = (uint8_t)gfx_draw_bank(m->gfx);
    } else {
        out->mode_68 = (uint8_t)((m->mode1[2] ? 0x08u : 0u) | (m->kcg_dot ? 0x20u : 0u));
    }
    if (m->low_buf) {
        out->wa_crt_mode = m->low_buf[0x053Cu];
        out->wa_prxcrt = m->low_buf[0x054Cu];
        out->wa_prxdupd = m->low_buf[0x054Du];
    }
    out->is_200 = (uint8_t)(m->gfx && gfx_is_200(m->gfx));
}

void pc98_serial_dump_enable(pc98_machine_t *m, int enable)
{
    if (!m)
        return;
    m->serial_dump_enabled = enable ? 1 : 0;
    if (!m->serial_dump_enabled) {
        m->serial_head = 0;
        m->serial_len = 0;
    }
}

uint32_t pc98_serial_dump_read(pc98_machine_t *m, pc98_serial_event_t *out,
                               uint32_t cap)
{
    uint32_t n = 0;
    if (!m || !out || !m->serial_ring || cap == 0)
        return 0;
    while (n < cap && m->serial_len > 0) {
        out[n++] = m->serial_ring[m->serial_head];
        m->serial_head = (m->serial_head + 1u) % m->serial_cap;
        m->serial_len--;
    }
    return n;
}

uint32_t pc98_heatmap_diff(pc98_machine_t *m, uint8_t *shadow_1mib,
                           uint8_t *out_dirty_256)
{
    uint32_t i, dirty = 0;
    if (!m || !m->low_buf || !shadow_1mib || !out_dirty_256)
        return 0;
    for (i = 0; i < 256u; i++) {
        uint32_t off = i * 0x1000u;
        if (memcmp(m->low_buf + off, shadow_1mib + off, 0x1000u) != 0) {
            memcpy(shadow_1mib + off, m->low_buf + off, 0x1000u);
            out_dirty_256[i] = 1u;
            dirty++;
        } else {
            out_dirty_256[i] = 0u;
        }
    }
    return dirty;
}

uint32_t pc98_heatmap_diff_events(pc98_machine_t *m, uint8_t *shadow_1mib,
                                  uint8_t *out_dirty_256,
                                  pc98_mem_change_t *out_changes,
                                  uint32_t max_changes)
{
    uint32_t i, n_chg = 0;
    if (!m || !m->low_buf || !shadow_1mib || !out_dirty_256)
        return 0;
    for (i = 0; i < 256u; i++) {
        uint32_t off = i * 0x1000u;
        if (memcmp(m->low_buf + off, shadow_1mib + off, 0x1000u) != 0) {
            if (out_changes && n_chg < max_changes) {
                uint32_t k;
                for (k = 0; k < 0x1000u && n_chg < max_changes; k++) {
                    uint8_t nv = m->low_buf[off + k];
                    uint8_t ov = shadow_1mib[off + k];
                    if (nv != ov) {
                        out_changes[n_chg].phys_addr = off + k;
                        out_changes[n_chg].old_val = ov;
                        out_changes[n_chg].new_val = nv;
                        out_changes[n_chg].pad[0] = 0;
                        out_changes[n_chg].pad[1] = 0;
                        n_chg++;
                    }
                }
            }
            memcpy(shadow_1mib + off, m->low_buf + off, 0x1000u);
            out_dirty_256[i] = 1u;
        } else {
            out_dirty_256[i] = 0u;
        }
    }
    return n_chg;
}

uint32_t pc98_io_map_drain(pc98_machine_t *m, uint8_t *out_rw_256,
                           uint8_t *out_val_256)
{
    uint32_t i, active = 0;
    if (!m || !out_rw_256)
        return 0;
    for (i = 0; i < 256u; i++) {
        out_rw_256[i] = m->io_rw[i];
        if (m->io_rw[i])
            active++;
        m->io_rw[i] = 0;
        if (out_val_256)
            out_val_256[i] = m->io_last[i];
    }
    return active;
}

static uint64_t mono_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

void pc98_emu_lock(pc98_machine_t *m)
{
    if (!m)
        return;
    atomic_fetch_add(&m->emu_waiters, 1);
    if (pthread_mutex_trylock(&m->emu_lock) != 0) {
        /* Never call uc_emu_stop(m->uc) from another thread: Unicorn/QEMU TCG
         * is not thread-safe against asynchronous uc_emu_stop() and corrupts
         * guest CPU registers/IP/SP. Instead, signal emu_contended so the
         * worker thread yields cleanly at the next chunk boundary (<= 4096
         * insns) or inside cb_trace_code on the worker thread itself. */
        atomic_fetch_add(&m->emu_contended, 1);
        pthread_mutex_lock(&m->emu_lock);
        atomic_fetch_sub(&m->emu_contended, 1);
    }
}

void pc98_emu_unlock(pc98_machine_t *m)
{
    if (!m)
        return;
    atomic_fetch_sub(&m->emu_waiters, 1);
    pthread_cond_broadcast(&m->worker_cond);
    pthread_mutex_unlock(&m->emu_lock);
}

static void *worker_thread_fn(void *arg)
{
    pc98_machine_t *m = (pc98_machine_t *)arg;
    uint64_t win_start = mono_ns();
    uint64_t win_insns = 0;
    for (;;) {
        uint64_t ips_limit;
        uint64_t slice = 20000u;
        pthread_mutex_lock(&m->emu_lock);
        while (!atomic_load(&m->worker_exit) &&
               (!atomic_load(&m->worker_running) || atomic_load(&m->emu_waiters) > 0)) {
            pthread_cond_wait(&m->worker_cond, &m->emu_lock);
            win_start = mono_ns();
            win_insns = 0;
        }
        if (atomic_load(&m->worker_exit)) {
            pthread_mutex_unlock(&m->emu_lock);
            break;
        }
        if (m->fdc_spin_yield) {
            /* Yield briefly during FDC MSR polling so OPNA BGM (INT 14h),
             * VSYNC (INT 0Ah), and host UI keep running instead of halting. */
            m->fdc_spin_yield = 0;
            pthread_mutex_unlock(&m->emu_lock);
            struct timespec req = {0, 200000};
            nanosleep(&req, NULL);
            continue;
        }
        ips_limit = m->worker_ips_limit;
        if (ips_limit > 0) {
            uint64_t now = mono_ns();
            uint64_t elapsed_ns = now > win_start ? now - win_start : 0;
            if (elapsed_ns >= 20000000ull) {
                win_start = now;
                win_insns = 0;
                elapsed_ns = 0;
            }
            uint64_t budget = (ips_limit * (elapsed_ns + 1000000ull)) / 1000000000ull;
            if (win_insns >= budget) {
                pthread_mutex_unlock(&m->emu_lock);
                struct timespec req = {0, 500000};
                nanosleep(&req, NULL);
                continue;
            }
            uint64_t rem = budget - win_insns;
            if (rem < slice)
                slice = rem ? rem : 1;
        }
        m->worker_in_slice = 1;
        pc98_run_continue(m, slice);
        m->worker_in_slice = 0;
        win_insns += slice;
        if (m->last_stop.reason == 2 || m->last_stop.reason == 3 ||
            m->last_stop.reason == 4 || m->last_stop.reason == 6 ||
            m->last_stop.reason == PC98_STOP_CPU_ERROR ||
            m->last_stop.reason == PC98_STOP_DISK_ERROR) {
            atomic_store(&m->worker_running, 0);
            m->worker_stop_pending = 1;
            m->worker_stop_info = m->last_stop;
        }
        pthread_mutex_unlock(&m->emu_lock);
    }
    return NULL;
}

void pc98_worker_set_running(pc98_machine_t *m, int running, uint64_t ips_limit)
{
    if (!m)
        return;
    pc98_emu_lock(m);
    if (!m->worker_started) {
        if (pthread_create(&m->worker_thread, NULL, worker_thread_fn, m) == 0)
            m->worker_started = 1;
    }
    atomic_store(&m->worker_running, running ? 1 : 0);
    m->worker_ips_limit = ips_limit;
    pc98_emu_unlock(m);
}

int pc98_worker_take_stop(pc98_machine_t *m, pc98_stop_info_t *out)
{
    int pending = 0;
    if (!m)
        return 0;
    pc98_emu_lock(m);
    if (m->worker_stop_pending) {
        if (out)
            *out = m->worker_stop_info;
        m->worker_stop_pending = 0;
        pending = 1;
    }
    pc98_emu_unlock(m);
    return pending;
}

uint32_t pc98_render_frame_rgb24(pc98_machine_t *m, uint8_t *out_rgb24,
                                 uint32_t cap, int layer_mode)
{
    uint32_t ret;
    if (!m)
        return 0;
    if (!m->worker_started || !m->gfx_snap || !m->tvram_snap) {
        return gfx_render_rgb24(m->gfx, m->low_buf, m->font, m->font_len,
                                out_rgb24, cap, layer_mode);
    }
    pthread_mutex_lock(&m->render_lock);
    pc98_emu_lock(m);
    if (m->gfx) {
        gfx_set_text_20rows(m->gfx, (m->low_buf[0x053Cu] & 1u) != 0);
        gfx_snapshot_prepare(m->gfx_snap, m->gfx);
    }
    memcpy(m->bda_snap, m->low_buf + 0x053Eu, sizeof(m->bda_snap));
    memcpy(m->tvram_snap, m->low_buf + 0xA0000u, 0x4000u);
    pc98_emu_unlock(m);
    ret = gfx_render_rgb24_tvram(m->gfx ? m->gfx_snap : NULL,
                                 m->bda_snap, m->tvram_snap,
                                 m->font, m->font_len,
                                 out_rgb24, cap, layer_mode);
    pthread_mutex_unlock(&m->render_lock);
    return ret;
}

static int hdd_parse_header(const char *path, FILE **out_fp, long *out_file_len,
                            uint32_t *out_data_off, uint32_t *out_bps,
                            uint32_t *out_spt, uint32_t *out_heads,
                            uint32_t *out_cyls)
{
    FILE *fp;
    uint8_t hdr[512];
    long file_len;
    uint32_t data_off = 0, bps = 512, spt = 17, heads = 8, cyls = 0;
    const char *ext;
    if (!path)
        return -1;
    fp = pc98_fopen_utf8(path, "r+b");
    if (!fp)
        fp = pc98_fopen_utf8(path, "rb");
    if (!fp)
        return -1;
    if (fseek(fp, 0, SEEK_END) != 0 || (file_len = ftell(fp)) <= 0 ||
        fseek(fp, 0, SEEK_SET) != 0) {
        fclose(fp);
        return -1;
    }
    memset(hdr, 0, sizeof(hdr));
    if (fread(hdr, 1, sizeof(hdr), fp) < 32) {
        fclose(fp);
        return -1;
    }
    ext = strrchr(path, '.');
    if (memcmp(hdr, "T98HDDIMAGE.R0\0", 15) == 0 && file_len >= 512) {
        data_off = read_le32(hdr + 0x110);
        cyls = read_le32(hdr + 0x114);
        heads = (uint32_t)(hdr[0x118] | (hdr[0x119] << 8));
        spt = (uint32_t)(hdr[0x11A] | (hdr[0x11B] << 8));
        bps = (uint32_t)(hdr[0x11C] | (hdr[0x11D] << 8));
    } else if (ext && (strcasecmp(ext, ".hdi") == 0) && file_len >= 4096) {
        data_off = read_le32(hdr + 0x08);
        bps = read_le32(hdr + 0x10);
        spt = read_le32(hdr + 0x14);
        heads = read_le32(hdr + 0x18);
        cyls = read_le32(hdr + 0x1C);
    } else {
        data_off = 0;
        bps = 512;
        spt = 17;
        heads = 8;
        cyls = (uint32_t)((uint64_t)file_len / (bps * spt * heads));
    }
    if ((long)data_off >= file_len || (bps != 256 && bps != 512)) {
        fclose(fp);
        return -1;
    }
    *out_fp = fp;
    *out_file_len = file_len;
    *out_data_off = data_off;
    *out_bps = bps;
    *out_spt = spt;
    *out_heads = heads;
    *out_cyls = cyls;
    return 0;
}

int pc98_swap_media(pc98_machine_t *m, int drive_id, const char *path_or_null)
{
    if (!m)
        return -1;
    if (drive_id == 1 || drive_id == 2) {
        /* FDD units are attached independently of media presence: ejecting
         * a disk must not clear DISK_EQUIP's attached-drive bit (ST3 FAULT). */
        uint32_t mask = m->fdc.drives_mask ? m->fdc.drives_mask : 1u;
        if (!path_or_null || !path_or_null[0]) {
            pc98_fdc_clear_media_drive(m, drive_id);
            return 0;
        }
        mask |= (1u << (drive_id - 1));
        pc98_fdc_set_drives_mask(m, mask);
        return pc98_fdc_load_file_drive(m, drive_id, path_or_null);
    }
    if (drive_id == 3 || drive_id == 4) m->disk_epoch++;
    if (drive_id == 3) {
        FILE *fp = NULL;
        long file_len = 0;
        uint32_t data_off = 0, bps = 512, spt = 0, heads = 0, cyls = 0;
        if (!path_or_null || !path_or_null[0]) {
            ide_drive_eject(&m->ide, 0);
            sasi_init(&m->sasi, 0);
            return 0;
        }
        if (hdd_parse_header(path_or_null, &fp, &file_len, &data_off,
                             &bps, &spt, &heads, &cyls) != 0)
            return -1;
        fclose(fp);
        if (bps == 256) {
            ide_drive_eject(&m->ide, 0);
            return pc98_sasi_load_file(m, path_or_null);
        }
        sasi_init(&m->sasi, 0);
        return pc98_ide_load_file(m, path_or_null);
    }
    if (drive_id == 4) {
        /* Primary IDE slave (ATA unit 1).  The controller must already
         * be present; HDD1's image stays mounted on the master. */
        if (!path_or_null || !path_or_null[0]) {
            ide_drive_eject(&m->ide, 1);
            return 0;
        }
        return ide_load_file_slot(m, 1, path_or_null);
    }
    return -1;
}

int pc98_sasi_load_file(pc98_machine_t *m, const char *path)
{
    FILE *fp = NULL;
    long file_len = 0;
    uint32_t data_off = 0, bps = 256, spt = 33, heads = 4, cyls = 0, total = 0;
    char *copy;
    if (!m || !path)
        return -1;
    if (hdd_parse_header(path, &fp, &file_len, &data_off,
                         &bps, &spt, &heads, &cyls) != 0)
        return -1;
    total = (uint32_t)(((uint64_t)file_len - data_off) / bps);
    if (cyls == 0 && spt && heads)
        cyls = total / (spt * heads);
    copy = malloc(strlen(path) + 1);
    if (!copy) { fclose(fp); return -1; }
    strcpy(copy, path);
    m->disk_epoch++;
    sasi_init(&m->sasi, 1);
    m->sasi.img_path = copy;
    m->sasi.img_fp = fp;
    m->sasi.img_data_off = data_off;
    m->sasi.img_total_lbas = total;
    m->sasi.sector_size = (uint16_t)bps;
    m->sasi.sectors = (uint8_t)(spt ? spt : 33u);
    m->sasi.heads = (uint8_t)(heads ? heads : 4u);
    m->sasi.cylinders = (uint16_t)(cyls ? cyls : 310u);
    if (total > 0 && (uint64_t)total * bps <= 128u * 1024u * 1024u) {
        size_t bytes = (size_t)total * bps;
        uint8_t *cache = malloc(bytes);
        if (cache) {
            if (fseek(fp, (long)data_off, SEEK_SET) == 0 &&
                fread(cache, 1, bytes, fp) == bytes) {
                m->sasi.img_cache = cache;
            } else {
                free(cache);
            }
        }
    }
    return 0;
}

static int ide_load_file_slot(pc98_machine_t *m, int slot, const char *path)
{
    ide_drive_t *d;
    FILE *fp;
    uint8_t hdr[512];
    long file_len;
    uint32_t data_off = 0, bps = 512, spt = 17, heads = 8, cyls = 0, total = 0;
    const char *ext;
    if (!m || !path || slot < 0 || slot > 1)
        return -1;
    m->disk_epoch++;
    d = &m->ide.drive[slot];
    fp = pc98_fopen_utf8(path, "r+b");
    if (!fp)
        fp = pc98_fopen_utf8(path, "rb");
    if (!fp)
        return -1;
    if (fseek(fp, 0, SEEK_END) != 0 || (file_len = ftell(fp)) <= 0 ||
        fseek(fp, 0, SEEK_SET) != 0) {
        fclose(fp);
        return -1;
    }
    memset(hdr, 0, sizeof(hdr));
    if (fread(hdr, 1, sizeof(hdr), fp) < 32) {
        fclose(fp);
        return -1;
    }
    ext = strrchr(path, '.');
    if (memcmp(hdr, "T98HDDIMAGE.R0\0", 15) == 0 && file_len >= 512) {
        data_off = read_le32(hdr + 0x110);
        cyls = read_le32(hdr + 0x114);
        heads = (uint32_t)(hdr[0x118] | (hdr[0x119] << 8));
        spt = (uint32_t)(hdr[0x11A] | (hdr[0x11B] << 8));
        bps = (uint32_t)(hdr[0x11C] | (hdr[0x11D] << 8));
    } else if (ext && (strcasecmp(ext, ".hdi") == 0) && file_len >= 4096) {
        data_off = read_le32(hdr + 0x08);
        bps = read_le32(hdr + 0x10);
        spt = read_le32(hdr + 0x14);
        heads = read_le32(hdr + 0x18);
        cyls = read_le32(hdr + 0x1C);
    } else {
        data_off = 0;
        bps = 512;
        spt = 17;
        heads = 8;
        cyls = (uint32_t)((uint64_t)file_len / (bps * spt * heads));
    }
    if (bps != 512 || (long)data_off >= file_len) {
        fclose(fp);
        return -1;
    }
    total = (uint32_t)(((uint64_t)file_len - data_off) / 512u);
    if (cyls == 0 && spt && heads)
        cyls = total / (spt * heads);
    {
        char *copy = malloc(strlen(path) + 1);
        if (!copy) { fclose(fp); return -1; }
        strcpy(copy, path);
        ide_drive_init(d, 1);
        d->img_path = copy;
    }
    d->img_fp = fp;
    d->img_data_off = data_off;
    d->img_total_lbas = total;
    if (total > 0 && (uint64_t)total * 512u <= 128u * 1024u * 1024u) {
        size_t bytes = (size_t)total * 512u;
        uint8_t *cache = malloc(bytes);
        if (cache) {
            if (fseek(fp, (long)data_off, SEEK_SET) == 0 &&
                fread(cache, 1, bytes, fp) == bytes) {
                d->img_cache = cache;
            } else {
                free(cache);
            }
        }
    }
    d->words[1] = (uint16_t)(cyls > 16383u ? 16383u : cyls);
    d->words[3] = (uint16_t)(heads ? heads : 8u);
    d->words[6] = (uint16_t)(spt ? spt : 17u);
    d->words[54] = d->words[1];
    d->words[55] = d->words[3];
    d->words[56] = d->words[6];
    d->words[57] = (uint16_t)(total & 0xFFFFu);
    d->words[58] = (uint16_t)(total >> 16);
    d->words[60] = (uint16_t)(total & 0xFFFFu);
    d->words[61] = (uint16_t)(total >> 16);
    return 0;
}

int pc98_ide_load_file(pc98_machine_t *m, const char *path)
{
    return ide_load_file_slot(m, 0, path);
}

void pc98_inject_key(pc98_machine_t *m, uint8_t scancode, int is_break)
{
    uint8_t code = is_break ? (uint8_t)(scancode | 0x80u) : (uint8_t)(scancode & 0x7Fu);
    if (!m)
        return;
    pc98_kbd_push(m, &code, 1);
    m->counters.kbd++;
}
