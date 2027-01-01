/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * pc98_gfx.c: Shared PC-98 graphics device model (GRCG, EGC, graphic
 * GDC at A0h/A2h, A4h/A6h bank selectors, 68h/6Ah mode registers, and
 * A8h..AEh digital palette).
 */
#include "pc98_gfx.h"

#include <stdlib.h>
#include <string.h>
#if defined(_WIN32)
#include <malloc.h>
#endif

#include <unicorn/unicorn.h>
#include <unicorn/x86.h>

#define PLANE_SIZE 0x8000u
#define N_PLANES 4
#define PEGC_VRAM_SIZE (512u * 1024u)

typedef struct {
    uint16_t planes, select, mode, foreground, mask, background, shift, length;
    uint8_t pattern[N_PLANES][2];
    uint32_t source[N_PLANES];
    unsigned remaining, queued, source_skip, dest_skip;
} egc_dev;

typedef struct {
    uc_engine *uc;
    egc_dev egc;
    uint8_t gvram[2][N_PLANES][PLANE_SIZE];
    uint8_t vram_dirty[N_PLANES];
    uint8_t disp_bank;
    uint8_t draw_bank;
    uint8_t grcg_mode;
    uint8_t grcg_tile[N_PLANES];
    uint8_t grcg_tile_idx;
    uint8_t mode_68;
    uint8_t mode_6a;
    uint8_t palette[4];
    uint8_t analog_idx;
    uint8_t analog_pal[16][3];
    uint8_t *pegc_vram;
    uint8_t pegc_256;
    uint8_t pegc_lfb;
    uint8_t pegc_lfb_mapped;
    uint8_t reg_9a0;
    uint8_t reg_9a8;
    uint16_t pegc_bank[2];
    uint8_t pegc_regs[0x200];
    uint8_t pegc_pal[256][3];
    uint8_t text_gdc_cmd;
    uint8_t text_gdc_param_cnt;
    uint8_t text_gdc_pram[16];
    uint8_t text_gdc_pram_set;
    uint8_t text_gdc_csrform_set;
    uint8_t text_gdc_cur_on;
    uint8_t text_gdc_display_on;
    uint8_t text_gdc_csrw_set;
    uint8_t text_gdc_csrform_lines_set;
    uint8_t text_gdc_cur_sc;
    uint8_t text_gdc_cur_ec;
    uint32_t text_gdc_cur_addr;
    uint8_t text_gdc_sync[8];
    uint8_t text_gdc_pitch;
    uint8_t text_20rows;
    const uint8_t *gaiji;
    uint32_t gaiji_len;
    uint8_t gdc_cmd;
    uint8_t gdc_params[16];
    uint8_t gdc_param_cnt;
    uint16_t gdc_ead;
    uint8_t gdc_dad;
    uint8_t gdc_mod;
    uint16_t gdc_mask;
    uint8_t gdc_pitch;
    uint8_t gdc_clock;
    int gdc_clock_override; /* -1: follow guest 6Ah writes; 0..3: forced */
    int machine_model;      /* 0=PC-9801 8-color, 1=16-color, 2=256-color PEGC */
    uint8_t gdc_display_on;
    uint8_t gdc_display_zoom;
    uint8_t gdc_lr;
    uint8_t gdc_pram[16];
    uint8_t gdc_write_zoom;
    uint8_t gdc_sync[8];
    uint8_t gdc_csrform[3];
    uint8_t gdc_rdat[32];
    uint8_t gdc_rdat_len;
    uint8_t gdc_rdat_pos;
    int io_armed;
    int n_mem_hooks;
    uc_hook io_hooks[2];
    uc_hook mem_hooks[4];
} gfx_dev;

static const uint32_t k_plane_base[N_PLANES] = {
    0xA8000u, 0xB0000u, 0xB8000u, 0xE0000u
};

static int vram_addr_to_plane(uint32_t addr, int *plane, uint32_t *off)
{
    if (addr >= 0xA8000u && addr < 0xB0000u) {
        *plane = 0; *off = addr - 0xA8000u; return 1;
    }
    if (addr >= 0xB0000u && addr < 0xB8000u) {
        *plane = 1; *off = addr - 0xB0000u; return 1;
    }
    if (addr >= 0xB8000u && addr < 0xC0000u) {
        *plane = 2; *off = addr - 0xB8000u; return 1;
    }
    if (addr >= 0xE0000u && addr < 0xE8000u) {
        *plane = 3; *off = addr - 0xE0000u; return 1;
    }
    return 0;
}

static void sync_all_planes(gfx_dev *g)
{
    int p;
    if (!g->uc)
        return;
    for (p = 0; p < N_PLANES; p++) {
        uc_mem_write(g->uc, k_plane_base[p], g->gvram[g->draw_bank & 1][p],
                     PLANE_SIZE);
        g->vram_dirty[p] = 0;
    }
}

static uint8_t grcg_read_byte(gfx_dev *g, uint32_t off)
{
    uint8_t bank = g->draw_bank & 1u;
    uint8_t match = 0xFFu;
    int p;
    if (off >= PLANE_SIZE)
        return 0xFFu;
    for (p = 0; p < N_PLANES; p++) {
        if (g->grcg_mode & (1u << p))
            continue;
        match &= (uint8_t)~(g->gvram[bank][p][off] ^ g->grcg_tile[p]);
    }
    return match;
}

static void grcg_write_byte(gfx_dev *g, uint32_t off, uint8_t cpu_val)
{
    int is_rmw = (g->grcg_mode & 0x40) != 0;
    uint8_t bank = g->draw_bank & 1u;
    int p;
    if (off >= PLANE_SIZE)
        return;
    for (p = 0; p < N_PLANES; p++) {
        uint8_t nv;
        if (g->grcg_mode & (1u << p))
            continue;
        if (is_rmw) {
            uint8_t ov = g->gvram[bank][p][off];
            nv = (uint8_t)((ov & (uint8_t)~cpu_val) |
                           (g->grcg_tile[p] & cpu_val));
        } else {
            nv = g->grcg_tile[p];
        }
        g->gvram[bank][p][off] = nv;
        if (g->uc)
            uc_mem_write(g->uc, k_plane_base[p] + off, &nv, 1);
        g->vram_dirty[p] = 1;
    }
}

static int egc_active(const gfx_dev *g)
{
    return (g->grcg_mode & 0x80u) && (g->mode_6a & 0x04u);
}

static void egc_begin(egc_dev *e)
{
    e->remaining = (e->length & 0x0FFFu) + 1u;
    e->source_skip = e->shift & 15u;
    e->dest_skip = (e->shift >> 4) & 15u;
    e->queued = 0;
    memset(e->source, 0, sizeof(e->source));
}

static uint16_t egc_load(const uint8_t *plane, unsigned off, unsigned bytes)
{
    uint16_t value = plane[off];
    if (bytes == 2u)
        value |= (uint16_t)plane[off + 1u] << 8;
    return value;
}

static void egc_store(uint8_t *data, unsigned bytes, uint16_t value)
{
    data[0] = (uint8_t)value;
    if (bytes == 2u)
        data[1] = (uint8_t)(value >> 8);
}

/* Convert a bus value to an LSB-first stream in the programmed dot order.
 * The conversion is its own inverse. */
static uint16_t egc_dot_order(const egc_dev *e, uint16_t value, unsigned bytes)
{
    if (e->shift & 0x1000u)
        return bytes == 2u ? (uint16_t)((value << 8) | (value >> 8)) : value;
    value = (uint16_t)(((value & 0x5555u) << 1) | ((value >> 1) & 0x5555u));
    value = (uint16_t)(((value & 0x3333u) << 2) | ((value >> 2) & 0x3333u));
    return (uint16_t)(((value & 0x0F0Fu) << 4) | ((value >> 4) & 0x0F0Fu));
}

static unsigned egc_min(unsigned a, unsigned b)
{
    return a < b ? a : b;
}

static unsigned egc_low_bits(unsigned count)
{
    return (1u << count) - 1u;
}

static void egc_queue(egc_dev *e, const uint16_t data[N_PLANES], unsigned bytes)
{
    unsigned width = bytes * 8u;
    unsigned skip = egc_min(e->source_skip, width);
    unsigned count = width - skip;
    e->source_skip -= skip;
    /* Keep enough of the most recent reads for a word and the shift carry. */
    if (e->queued + count > 32u) {
        unsigned discard = e->queued + count - 32u;
        for (unsigned p = 0; p < N_PLANES; p++)
            e->source[p] >>= discard;
        e->queued -= discard;
    }
    if (count) {
        for (unsigned p = 0; p < N_PLANES; p++) {
            uint32_t dots = egc_dot_order(e, data[p], bytes) >> skip;
            e->source[p] |= dots << e->queued;
        }
        e->queued += count;
    }
}

static uint16_t egc_pattern(const egc_dev *e, unsigned plane, unsigned off,
                            unsigned bytes)
{
    switch ((e->select >> 13) & 3u) {
    case 1: return (e->background & (1u << plane)) ? 0xFFFFu : 0u;
    case 2: return (e->foreground & (1u << plane)) ? 0xFFFFu : 0u;
    default: return egc_load(e->pattern[plane], off & 1u, bytes);
    }
}

static uint16_t egc_rop(unsigned table, uint16_t src, uint16_t pat, uint16_t dst)
{
    uint16_t result = 0;
    for (unsigned term = 0; term < 8; term++) {
        if (table & (1u << term))
            result |= (term & 4u ? src : ~src) &
                      (term & 2u ? dst : ~dst) &
                      (term & 1u ? pat : ~pat);
    }
    return result;
}

static uint16_t egc_read(gfx_dev *g, unsigned off, unsigned bytes)
{
    egc_dev *e = &g->egc;
    uint16_t data[N_PLANES];
    uint16_t match = 0xFFFFu;
    for (unsigned p = 0; p < N_PLANES; p++) {
        data[p] = egc_load(g->gvram[g->draw_bank][p], off, bytes);
        if ((e->mode & 0x0300u) == 0x0100u)
            egc_store(e->pattern[p] + (off & 1u), bytes, data[p]);
        match &= (uint16_t)~(data[p] ^ egc_pattern(e, p, off, bytes));
    }
    if (!(e->mode & 0x0400u))
        egc_queue(e, data, bytes);
    if (e->mode & 0x2000u)
        return match;
    unsigned plane = (e->select >> 8) & 3u;
    if (e->mode & 0x0400u)
        return data[plane];
    unsigned count = egc_min(e->queued, bytes * 8u);
    uint32_t dots = (e->source[plane] & egc_low_bits(count)) << e->dest_skip;
    return egc_dot_order(e, (uint16_t)dots, bytes);
}

static void egc_write(gfx_dev *g, unsigned off, unsigned bytes, uint16_t cpu)
{
    egc_dev *e = &g->egc;
    unsigned operation = (e->mode >> 11) & 3u;
    unsigned width = bytes * 8u;
    unsigned skip = egc_min(e->dest_skip, width);
    unsigned count = egc_min(e->remaining, width - skip);
    unsigned table = e->mode & 0xFFu;
    int uses_source = operation == 1u && ((table ^ (table >> 4)) & 0x0Fu);
    if (uses_source && (e->mode & 0x0400u)) {
        const uint16_t data[N_PLANES] = {cpu, cpu, cpu, cpu};
        egc_queue(e, data, bytes);
    }
    if (uses_source && e->queued < count)
        return;

    uint16_t mask = egc_dot_order(e, (uint16_t)(egc_low_bits(count) << skip), bytes);
    mask &= (uint16_t)(e->mask >> ((off & 1u) * 8u));
    for (unsigned p = 0; p < N_PLANES; p++) {
        uint8_t *plane = g->gvram[g->draw_bank][p];
        uint16_t old = egc_load(plane, off, bytes);
        uint16_t result = cpu;
        if ((e->mode & 0x0300u) == 0x0200u)
            egc_store(e->pattern[p] + (off & 1u), bytes, old);
        if ((e->planes & (1u << p)) || operation == 3u)
            continue;
        if (operation == 1u) {
            uint16_t shifted = egc_dot_order(
                e, (uint16_t)((e->source[p] & egc_low_bits(count)) << skip), bytes);
            result = egc_rop(table, shifted, egc_pattern(e, p, off, bytes), old);
        } else if (operation == 2u) {
            result = egc_pattern(e, p, off, bytes);
        }
        egc_store(plane + off, bytes, (uint16_t)((old & ~mask) | (result & mask)));
        uc_mem_write(g->uc, k_plane_base[p] + off, plane + off, bytes);
    }
    e->dest_skip -= skip;
    e->remaining -= count;
    if (uses_source) {
        for (unsigned p = 0; p < N_PLANES; p++)
            e->source[p] >>= count;
        e->queued -= count;
    }
    if (!e->remaining)
        egc_begin(e);
}

/* The EGC bus uses byte lanes or aligned words. Split wider and unaligned
 * Unicorn accesses so each lane participates in the same transfer. */
static unsigned egc_access_size(unsigned off, unsigned remaining)
{
    return !(off & 1u) && remaining >= 2u ? 2u : 1u;
}

static void egc_register_write(egc_dev *e, unsigned port, uint16_t value)
{
    switch (port) {
    case 0x4A0: e->planes = value; break;
    case 0x4A2: e->select = value; break;
    case 0x4A4: e->mode = value; egc_begin(e); break;
    case 0x4A6: e->foreground = value; break;
    case 0x4A8: e->mask = value; break;
    case 0x4AA: e->background = value; break;
    case 0x4AC: e->shift = value; egc_begin(e); break;
    case 0x4AE: e->length = value; egc_begin(e); break;
    }
}

static void cb_vram_write(uc_engine *uc, uc_mem_type type, uint64_t address,
                          int size, int64_t value, void *user_data)
{
    gfx_dev *g = user_data;
    int plane;
    uint32_t off;
    int i;
    (void)uc;
    (void)type;
    if (g->pegc_256 && g->pegc_vram) {
        uint32_t a = (uint32_t)address;
        if (a >= 0xA8000u && a < 0xB8000u) {
            uint16_t bk = (a >= 0xB0000u) ? (g->pegc_bank[1] & 0x0Fu)
                                         : (g->pegc_bank[0] & 0x0Fu);
            uint32_t boff = (a >= 0xB0000u) ? (a - 0xB0000u) : (a - 0xA8000u);
            uint32_t voff = (uint32_t)bk * 0x8000u + boff;
            for (i = 0; i < size; i++) {
                if (voff + (uint32_t)i < PEGC_VRAM_SIZE)
                    g->pegc_vram[voff + (uint32_t)i] =
                        (uint8_t)((uint64_t)value >> (i * 8));
            }
            return;
        }
        if (a >= 0xE0000u && a < 0xE0200u) {
            uint32_t roff = a - 0xE0000u;
            for (i = 0; i < size; i++) {
                if (roff + (uint32_t)i < sizeof(g->pegc_regs))
                    g->pegc_regs[roff + (uint32_t)i] =
                        (uint8_t)((uint64_t)value >> (i * 8));
            }
            g->pegc_bank[0] = (uint16_t)(g->pegc_regs[4] | (g->pegc_regs[5] << 8));
            g->pegc_bank[1] = (uint16_t)(g->pegc_regs[6] | (g->pegc_regs[7] << 8));
            return;
        }
        return;
    }
    if (!vram_addr_to_plane((uint32_t)address, &plane, &off))
        return;
    if (egc_active(g)) {
        unsigned total = egc_min((unsigned)size, PLANE_SIZE - off);
        for (unsigned i = 0; i < total;) {
            unsigned bytes = egc_access_size(off + i, total - i);
            uint16_t cpu = i < sizeof(value) ? (uint16_t)((uint64_t)value >> (i * 8u)) : 0;
            egc_write(g, off + i, bytes, cpu);
            i += bytes;
        }
        /* Unicorn performs the CPU store after this hook. */
        g->vram_dirty[plane] = 1;
        return;
    }
    for (i = 0; i < size; i++) {
        uint8_t b = (unsigned)i < sizeof(value) ? (uint8_t)((uint64_t)value >> (i * 8)) : 0;
        if (off + (uint32_t)i >= PLANE_SIZE)
            break;
        if (g->grcg_mode & 0x80) {
            grcg_write_byte(g, off + (uint32_t)i, b);
        } else {
            g->gvram[g->draw_bank & 1u][plane][off + (uint32_t)i] = b;
            g->vram_dirty[plane] = 0;
        }
    }
}

static void cb_vram_read(uc_engine *uc, uc_mem_type type, uint64_t address,
                         int size, int64_t value, void *user_data)
{
    gfx_dev *g = user_data;
    int plane;
    uint32_t off;
    uint32_t end;
    uint8_t bank;
    (void)uc;
    (void)type;
    (void)value;
    if (g->pegc_256 && g->pegc_vram && g->uc) {
        uint32_t a = (uint32_t)address;
        if (a >= 0xA8000u && a < 0xB8000u) {
            uint16_t bk = (a >= 0xB0000u) ? (g->pegc_bank[1] & 0x0Fu)
                                         : (g->pegc_bank[0] & 0x0Fu);
            uint32_t boff = (a >= 0xB0000u) ? (a - 0xB0000u) : (a - 0xA8000u);
            uint32_t voff = (uint32_t)bk * 0x8000u + boff;
            if (voff + (uint32_t)size <= PEGC_VRAM_SIZE)
                uc_mem_write(g->uc, address, &g->pegc_vram[voff], (size_t)size);
            return;
        }
        if (a >= 0xE0000u && a < 0xE0200u) {
            uint32_t roff = a - 0xE0000u;
            if (roff + (uint32_t)size <= sizeof(g->pegc_regs))
                uc_mem_write(g->uc, address, &g->pegc_regs[roff], (size_t)size);
            return;
        }
        return;
    }
    if (!vram_addr_to_plane((uint32_t)address, &plane, &off))
        return;
    if (egc_active(g)) {
        unsigned total = egc_min((unsigned)size, PLANE_SIZE - off);
        for (unsigned i = 0; i < total;) {
            unsigned bytes = egc_access_size(off + i, total - i);
            uint8_t data[2];
            egc_store(data, bytes, egc_read(g, off + i, bytes));
            uc_mem_write(g->uc, address + i, data, bytes);
            i += bytes;
        }
        g->vram_dirty[plane] = 1;
        return;
    }
    if ((g->grcg_mode & 0xC0u) == 0x80u && g->uc) {
        int i;
        for (i = 0; i < size && off + (uint32_t)i < PLANE_SIZE; i++) {
            uint8_t b = grcg_read_byte(g, off + (uint32_t)i);
            uc_mem_write(g->uc, address + (uint64_t)i, &b, 1);
        }
        g->vram_dirty[plane] = 1;
        return;
    }
    if (!g->vram_dirty[plane] || !g->uc)
        return;
    bank = g->draw_bank & 1u;
    end = off + (uint32_t)size;
    if (end > PLANE_SIZE)
        end = PLANE_SIZE;
    if (end > off)
        uc_mem_write(g->uc, k_plane_base[plane] + off,
                     &g->gvram[bank][plane][off], end - off);
}

static void arm_vram_hooks(gfx_dev *g, int enable)
{
    int p;
    if (!g->uc)
        return;
    if (enable && g->n_mem_hooks == 0) {
        uint8_t bank = g->draw_bank & 1u;
        for (p = 0; p < N_PLANES; p++) {
            uc_mem_read(g->uc, k_plane_base[p], g->gvram[bank][p],
                        PLANE_SIZE);
            g->vram_dirty[p] = 0;
        }
        uc_hook_add(g->uc, &g->mem_hooks[0], UC_HOOK_MEM_WRITE,
                    (void *)cb_vram_write, g, 0xA8000u, 0xBFFFFu);
        uc_hook_add(g->uc, &g->mem_hooks[1], UC_HOOK_MEM_WRITE,
                    (void *)cb_vram_write, g, 0xE0000u, 0xE7FFFu);
        uc_hook_add(g->uc, &g->mem_hooks[2], UC_HOOK_MEM_READ,
                    (void *)cb_vram_read, g, 0xA8000u, 0xBFFFFu);
        uc_hook_add(g->uc, &g->mem_hooks[3], UC_HOOK_MEM_READ,
                    (void *)cb_vram_read, g, 0xE0000u, 0xE7FFFu);
        g->n_mem_hooks = 4;
    } else if (!enable && g->n_mem_hooks) {
        sync_all_planes(g);
        for (p = 0; p < g->n_mem_hooks; p++)
            uc_hook_del(g->uc, g->mem_hooks[p]);
        g->n_mem_hooks = 0;
    }
}

static int16_t se14(uint16_t v)
{
    v &= 0x3FFFu;
    return (v & 0x2000u) ? (int16_t)(v | 0xC000u) : (int16_t)v;
}

static unsigned gdc_clock_eff(const gfx_dev *g)
{
    return g->gdc_clock_override >= 0 ? (unsigned)g->gdc_clock_override
                                      : g->gdc_clock;
}

static unsigned gdc_row_stride(const gfx_dev *g)
{
    unsigned pitch = g->gdc_pitch;
    return gdc_clock_eff(g) == 3u ? pitch & ~1u : pitch * 2u;
}

static void gdc_plot_xy(gfx_dev *g, int x, int y, int pat_bit)
{
    uint32_t off;
    uint8_t mask;
    uint8_t bank;
    if (!pat_bit || x < 0 || x >= 640 || y < 0 || y >= 400)
        return;
    off = ((uint32_t)y * gdc_row_stride(g) + (uint32_t)(x >> 3)) & 0x7FFFu;
    mask = (uint8_t)(0x80u >> (x & 7));
    if (g->grcg_mode & 0x80) {
        grcg_write_byte(g, off, mask);
        return;
    }
    /* uPD7220 mask register (Dec85 manual, section 3 RMW
     * truth tables): a word bit whose mask bit is 0 is not
     * modified.  The gate is keyed to the dot position inside
     * its 16-dot word.  This model's CURS does not perform
     * the manual's one-hot mask load (a side effect PC-98
     * software does not depend on, since the mask is only
     * consulted here, in GDC figure drawing), so the gate is
     * inert at the FFFFh default and takes effect only after
     * an explicit MASK command.  The GRCG path above is the
     * PC-98 accelerator and is not gated by the GDC mask. */
    if (!((g->gdc_mask >> (15 - (x & 15))) & 1u))
        return;
    bank = g->draw_bank & 1u;
    {
        /* PC-98 graphics GDC EAD bits 15:14 select the target plane:
         * 0x4000 -> B (0), 0x8000 -> R (1), 0xC000 -> G (2), 0x0000 -> I (3). */
        int plane = (int)(((g->gdc_ead >> 14) - 1u) & 3u);
        uint8_t ov = g->gvram[bank][plane][off];
        uint8_t nv;
        switch (g->gdc_mod & 3) {
        case 0: case 3: nv = (uint8_t)(ov | mask); break;
        case 1: nv = (uint8_t)(ov ^ mask); break;
        default: nv = (uint8_t)(ov & (uint8_t)~mask); break;
        }
        g->gvram[bank][plane][off] = nv;
        if (g->uc)
            uc_mem_write(g->uc, k_plane_base[plane] + off, &nv, 1);
    }
}

static void gdc_exec_figd(gfx_dev *g)
{
    static const int8_t dir_mx[8] = {  0,  1,  1,  0,  0, -1, -1,  0 };
    static const int8_t dir_my[8] = {  1,  0,  0, -1, -1,  0,  0,  1 };
    static const int8_t dir_dx[8] = {  1,  1,  1,  1, -1, -1, -1, -1 };
    static const int8_t dir_dy[8] = {  1,  1, -1, -1, -1, -1,  1,  1 };
    uint8_t fig = g->gdc_params[0] & 0xF8u;
    uint8_t dir = g->gdc_params[0] & 0x07u;
    uint32_t dc = (uint32_t)(g->gdc_params[1] | (g->gdc_params[2] << 8)) & 0x3FFFu;
    int16_t d  = se14((uint16_t)(g->gdc_params[3] | (g->gdc_params[4] << 8)));
    int16_t d2 = se14((uint16_t)(g->gdc_params[5] | (g->gdc_params[6] << 8)));
    int16_t d1 = se14((uint16_t)(g->gdc_params[7] | (g->gdc_params[8] << 8)));
    uint32_t dm = (uint32_t)(g->gdc_params[9] | (g->gdc_params[10] << 8)) & 0x3FFFu;
    uint16_t pat = (uint16_t)(g->gdc_pram[8] | (g->gdc_pram[9] << 8));
    uint32_t word_off = g->gdc_ead & 0x3FFFu;
    int pitch = (int)(gdc_row_stride(g) / 2u);
    if (pitch == 0)
        return;
    int x = (int)((word_off % (uint32_t)pitch) * 16u +
                  (uint32_t)(g->gdc_dad & 0x0Fu));
    int y = (int)(word_off / (uint32_t)pitch);
    uint32_t i;

    if ((fig & 0x38u) == 0x08u) {
        for (i = 0; i <= dc; i++) {
            gdc_plot_xy(g, x, y, (pat >> (i & 15)) & 1);
            if (d < 0) {
                x += dir_mx[dir];
                y += dir_my[dir];
                d = (int16_t)(d + d1);
            } else {
                x += dir_dx[dir];
                y += dir_dy[dir];
                d = (int16_t)(d + d2);
            }
        }
    } else if ((fig & 0x38u) == 0x20u) {
        for (i = 0; i <= dc; i++) {
            if (i >= dm)
                gdc_plot_xy(g, x, y, (pat >> (i & 15)) & 1);
            d = (int16_t)(d + d1);
            d1 = (int16_t)(d1 - 2);
            if (d < 0) {
                x += dir_dx[dir];
                y += dir_dy[dir];
                d = (int16_t)(d + d2);
                d2 = (int16_t)(d2 - 2);
            } else {
                x += dir_mx[dir];
                y += dir_my[dir];
            }
        }
    } else if (fig == 0x00u) {
        gdc_plot_xy(g, x, y, pat & 1);
    } else if (fig & 0x40u) {
        /* Rectangle (uPD7220 manual, "Rectangle Drawing"):
         * four line segments from the cursor, turning 90
         * degrees counterclockwise (DIR + 2) at each corner.
         * FIGS roles: D = dots on the first side - 1,
         * D2 = dots on the second side - 1, DM mirrors D.
         * A side runs along the octant's pure step (main
         * step for even DIR, diagonal step for odd DIR, the
         * 45-degree-rotated form).  Corner dots are drawn
         * once, as one continuous path, so the pattern phase
         * advances exactly like the DDA's. */
        int vx = (dir & 1u) ? dir_dx[dir] : dir_mx[dir];
        int vy = (dir & 1u) ? dir_dy[dir] : dir_my[dir];
        int side_dots[4];
        uint32_t pi = 0;
        int s;
        side_dots[0] = side_dots[2] = (d > 0 ? (int)d : 0) + 1;
        side_dots[1] = side_dots[3] = (d2 > 0 ? (int)d2 : 0) + 1;
        for (s = 0; s < 4; s++) {
            int k;
            for (k = (s == 0) ? 0 : 1; k < side_dots[s]; k++) {
                gdc_plot_xy(g, x + vx * k, y + vy * k,
                            (pat >> (pi & 15)) & 1);
                pi++;
            }
            x += vx * (side_dots[s] - 1);
            y += vy * (side_dots[s] - 1);
            {
                int nvx = vy, nvy = -vx;
                vx = nvx; vy = nvy;
            }
        }
    }

    if (x >= 0 && x < 640 && y >= 0 && y < 400) {
        g->gdc_ead = (uint16_t)((g->gdc_ead & 0xC000u) +
                                (uint32_t)y * (uint32_t)pitch +
                                (uint32_t)(x >> 4));
        g->gdc_dad = (uint8_t)(x & 0x0Fu);
    }
}

/* Area fill / graphics character start (GCHRD, 5Ch;
 * uPD7220 manual, "Patterns and Characters").  PRAM bytes
 * 8..15 hold an 8x8 pattern, scanned from the LSB of byte
 * 15 upward: the byte for pattern row p is PRAM[15 - p] and
 * the bit for pattern column a is bit a of that byte (LSB
 * first).  FIGS roles for the fill: D = dots along the
 * initial direction, DC = dots along the perpendicular
 * direction - 1.  The pattern repeats every 8 dots in both
 * axes and each pattern bit is replicated over a
 * (writing-zoom + 1) square of dots.  The perpendicular
 * step is the counterclockwise rotation of the direction
 * step, the same convention the manual's DIR = 6 example
 * shows (byte 15 at the top, bits running from the
 * top-right corner, rows stacking downward).  The slanted
 * form (SL + GC) is drawn unslanted. */
static void gdc_exec_gchrd(gfx_dev *g)
{
    static const int8_t dir_mx[8] = {  0,  1,  1,  0,  0, -1, -1,  0 };
    static const int8_t dir_my[8] = {  1,  0,  0, -1, -1,  0,  0,  1 };
    static const int8_t dir_dx[8] = {  1,  1,  1,  1, -1, -1, -1, -1 };
    static const int8_t dir_dy[8] = {  1,  1, -1, -1, -1, -1,  1,  1 };
    uint8_t dir = g->gdc_params[0] & 0x07u;
    uint32_t dc = (uint32_t)(g->gdc_params[1] | (g->gdc_params[2] << 8)) & 0x3FFFu;
    int along = se14((uint16_t)(g->gdc_params[3] | (g->gdc_params[4] << 8)));
    uint32_t word_off = g->gdc_ead & 0x3FFFu;
    int pitch = (int)(gdc_row_stride(g) / 2u);
    int vx, vy, px, py, wz, a, p;
    int x, y;
    if (pitch == 0 || along <= 0)
        return;
    x = (int)((word_off % (uint32_t)pitch) * 16u +
              (uint32_t)(g->gdc_dad & 0x0Fu));
    y = (int)(word_off / (uint32_t)pitch);
    vx = (dir & 1u) ? dir_dx[dir] : dir_mx[dir];
    vy = (dir & 1u) ? dir_dy[dir] : dir_my[dir];
    px = vy; py = -vx;
    wz = (int)g->gdc_write_zoom + 1;
    for (p = 0; p <= (int)dc; p++) {
        uint8_t rowpat = g->gdc_pram[15 - ((p / wz) & 7)];
        for (a = 0; a < along; a++) {
            int bit = (rowpat >> ((a / wz) & 7)) & 1;
            gdc_plot_xy(g, x + vx * a + px * p,
                        y + vy * a + py * p, bit);
        }
    }
    x += vx * (along - 1) + px * (int)dc;
    y += vy * (along - 1) + py * (int)dc;
    if (x >= 0 && x < 640 && y >= 0 && y < 400) {
        g->gdc_ead = (uint16_t)((g->gdc_ead & 0xC000u) +
                                (uint32_t)y * (uint32_t)pitch +
                                (uint32_t)(x >> 4));
        g->gdc_dad = (uint8_t)(x & 0x0Fu);
    }
}

/* GDC status register (PC-9800 Technical Data Book, BIOS
 * volume, ch. 4; uPD7220 manual): D7 light-pen detect,
 * D6 horizontal blank, D5 vertical sync, D4 DMA execute,
 * D3 drawing, D2 FIFO empty, D1 FIFO full, D0 data ready.
 * This model executes every drawing command synchronously
 * inside the command write, so at any instant the CPU can
 * observe, the FIFO is empty, nothing is drawing and no
 * DMA is active.  Data ready reports the RDAT queue; the
 * RDAT producer itself is not implemented (the transfer
 * command bytes' fixed-bit pattern could not be recovered
 * from the manual's text -- see the final report), so the
 * queue is always empty today.  VSYNC belongs to the
 * core's timer/IRQ model and is not exposed to this
 * device, so D5 reads 0. */
static uint8_t gdc_status(const gfx_dev *g)
{
    uint8_t s = 0x04u;                      /* FIFO empty */
    if (g->gdc_rdat_pos < g->gdc_rdat_len)
        s |= 0x01u;                         /* data ready */
    return s;
}

static void gdc_write_cmd(gfx_dev *g, uint8_t cmd)
{
    g->gdc_cmd = cmd;
    g->gdc_param_cnt = 0;
    /* Any command byte turns the FIFO around (uPD7220
     * manual): pending RDAT read data is discarded.  For
     * RESET (00h/01h) this is the manual's FIFO-emptying
     * reset behaviour; RESET deliberately does NOT clear
     * pitch / zoom / PRAM / mask here -- the documented
     * init sequence re-issues those as separate commands
     * after RESET, and gfx_reset() owns the device-wide
     * power-on defaults. */
    g->gdc_rdat_len = 0;
    g->gdc_rdat_pos = 0;
    if (cmd <= 1u || cmd == 0x0Cu || cmd == 0x0Eu)
        g->gdc_display_on = 0;
    else if (cmd == 0x0Du || cmd == 0x6Bu || cmd == 0x0Fu)
        g->gdc_display_on = 1;
    if ((cmd & 0xFCu) == 0x20u) {
        g->gdc_mod = cmd & 3u;
    } else if (cmd == 0x6Cu) {
        gdc_exec_figd(g);
    } else if (cmd == 0x5Cu) {
        gdc_exec_gchrd(g);
    }
}

static void gdc_write_param(gfx_dev *g, uint8_t val)
{
    uint8_t idx = g->gdc_param_cnt;
    if (idx < sizeof(g->gdc_params))
        g->gdc_params[idx] = val;
    g->gdc_param_cnt++;
    if (g->gdc_cmd == 0x46u && idx == 0) {
        /* ZOOM: upper nibble = display zoom, lower nibble =
         * writing zoom; both store factor - 1 (manual). */
        g->gdc_display_zoom = (uint8_t)(val >> 4);
        g->gdc_write_zoom = (uint8_t)(val & 0x0Fu);
    } else if (g->gdc_cmd == 0x47u && idx == 0) {
        g->gdc_pitch = val;
    } else if (g->gdc_cmd == 0x49u) {
        if (idx == 0)
            g->gdc_ead = (uint16_t)((g->gdc_ead & 0xFF00u) | val);
        else if (idx == 1)
            g->gdc_ead = (uint16_t)((g->gdc_ead & 0x00FFu) |
                                    ((uint16_t)val << 8));
        else if (idx == 2)
            g->gdc_dad = (uint8_t)((val >> 4) & 0x0Fu);
    } else if (g->gdc_cmd == 0x4Au) {
        if (idx == 0)
            g->gdc_mask = (uint16_t)((g->gdc_mask & 0xFF00u) | val);
        else if (idx == 1)
            g->gdc_mask = (uint16_t)((g->gdc_mask & 0x00FFu) |
                                     ((uint16_t)val << 8));
    } else if (g->gdc_cmd == 0x4Bu) {
        /* CSRFORM / CCHAR: byte 0 carries DC (bit 7) and LR
         * (bits 4..0); bytes 1..2 carry the blink rate,
         * steady-cursor bit and cursor top/bottom lines.
         * All three are retained.  The graphics GDC cursor
         * is the RMW address pointer, not a displayed
         * character cursor (cursor display is a character-
         * mode feature), so nothing is drawn from them. */
        if (idx < 3u)
            g->gdc_csrform[idx] = val;
        if (idx == 0)
            g->gdc_lr = val & 0x1Fu;
    } else if ((g->gdc_cmd & 0xF0u) == 0x70u) {
        g->gdc_pram[((g->gdc_cmd & 0x0Fu) + idx) & 0x0Fu] = val;
    }
    /* Retain the SYNC parameter block: the parameters that
     * follow a SYNC command (0Eh/0Fh) or a RESET (00h/01h,
     * whose parameter block has the SYNC format) are the
     * video-timing definition.  The renderer derives its
     * geometry from the mode flip-flops and PRAM areas, so
     * the block is retained for observability (see
     * gfx_gdc_sync_params) and does not drive geometry. */
    if ((g->gdc_cmd == 0x0Eu || g->gdc_cmd == 0x0Fu ||
         g->gdc_cmd <= 1u) && idx < 8u)
        g->gdc_sync[idx] = val;
}

static uint64_t cb_in(uc_engine *uc, uint32_t port, int size, void *user_data)
{
    uint32_t value = 0xFFu;
    (void)uc;
    (void)user_data;
    if (port == 0xA0) {
        const gfx_dev *g = user_data;
        value = g ? gdc_status(g) : 0x04u;
    } else if (port == 0x60) {
        value = 0x04;               /* text GDC: FIFO empty */
    } else if (port == 0x62 || port == 0xA2) {
        value = 0x00;
    }
    return value & (size == 1 ? 0xFFu : 0xFFFFu);
}

static void cb_out(uc_engine *uc, uint32_t port, int size, uint32_t value,
                   void *user_data)
{
    gfx_dev *g = user_data;
    uint32_t masked = value & (size == 1 ? 0xFFu : 0xFFFFu);
    (void)uc;
    gfx_port_out_sized(g, port, masked, size);
}

void *gfx_create(void)
{
    gfx_dev *g = calloc(1, sizeof(*g));
    if (g) {
        g->gdc_clock_override = -1;
        g->machine_model = 2;
    }
    if (!g)
        return NULL;
    g->gdc_ead = 0x4000;
    g->gdc_mask = 0xFFFFu;
    g->gdc_pitch = 40;
    g->gdc_display_on = 1;
    g->egc.mask = 0xFFFFu;
    egc_begin(&g->egc);
    g->gdc_display_zoom = 0;
    g->gdc_write_zoom = 0;
    g->text_gdc_display_on = 1;
    g->gdc_pram[8] = 0xFFu;
    g->gdc_pram[9] = 0xFFu;
    g->pegc_bank[0] = 0;
    g->pegc_bank[1] = 1;
#if defined(_WIN32)
    g->pegc_vram = _aligned_malloc(PEGC_VRAM_SIZE, 4096);
    if (g->pegc_vram)
#else
    if (posix_memalign((void **)&g->pegc_vram, 4096, PEGC_VRAM_SIZE) == 0)
#endif
        memset(g->pegc_vram, 0, PEGC_VRAM_SIZE);
    return g;
}

void gfx_destroy(void *vg)
{
    gfx_dev *g = vg;
    if (g) {
#if defined(_WIN32)
        _aligned_free(g->pegc_vram);
#else
        free(g->pegc_vram);
#endif
    }
    free(vg);
}

static void pegc_sync_lfb(gfx_dev *g)
{
    if (!g->uc || !g->pegc_vram)
        return;
    if (g->pegc_lfb && !g->pegc_lfb_mapped) {
        uc_mem_unmap(g->uc, 0xF00000u, PEGC_VRAM_SIZE);
        if (uc_mem_map_ptr(g->uc, 0xF00000u, PEGC_VRAM_SIZE, UC_PROT_ALL,
                           g->pegc_vram) == UC_ERR_OK)
            g->pegc_lfb_mapped = 1;
    } else if (!g->pegc_lfb && g->pegc_lfb_mapped) {
        uc_mem_unmap(g->uc, 0xF00000u, PEGC_VRAM_SIZE);
        g->pegc_lfb_mapped = 0;
    }
}

/* Same-machine only. Never reinstall stale Unicorn hook handles. */
void *gfx_debug_save(void *vg)
{
    gfx_dev *g = vg;
    gfx_dev *copy = malloc(sizeof(*copy) + PEGC_VRAM_SIZE);
    if (copy) {
        *copy = *g;
        if (g->pegc_vram)
            memcpy(copy + 1, g->pegc_vram, PEGC_VRAM_SIZE);
    }
    return copy;
}

void gfx_debug_restore(void *vg, const void *saved)
{
    gfx_dev *g = vg;
    const gfx_dev *copy = saved;
    /* pc98_snapshot_restore already reset the device and removed hooks. */
    *g = *copy;
    g->pegc_lfb_mapped = 0;
    g->n_mem_hooks = 0;
    if (g->pegc_vram)
        memcpy(g->pegc_vram, copy + 1, PEGC_VRAM_SIZE);
    pegc_sync_lfb(g);
    if (copy->n_mem_hooks) {
        arm_vram_hooks(g, 1);
        memcpy(g->gvram, copy->gvram, sizeof(g->gvram));
        memcpy(g->vram_dirty, copy->vram_dirty, sizeof(g->vram_dirty));
    }
}

void gfx_reset(void *vg)
{
    gfx_dev *g = vg;
    uc_engine *uc;
    uc_hook io_hooks[2];
    int io_armed, p;
    const uint8_t *gaiji;
    uint32_t gaiji_len;
    uint8_t *pegc_vram;
    int clock_override;
    int machine_model;
    if (!g)
        return;
    if (g->uc && g->pegc_lfb_mapped) {
        uc_mem_unmap(g->uc, 0xF00000u, PEGC_VRAM_SIZE);
        g->pegc_lfb_mapped = 0;
    }
    if (g->uc && g->n_mem_hooks) {
        for (p = 0; p < g->n_mem_hooks; p++)
            uc_hook_del(g->uc, g->mem_hooks[p]);
        g->n_mem_hooks = 0;
    }
    uc = g->uc;
    io_armed = g->io_armed;
    io_hooks[0] = g->io_hooks[0];
    io_hooks[1] = g->io_hooks[1];
    gaiji = g->gaiji;
    gaiji_len = g->gaiji_len;
    pegc_vram = g->pegc_vram;
    clock_override = g->gdc_clock_override;
    machine_model = g->machine_model;
    memset(g, 0, sizeof(*g));
    g->uc = uc;
    g->io_armed = io_armed;
    g->gdc_clock_override = clock_override;
    g->machine_model = machine_model;
    g->io_hooks[0] = io_hooks[0];
    g->io_hooks[1] = io_hooks[1];
    g->gaiji = gaiji;
    g->gaiji_len = gaiji_len;
    g->pegc_vram = pegc_vram;
    if (g->pegc_vram)
        memset(g->pegc_vram, 0, PEGC_VRAM_SIZE);
    g->pegc_bank[0] = 0;
    g->pegc_bank[1] = 1;
    g->gdc_ead = 0x4000;
    g->gdc_mask = 0xFFFFu;
    g->gdc_pitch = 40;
    g->gdc_display_on = 1;
    g->egc.mask = 0xFFFFu;
    egc_begin(&g->egc);
    g->gdc_display_zoom = 0;
    g->gdc_write_zoom = 0;
    g->text_gdc_display_on = 1;
    g->gdc_pram[8] = 0xFFu;
    g->gdc_pram[9] = 0xFFu;
    g->palette[0] = 0x37u;
    g->palette[1] = 0x15u;
    g->palette[2] = 0x26u;
    g->palette[3] = 0x04u;
    for (p = 0; p < 16; p++) {
        uint8_t lv = (p == 0) ? 0u : ((p < 8) ? 10u : ((p == 8) ? 7u : 15u));
        if (p == 8) {
            g->analog_pal[p][0] = lv;
            g->analog_pal[p][1] = lv;
            g->analog_pal[p][2] = lv;
        } else {
            g->analog_pal[p][0] = (p & 2) ? lv : 0u;
            g->analog_pal[p][1] = (p & 4) ? lv : 0u;
            g->analog_pal[p][2] = (p & 1) ? lv : 0u;
        }
    }
}

void gfx_attach(void *vg, void *uc_engine_handle, int attach_io)
{
    gfx_dev *g = vg;
    g->uc = (uc_engine *)uc_engine_handle;
    if (attach_io && !g->io_armed) {
        uc_hook_add(g->uc, &g->io_hooks[0], UC_HOOK_INSN, (void *)cb_in, g,
                    1, 0, UC_X86_INS_IN);
        uc_hook_add(g->uc, &g->io_hooks[1], UC_HOOK_INSN, (void *)cb_out, g,
                    1, 0, UC_X86_INS_OUT);
        g->io_armed = 1;
    }
}

int gfx_port_in(void *vg, uint32_t port, uint32_t *value)
{
    gfx_dev *g = vg;
    if (port == 0xA0) {
        *value = gdc_status(g);
        return 1;
    }
    if (port == 0x60) {
        *value = 0x04;              /* text GDC: FIFO empty */
        return 1;
    }
    if (port == 0x62 || port == 0xA2) {
        *value = 0x00;
        return 1;
    }
    if (port == 0x9A0) {
        uint8_t bit = 0;
        if (g->reg_9a0 == 0x00u)
            bit = g->mode_6a & 1u;
        else if (g->reg_9a0 == 0x02u)
            bit = (g->mode_6a >> 2) & 1u;
        else if (g->reg_9a0 == 0x04u)
            bit = g->pegc_256 ? 1u : 0u;
        else if (g->reg_9a0 == 0x09u)
            bit = 1u;
        else if (g->reg_9a0 == 0x0Au)
            bit = (g->machine_model == 2) ? 1u : 0u; /* PEGC presence */
        *value = (uint32_t)(bit | 0x02u);
        return 1;
    }
    if (port == 0x9A2 || port == 0x9A4) {
        *value = 0x00u;
        return 1;
    }
    if (port == 0x9A8) {
        *value = g->reg_9a8;
        return 1;
    }
    if (port == 0xA8) {
        *value = g->pegc_256 ? g->analog_idx : g->palette[0];
        return 1;
    }
    if (port == 0xAA) {
        *value = g->pegc_256 ? g->pegc_pal[g->analog_idx][1]
                             : ((g->mode_6a & 1u) ? g->analog_pal[g->analog_idx & 0x0Fu][1] : g->palette[1]);
        return 1;
    }
    if (port == 0xAC) {
        *value = g->pegc_256 ? g->pegc_pal[g->analog_idx][0]
                             : ((g->mode_6a & 1u) ? g->analog_pal[g->analog_idx & 0x0Fu][0] : g->palette[2]);
        return 1;
    }
    if (port == 0xAE) {
        *value = g->pegc_256 ? g->pegc_pal[g->analog_idx][2]
                             : ((g->mode_6a & 1u) ? g->analog_pal[g->analog_idx & 0x0Fu][2] : g->palette[3]);
        return 1;
    }
    return 0;
}

static void mode_ff_write(uint8_t *reg, uint8_t b)
{
    if (b <= 0x0Fu) {
        uint8_t bit = (uint8_t)((b >> 1) & 7u);
        if (b & 1u)
            *reg |= (uint8_t)(1u << bit);
        else
            *reg &= (uint8_t)~(1u << bit);
    }
}

int gfx_port_out_sized(void *vg, uint32_t port, uint32_t value, int size)
{
    if (port < 0x4A0u || port > 0x4AFu)
        return gfx_port_out(vg, port, value);
    gfx_dev *g = vg;
    if (size == 2 && !(port & 1u) && (g->mode_6a & 0x04u))
        egc_register_write(&g->egc, port, (uint16_t)value);
    return 1;
}

int gfx_port_out(void *vg, uint32_t port, uint32_t value)
{
    uint8_t b = (uint8_t)value;
    gfx_dev *g = vg;
    switch (port) {
    case 0x62:
        g->text_gdc_cmd = b;
        g->text_gdc_param_cnt = 0;
        if (b == 0x0Cu || b == 0x0Eu || b == 0x6Cu || b == 0x6Du || b == 0x00u || b == 0x01u)
            g->text_gdc_display_on = 0u;
        else if (b == 0x6Bu || b == 0x0Fu)
            g->text_gdc_display_on = 1u;
        return 1;
    case 0x60:
        /* Retain the text GDC SYNC parameter block and the
         * PITCH value (uPD7220).  The text renderer derives
         * its geometry from mode register 1 and the PRAM
         * areas; the retained values never contradict it
         * (PITCH 80 at 80 columns, 40 at 40 columns, the
         * latter matching the 2x text scale), so this is
         * retention for observability only. */
        if ((g->text_gdc_cmd == 0x0Eu || g->text_gdc_cmd == 0x0Fu) &&
            g->text_gdc_param_cnt < 8u)
            g->text_gdc_sync[g->text_gdc_param_cnt] = b;
        else if (g->text_gdc_cmd == 0x47u &&
                 g->text_gdc_param_cnt == 0u)
            g->text_gdc_pitch = b;
        if (g->text_gdc_cmd == 0x4Bu) {
            if (g->text_gdc_param_cnt == 0u) {
                g->text_gdc_cur_on = (b >> 7) & 1u;
                g->text_gdc_csrform_set = 1u;
                g->text_gdc_csrform_lines_set = 0u;
            } else if (g->text_gdc_param_cnt == 1u) {
                g->text_gdc_cur_sc = b & 0x1Fu;
            } else if (g->text_gdc_param_cnt == 2u) {
                g->text_gdc_cur_ec = (b >> 3) & 0x1Fu;
                g->text_gdc_csrform_lines_set = 1u;
            }
            g->text_gdc_param_cnt++;
        } else if (g->text_gdc_cmd == 0x49u) {
            if (g->text_gdc_param_cnt == 0u) {
                g->text_gdc_cur_addr = (g->text_gdc_cur_addr & ~0xFFu) | b;
            } else if (g->text_gdc_param_cnt == 1u) {
                g->text_gdc_cur_addr = (g->text_gdc_cur_addr & 0xFFu) | ((uint32_t)(b & 0x3Fu) << 8);
                g->text_gdc_csrw_set = 1u;
            }
            g->text_gdc_param_cnt++;
        } else if ((g->text_gdc_cmd & 0xf0u) == 0x70u) {
            g->text_gdc_pram[((g->text_gdc_cmd & 0x0fu) + g->text_gdc_param_cnt) & 0x0fu] = b;
            g->text_gdc_param_cnt++;
            g->text_gdc_pram_set = 1;
        } else {
            /* Commands without a dedicated branch (SYNC,
             * PITCH, ...): the counter still advances so
             * the retained parameter blocks above index
             * correctly.  The counter is only read by the
             * branches keyed on the current command, and the
             * command write resets it, so this is inert for
             * them. */
            g->text_gdc_param_cnt++;
        }
        return 1;
    case 0x68: mode_ff_write(&g->mode_68, b); return 1;
    case 0x6A: {
        int was_active = egc_active(g);
        if (b >= 0x82u && b <= 0x85u) {
            mode_ff_write(&g->gdc_clock, (uint8_t)(b - 0x82u));
        } else if ((b & 0xFEu) == 0x20u) {
            if ((g->mode_6a & 0x08u) && g->machine_model == 2) {
                g->pegc_256 = (uint8_t)(b & 1u);
                arm_vram_hooks(g, (g->grcg_mode & 0x80u) != 0 || g->pegc_256 != 0);
            }
        } else if ((b & 0xFEu) == 0x68u) {
            if ((g->mode_6a & 0x08u) && g->machine_model == 2) {
                g->pegc_lfb = (uint8_t)(b & 1u);
                pegc_sync_lfb(g);
            }
        } else if ((b & 0xFEu) != 0x04u || (g->mode_6a & 0x08u)) {
            mode_ff_write(&g->mode_6a, b);
        }
        if (was_active && !egc_active(g)) {
            sync_all_planes(g);
            egc_begin(&g->egc);
        }
        return 1;
    }
    case 0x9A0: g->reg_9a0 = b; return 1;
    case 0x9A8: g->reg_9a8 = b; return 1;
    case 0x7C:
        g->grcg_mode = b;
        g->grcg_tile_idx = 0;
        arm_vram_hooks(g, (b & 0x80) != 0 || g->pegc_256 != 0);
        return 1;
    case 0x7E:
        g->grcg_tile[g->grcg_tile_idx & 3u] = b;
        g->grcg_tile_idx = (uint8_t)((g->grcg_tile_idx + 1u) & 3u);
        return 1;
    case 0xA0: gdc_write_param(g, b); return 1;
    case 0xA2: gdc_write_cmd(g, b); return 1;
    case 0xA4: g->disp_bank = (uint8_t)(b & 1u); return 1;
    case 0xA6: {
        uint8_t nb = (uint8_t)(b & 1u);
        if (nb != g->draw_bank) {
            if (g->uc && g->n_mem_hooks == 0) {
                int p;
                for (p = 0; p < N_PLANES; p++) {
                    uc_mem_read(g->uc, k_plane_base[p],
                                g->gvram[g->draw_bank & 1][p], PLANE_SIZE);
                }
            }
            g->draw_bank = nb;
            sync_all_planes(g);
        }
        return 1;
    }
    case 0xA8:
        if (g->pegc_256)
            g->analog_idx = b;
        else if (g->mode_6a & 0x01u)
            g->analog_idx = (uint8_t)(b & 0x0Fu);
        else
            g->palette[0] = b;
        return 1;
    case 0xAA:
        if (g->pegc_256)
            g->pegc_pal[g->analog_idx][1] = b;
        else if (g->mode_6a & 0x01u)
            g->analog_pal[g->analog_idx & 0x0Fu][1] = (uint8_t)(b & 0x0Fu);
        else
            g->palette[1] = b;
        return 1;
    case 0xAC:
        if (g->pegc_256)
            g->pegc_pal[g->analog_idx][0] = b;
        else if (g->mode_6a & 0x01u)
            g->analog_pal[g->analog_idx & 0x0Fu][0] = (uint8_t)(b & 0x0Fu);
        else
            g->palette[2] = b;
        return 1;
    case 0xAE:
        if (g->pegc_256)
            g->pegc_pal[g->analog_idx][2] = b;
        else if (g->mode_6a & 0x01u)
            g->analog_pal[g->analog_idx & 0x0Fu][2] = (uint8_t)(b & 0x0Fu);
        else
            g->palette[3] = b;
        return 1;
    default: return 0;
    }
}

uint32_t gfx_plane_read(void *vg, int plane, int bank, uint8_t *out,
                        uint32_t cap)
{
    gfx_dev *g = vg;
    int b;
    uint32_t n;
    if (plane < 0 || plane >= N_PLANES || !out)
        return 0;
    b = bank < 0 ? (g->disp_bank & 1) : (bank & 1);
    n = cap < PLANE_SIZE ? cap : PLANE_SIZE;
    if (!n)
        return 0;
    if (g->uc && b == (g->draw_bank & 1) && g->n_mem_hooks == 0) {
        uc_mem_read(g->uc, k_plane_base[plane], out, n);
    } else {
        memcpy(out, g->gvram[b][plane], n);
    }
    return n;
}

void gfx_write_plane(void *vg, int plane, int bank, uint32_t off,
                     const uint8_t *data, uint32_t len)
{
    gfx_dev *g = vg;
    int b;
    uint32_t n;
    if (plane < 0 || plane >= N_PLANES || !data || off >= PLANE_SIZE)
        return;
    b = bank < 0 ? (g->draw_bank & 1) : (bank & 1);
    n = len < PLANE_SIZE - off ? len : PLANE_SIZE - off;
    memcpy(&g->gvram[b][plane][off], data, n);
    if (g->uc && b == (g->draw_bank & 1))
        uc_mem_write(g->uc, k_plane_base[plane] + off, data, n);
}

int gfx_disp_bank(void *vg) { return ((gfx_dev *)vg)->disp_bank; }
int gfx_draw_bank(void *vg) { return ((gfx_dev *)vg)->draw_bank; }
int gfx_grcg_mode(void *vg) { return ((gfx_dev *)vg)->grcg_mode; }
int gfx_mode_68(void *vg) { return ((gfx_dev *)vg)->mode_68; }
void gfx_set_clock_override(void *vg, int v)
{
    gfx_dev *g = vg;
    if (g) g->gdc_clock_override = v < 0 ? -1 : (v & 3);
}
void gfx_set_machine_model(void *vg, int model)
{
    gfx_dev *g = vg;
    if (!g)
        return;
    if (model < 0 || model > 2)
        model = 2;
    g->machine_model = model;
    if (model != 2 && g->pegc_256) {
        g->pegc_256 = 0;
        g->pegc_lfb = 0;
        pegc_sync_lfb(g);
        arm_vram_hooks(g, (g->grcg_mode & 0x80u) != 0);
    }
    pegc_sync_lfb(g);
}
int gfx_machine_model(const void *vg)
{
    return vg ? ((const gfx_dev *)vg)->machine_model : 2;
}
int gfx_clock_override(const void *vg)
{
    return vg ? ((const gfx_dev *)vg)->gdc_clock_override : -1;
}
int gfx_clock_effective(const void *vg)
{
    return vg ? (int)gdc_clock_eff((const gfx_dev *)vg) : 0;
}
int gfx_mode_6a(void *vg) { return ((gfx_dev *)vg)->mode_6a; }
static unsigned pram_start(const uint8_t *area)
{
    return area[0] | ((unsigned)(area[1] & 0x3Fu) << 8);
}

static unsigned pram_lines(const uint8_t *area)
{
    return ((unsigned)(area[3] & 0x3Fu) << 4) | (area[2] >> 4);
}

static int graphics_row_offset(const gfx_dev *g, unsigned row)
{
    unsigned remaining = row;
    for (unsigned slot = 0; slot < 4u; slot++) {
        const uint8_t *area = g->gdc_pram + slot * 4u;
        unsigned lines = pram_lines(area);
        if (remaining < lines) {
            /* PRAM area byte 3 bit 6 (IM) selects the 5 MHz byte-pitch
             * unit (bit 6 set) versus the 2.5 MHz word-pitch unit
             * (bit 6 clear, PITCH advances two bytes per unit).  This
             * is the display-side rule NP21W's makegrph.c uses
             * (`remain & (1 << 14)`) and matches the BIOS AH=42h
             * programming, which writes 80 + IM=1 for 400-line areas
             * and 40 + IM=0 for 200-line areas. */
            unsigned stride = ((area[3] & 0x40u) ||
                               (g->gdc_pitch == 80u && gdc_clock_eff(g) == 3u &&
                                g->gdc_lr == 0u && g->gdc_display_zoom == 0u))
                                  ? g->gdc_pitch
                                  : g->gdc_pitch * 2u;
            stride &= ~1u;
            return (int)((pram_start(area) * 2u + remaining * stride) & 0x7FFFu);
        }
        remaining -= lines;
    }
    if (row == remaining) {
        unsigned stride = ((g->gdc_pram[3] & 0x40u) ||
                           (g->gdc_pitch == 80u && gdc_clock_eff(g) == 3u &&
                            g->gdc_lr == 0u && g->gdc_display_zoom == 0u))
                              ? g->gdc_pitch
                              : g->gdc_pitch * 2u;
        stride &= ~1u;
        return (int)((pram_start(g->gdc_pram) * 2u + row * stride) & 0x7FFFu);
    }
    return -1;
}

static unsigned gfx_vertical_repeat(const gfx_dev *g)
{
    unsigned zoom = (unsigned)g->gdc_display_zoom + 1u;
    unsigned lines = 0;
    for (unsigned slot = 0; slot < 4u; slot++)
        lines += pram_lines(g->gdc_pram + slot * 4u);
    /* Port 68h commands 08h/09h clear/set the 200LINE flip-flop;
     * Graphic GDC CSRFORM (4Bh) LR=1 sets 2 scanlines per row. */
    if (zoom == 1u && g->gdc_lr > 0u)
        return (unsigned)g->gdc_lr + 1u;
    if (zoom == 1u && ((g->mode_68 & 0x10u) || lines == 200u ||
                       (g->machine_model != 0 &&
                        gdc_clock_eff(g) != 3u &&
                        (g->gdc_pram[3] & 0x40u) == 0u &&
                        g->gdc_pitch == 40u && lines > 0u)))
        return 2u;
    return zoom;
}

int gfx_is_200(void *vg)
{
    return vg && gfx_vertical_repeat(vg) == 2u;
}

/* Command, pitch, display zoom, mode 6Ah, PRAM, digital, analog RGB. */
unsigned gfx_debug_flags(const void *vg)
{
    const gfx_dev *g = vg;
    if (!g) return 0;
    const uint8_t *pal = g->palette;
    size_t len = sizeof(g->palette);
    if (g->pegc_256) {
        pal = (const uint8_t *)g->pegc_pal;
        len = sizeof(g->pegc_pal);
    } else if (g->mode_6a & 1) {
        pal = (const uint8_t *)g->analog_pal;
        len = sizeof(g->analog_pal);
    }
    unsigned flags = g->text_gdc_display_on | (g->gdc_display_on << 1);
    for (size_t i = 0; i < len; i++)
        if (pal[i]) return flags;
    return flags | 4;
}

void gfx_debug_state(const void *vg, uint8_t out[72])
{
    const gfx_dev *g = vg;
    memset(out, 0, 72);
    if (!g)
        return;
    out[0] = g->gdc_cmd;
    out[1] = g->gdc_pitch;
    out[2] = (uint8_t)gfx_vertical_repeat(g);
    out[3] = g->mode_6a;
    memcpy(out + 4, g->gdc_pram, sizeof(g->gdc_pram));
    memcpy(out + 20, g->palette, sizeof(g->palette));
    memcpy(out + 24, g->analog_pal, sizeof(g->analog_pal));
}

int gfx_pegc_state(const void *vg, uint8_t pal_out[768])
{
    const gfx_dev *g = vg;
    if (pal_out)
        memset(pal_out, 0, 768);
    if (!g)
        return 0;
    if (pal_out)
        memcpy(pal_out, g->pegc_pal, sizeof(g->pegc_pal));
    return g->pegc_256 ? 1 : 0;
}


/* Retained SYNC parameter blocks of both GDCs (the
 * graphics GDC's at A0h/A2h, the text GDC's at 60h/62h). */
void gfx_gdc_sync_params(const void *vg, uint8_t gfx_out[8],
                         uint8_t text_out[8])
{
    const gfx_dev *g = vg;
    if (gfx_out) {
        if (g)
            memcpy(gfx_out, g->gdc_sync, 8);
        else
            memset(gfx_out, 0, 8);
    }
    if (text_out) {
        if (g)
            memcpy(text_out, g->text_gdc_sync, 8);
        else
            memset(text_out, 0, 8);
    }
}

void gfx_palette(void *vg, uint8_t *out)
{
    if (out)
        memcpy(out, ((gfx_dev *)vg)->palette, 4);
}

int gfx_vram_dirty(void *vg, int plane)
{
    gfx_dev *g = vg;
    if (plane < 0 || plane >= N_PLANES)
        return 0;
    return g->vram_dirty[plane] != 0;
}

static void rgb_from_grb3(uint8_t grb, uint8_t *r, uint8_t *g, uint8_t *b)
{
    *g = (grb & 4u) ? 255u : 0u;
    *r = (grb & 2u) ? 255u : 0u;
    *b = (grb & 1u) ? 255u : 0u;
}

void gfx_set_gaiji(void *vg, const uint8_t *gaiji, uint32_t gaiji_len)
{
    gfx_dev *g = vg;
    if (!g)
        return;
    g->gaiji = gaiji;
    g->gaiji_len = gaiji_len;
}

uint32_t gfx_snapshot_size(void)
{
    return (uint32_t)sizeof(gfx_dev);
}

void gfx_snapshot_prepare(void *dst, const void *src)
{
    gfx_dev *d = dst;
    const gfx_dev *s = src;
    int p;
    if (!d || !s)
        return;
    memcpy(d, s, sizeof(gfx_dev));
    if (s->uc && s->n_mem_hooks == 0 && (s->disp_bank & 1) == (s->draw_bank & 1)) {
        for (p = 0; p < N_PLANES; p++)
            uc_mem_read(s->uc, k_plane_base[p],
                        d->gvram[s->disp_bank & 1][p], PLANE_SIZE);
    }
    d->uc = NULL;
}

uint32_t gfx_render_rgb24_tvram(void *vg, const uint8_t *bda_053e,
                                const uint8_t *tvram_a0000,
                                const uint8_t *font, uint32_t font_len,
                                uint8_t *out_rgb24, uint32_t cap,
                                int layer_mode)
{
    const uint32_t needed = 640u * 400u * 3u;
    gfx_dev *g = vg;
    uint8_t planes[N_PLANES][PLANE_SIZE];
    int hide_cursor = (layer_mode & 0x100) != 0;
    int scanlines = (layer_mode & 0x200) != 0;
    int lm = layer_mode & 0xFF;
    int p;
    uint32_t y, x;

    if (!out_rgb24 || cap < needed)
        return 0;
    memset(out_rgb24, 0, needed);

    /* Layer 1: GVRAM (lm 0 = Composite, 2 = GVRAM only) */
    if (g && (lm == 2 || (lm == 0 && g->gdc_display_on))) {
        if (g->pegc_256 && g->pegc_vram) {
            uint32_t page_off = (uint32_t)(g->disp_bank & 1u) * 0x40000u;
            for (y = 0; y < 400u; y++) {
                uint8_t *dst = out_rgb24 + y * 640u * 3u;
                const uint8_t *src = g->pegc_vram + page_off + y * 640u;
                for (x = 0; x < 640u; x++) {
                    uint8_t idx = src[x];
                    dst[x * 3u + 0u] = g->pegc_pal[idx][0];
                    dst[x * 3u + 1u] = g->pegc_pal[idx][1];
                    dst[x * 3u + 2u] = g->pegc_pal[idx][2];
                }
            }
        } else {
        int analog16 = (g->mode_6a & 0x01u) != 0;
        unsigned repeat = gfx_vertical_repeat(g);
        /* Display zoom magnifies both axes (uPD7220 ZOOM):
         * gfx_vertical_repeat already returns the zoom
         * factor vertically; horizontally each source dot
         * covers hzoom output dots.  hzoom is 1 whenever
         * the zoom factor is 1, so unzoomed rendering is
         * unchanged. */
        unsigned hzoom = (unsigned)g->gdc_display_zoom + 1u;
        for (p = 0; p < N_PLANES; p++)
            gfx_plane_read(g, p, -1, planes[p], PLANE_SIZE);

        for (y = 0; y < 400u; y++) {
            if (scanlines && repeat > 1u && (y & 1u))
                continue;
            int row_off = graphics_row_offset(g, y / repeat);
            if (row_off < 0)
                continue;
            uint8_t *dst = out_rgb24 + y * 640u * 3u;
            for (x = 0; x < 640u; x++) {
                uint32_t sx = x / hzoom;
                uint32_t boff = ((uint32_t)row_off + (sx >> 3)) & 0x7FFFu;
                uint8_t mask = (uint8_t)(0x80u >> (sx & 7u));
                uint8_t idx = 0;
                uint8_t cr, cg, cb;
                if (planes[0][boff] & mask) idx |= 1u;
                if (planes[1][boff] & mask) idx |= 2u;
                if (planes[2][boff] & mask) idx |= 4u;
                if (planes[3][boff] & mask) idx |= 8u;
                if (analog16) {
                    cr = (uint8_t)(g->analog_pal[idx][0] * 17u);
                    cg = (uint8_t)(g->analog_pal[idx][1] * 17u);
                    cb = (uint8_t)(g->analog_pal[idx][2] * 17u);
                } else {
                    /* AE: 0/4, AA: 1/5, AC: 2/6, A8: 3/7. */
                    static const uint8_t reg_for_color[4] = {3, 1, 2, 0};
                    uint8_t reg = g->palette[reg_for_color[idx & 3u]];
                    uint8_t nib = (idx & 4u) ? (reg & 0x0Fu) : ((reg >> 4) & 0x0Fu);
                    rgb_from_grb3(nib, &cr, &cg, &cb);
                }
                dst[x * 3u + 0u] = cr;
                dst[x * 3u + 1u] = cg;
                dst[x * 3u + 2u] = cb;
            }
        }
        }
    }

    /* Layer 2: TVRAM (lm 0 = Composite when Text GDC display is on, 1 = TVRAM only) */
    if (bda_053e && tvram_a0000 && (lm == 0 || lm == 1) &&
            (lm == 1 || !g || g->text_gdc_display_on)) {
        uint32_t row, col, py, px;
        unsigned text_scale = g && (g->mode_68 & 4u) ? 2u : 1u;
        int blink_en = bda_053e[0x01u] != 0;
        int cur_base_on = (g && g->text_gdc_csrform_set)
                              ? (g->text_gdc_cur_on != 0)
                              : (bda_053e[0x00u] != 0);
        int cur_on = cur_base_on && !(hide_cursor && blink_en);
        uint16_t cur_byte = (uint16_t)(bda_053e[0x0Cu] | ((uint16_t)bda_053e[0x0Du] << 8));
        uint32_t cur_cell = (g && g->text_gdc_csrw_set) ? g->text_gdc_cur_addr : (cur_byte >> 1);
        uint32_t row_count = (g && g->text_20rows) ? 20u : 25u;
        uint32_t row_pitch = (g && g->text_20rows) ? 20u : 16u;
        uint32_t row_yoff = (g && g->text_20rows) ? 2u : 0u;
        for (row = 0; row < row_count; row++) {
            int prev_full_left = 0;
            uint8_t prev_lo7 = 0, prev_hi7 = 0;
            for (col = 0; col < 80u / text_scale; col++) {
                uint32_t cell = row * 80u + col * text_scale;
                if (g && g->text_gdc_pram_set) {
                    uint32_t top = 0, slot;
                    int found = 0;
                    for (slot = 0; slot < 4; slot++) {
                        const uint8_t *pram = &g->text_gdc_pram[slot * 4u];
                        uint32_t len = pram_lines(pram);
                        uint32_t start = pram_start(pram);
                        if (row * row_pitch >= top && row * row_pitch < top + len) {
                            cell = (start + ((row * row_pitch - top) / row_pitch) * 80u + col * text_scale) & 0xfffu;
                            found = 1;
                            break;
                        }
                        top += len;
                    }
                    if (!found) {
                        prev_full_left = 0;
                        continue;
                    }
                }
                int is_cursor = cur_on && (cell == cur_cell);
                uint8_t ch_lo = tvram_a0000[cell * 2u];
                uint8_t ch_hi = tvram_a0000[cell * 2u + 1u];
                uint8_t attr = tvram_a0000[0x2000u + cell * 2u];
                int visible = (attr & 0x01u) != 0;
                int reverse = (attr & 0x04u) != 0;
                int simple_graph = g && (g->mode_68 & 0x01u) &&
                                   (attr & 0x10u) && ch_hi == 0;
                int vline = (!simple_graph) && (attr & 0x10u) != 0;
                uint8_t grb = (uint8_t)((attr >> 5) & 0x07u);
                uint8_t fg_r, fg_g, fg_b;
                int cell_is_right = 0;
                int cell_is_full_left = 0;
                uint8_t cell_lo7 = 0, cell_hi7 = 0;
                if (visible) {
                    if (prev_full_left) {
                        /* PC-98 hardware latches a full-width kanji in the left cell
                         * and renders its right half in the next cell regardless of
                         * the code stored there (e.g. 0x0020 space or duplicate code). */
                        cell_is_right = 1;
                        cell_lo7 = prev_lo7;
                        cell_hi7 = prev_hi7;
                    } else if (ch_hi != 0) {
                        uint8_t lo7 = ch_lo & 0x7Fu;
                        uint8_t hi7 = ch_hi & 0x7Fu;
                        uint8_t krow = (uint8_t)(lo7 + 0x20u);
                        int half = (lo7 == 0x09u || lo7 == 0x0Au || lo7 == 0x0Bu);
                        if (krow >= 0x21u && krow <= 0x7Cu &&
                            ((lo7 == 0x56u || lo7 == 0x57u) ||
                             (hi7 >= 0x21u && hi7 <= 0x7Eu))) {
                            cell_is_right = ((ch_lo | ch_hi) & 0x80u) != 0;
                            cell_lo7 = lo7;
                            cell_hi7 = hi7;
                            if (!half && !cell_is_right)
                                cell_is_full_left = 1;
                        }
                    }
                }
                prev_full_left = cell_is_full_left;
                prev_lo7 = cell_lo7;
                prev_hi7 = cell_hi7;
                if (!visible && !is_cursor)
                    continue;
                rgb_from_grb3(grb, &fg_r, &fg_g, &fg_b);
                if (is_cursor && grb == 0) {
                    fg_r = fg_g = fg_b = 255u;
                }
                for (py = 0; py < 16u; py++) {
                    uint8_t bits = 0;
                    uint8_t *dst = out_rgb24 + ((row * row_pitch + row_yoff + py) * 640u + col * 8u * text_scale) * 3u;
                    int cur_line = is_cursor && (
                        !g || !g->text_gdc_csrform_lines_set ||
                        (py >= g->text_gdc_cur_sc && py <= g->text_gdc_cur_ec));
                    if (!simple_graph && visible && (font || (g && g->gaiji))) {
                        if (cell_lo7 != 0 || cell_hi7 != 0) {
                            uint8_t krow = (uint8_t)(cell_lo7 + 0x20u);
                            int half = (cell_lo7 == 0x09u || cell_lo7 == 0x0Au || cell_lo7 == 0x0Bu);
                            if (!(half && cell_is_right)) {
                                if (cell_lo7 == 0x56u || cell_lo7 == 0x57u) {
                                    if (g && g->gaiji &&
                                        cell_hi7 >= 0x20u && cell_hi7 <= 0x7Eu) {
                                        uint32_t goff =
                                            (uint32_t)(krow - 0x76u) * 0xC00u +
                                            (uint32_t)(cell_hi7 - 0x20u) * 32u +
                                            (cell_is_right ? 16u : 0u) + py;
                                        if (goff < g->gaiji_len)
                                            bits = g->gaiji[goff];
                                    }
                                } else {
                                    uint32_t foff = 0x1800u +
                                        (uint32_t)(krow - 0x21u) * 0xC00u +
                                        (uint32_t)(cell_hi7 - 0x20u) * 32u +
                                        ((!half && cell_is_right) ? 16u : 0u) + py;
                                    if (foff < font_len)
                                        bits = font[foff];
                                }
                            }
                        } else {
                            uint32_t foff = 0x800u + (uint32_t)ch_lo * 16u + py;
                            if (foff < font_len)
                                bits = font[foff];
                        }
                    }
                    for (px = 0; px < 8u * text_scale; px++) {
                        int on;
                        if (simple_graph) {
                            /* Graphic attribute (68h bit 0 = ATRSEL) with
                             * attribute bit 4: the character-code low byte is
                             * a 2-column x 4-row semi-graphic pattern,
                             * expanded to the 8x16 cell.  Bits 0-3 are the
                             * left column top-to-bottom, bits 4-7 the right. */
                            unsigned left = px < 4u * text_scale;
                            unsigned prow = py >> 2;
                            unsigned pbit = prow + (left ? 0u : 4u);
                            on = visible ? ((ch_lo & (1u << pbit)) != 0) : 0;
                        } else {
                            on = visible ? ((bits & (0x80u >> (px / text_scale))) != 0) : 0;
                            if (visible && vline && (px / text_scale) == 4u)
                                on = 1;
                        }
                        if (visible && (on ^ reverse)) {
                            dst[px * 3u + 0u] = fg_r;
                            dst[px * 3u + 1u] = fg_g;
                            dst[px * 3u + 2u] = fg_b;
                        }
                        if (cur_line) {
                            dst[px * 3u + 0u] ^= 0xFFu;
                            dst[px * 3u + 1u] ^= 0xFFu;
                            dst[px * 3u + 2u] ^= 0xFFu;
                        }
                    }
                }
            }
        }
    }
    return needed;
}

void gfx_set_text_20rows(void *vg, int enabled)
{
    gfx_dev *g = vg;
    if (g) g->text_20rows = enabled ? 1u : 0u;
}

uint32_t gfx_render_rgb24(void *vg, const uint8_t *low_mem, const uint8_t *font,
                          uint32_t font_len, uint8_t *out_rgb24, uint32_t cap,
                          int layer_mode)
{
    if (vg && low_mem)
        gfx_set_text_20rows(vg, (low_mem[0x053Cu] & 1u) != 0);
    return gfx_render_rgb24_tvram(
        vg,
        low_mem ? low_mem + 0x053Eu : NULL,
        low_mem ? low_mem + 0xA0000u : NULL,
        font, font_len, out_rgb24, cap, layer_mode);
}
