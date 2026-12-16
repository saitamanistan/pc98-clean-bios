/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * pc98_gfx.c: Shared PC-98 graphics device model (GRCG at 7Ch/7Eh, graphic
 * GDC at A0h/A2h, A4h/A6h bank selectors, 68h/6Ah mode registers, and
 * A8h..AEh digital palette).
 */
#include "pc98_gfx.h"

#include <stdlib.h>
#include <string.h>

#include <unicorn/unicorn.h>
#include <unicorn/x86.h>

#define PLANE_SIZE 0x8000u
#define N_PLANES 4

typedef struct {
    uc_engine *uc;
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
    uint8_t gdc_display_zoom;
    uint8_t gdc_lr;
    uint8_t gdc_pram[16];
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

static void cb_vram_write(uc_engine *uc, uc_mem_type type, uint64_t address,
                          int size, int64_t value, void *user_data)
{
    gfx_dev *g = user_data;
    int plane;
    uint32_t off;
    int i;
    (void)uc;
    (void)type;
    if (!vram_addr_to_plane((uint32_t)address, &plane, &off))
        return;
    for (i = 0; i < size; i++) {
        uint8_t b = (uint8_t)((uint64_t)value >> (i * 8));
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
    if (!vram_addr_to_plane((uint32_t)address, &plane, &off))
        return;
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

static void gdc_plot_xy(gfx_dev *g, int x, int y, int pat_bit)
{
    uint32_t off;
    uint8_t mask;
    uint8_t bank;
    if (!pat_bit || x < 0 || x >= 640 || y < 0 || y >= 400)
        return;
    off = (uint32_t)y * 80u + (uint32_t)(x >> 3);
    mask = (uint8_t)(0x80u >> (x & 7));
    if (g->grcg_mode & 0x80) {
        grcg_write_byte(g, off, mask);
        return;
    }
    bank = g->draw_bank & 1u;
    {
        uint8_t ov = g->gvram[bank][0][off];
        uint8_t nv;
        switch (g->gdc_mod & 3) {
        case 0: case 3: nv = (uint8_t)(ov | mask); break;
        case 1: nv = (uint8_t)(ov ^ mask); break;
        default: nv = (uint8_t)(ov & (uint8_t)~mask); break;
        }
        g->gvram[bank][0][off] = nv;
        if (g->uc)
            uc_mem_write(g->uc, k_plane_base[0] + off, &nv, 1);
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
    uint32_t dc = (uint32_t)(g->gdc_params[1] | (g->gdc_params[2] << 8));
    int16_t d  = se14((uint16_t)(g->gdc_params[3] | (g->gdc_params[4] << 8)));
    int16_t d2 = se14((uint16_t)(g->gdc_params[5] | (g->gdc_params[6] << 8)));
    int16_t d1 = se14((uint16_t)(g->gdc_params[7] | (g->gdc_params[8] << 8)));
    uint32_t dm = (uint32_t)(g->gdc_params[9] | (g->gdc_params[10] << 8));
    uint16_t pat = (uint16_t)(g->gdc_pram[8] | (g->gdc_pram[9] << 8));
    uint32_t word_off = g->gdc_ead & 0x3FFFu;
    int pitch = g->gdc_pitch ? (int)g->gdc_pitch : 40;
    /* SCREEN 3 programs PITCH 80 in the 400-line clock mode (INT 18h
       AH=42h). CURS addresses still index 16-bit words in 80-byte rows. */
    if (pitch == 80)
        pitch = 40;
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
    }

    if (x >= 0 && x < 640 && y >= 0 && y < 400) {
        g->gdc_ead = (uint16_t)(0x4000u + (uint32_t)y * (uint32_t)pitch +
                                (uint32_t)(x >> 4));
        g->gdc_dad = (uint8_t)(x & 0x0Fu);
    }
}

static void gdc_write_cmd(gfx_dev *g, uint8_t cmd)
{
    g->gdc_cmd = cmd;
    g->gdc_param_cnt = 0;
    if ((cmd & 0xFCu) == 0x20u) {
        g->gdc_mod = cmd & 3u;
    } else if (cmd == 0x6Cu) {
        gdc_exec_figd(g);
    }
}

static void gdc_write_param(gfx_dev *g, uint8_t val)
{
    uint8_t idx = g->gdc_param_cnt;
    if (idx < sizeof(g->gdc_params))
        g->gdc_params[idx] = val;
    g->gdc_param_cnt++;
    if (g->gdc_cmd == 0x46u && idx == 0) {
        g->gdc_display_zoom = (uint8_t)(val >> 4);
    } else if (g->gdc_cmd == 0x47u && idx == 1) {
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
    } else if (g->gdc_cmd == 0x4Bu && idx == 0) {
        g->gdc_lr = val & 0x1Fu;
    } else if ((g->gdc_cmd & 0xF0u) == 0x70u) {
        g->gdc_pram[((g->gdc_cmd & 0x0Fu) + idx) & 0x0Fu] = val;
    }
}

static uint64_t cb_in(uc_engine *uc, uint32_t port, int size, void *user_data)
{
    uint32_t value = 0xFFu;
    (void)uc;
    (void)user_data;
    if (port == 0x60 || port == 0xA0) {
        value = 0x04;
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
    gfx_port_out(g, port, masked);
}

void *gfx_create(void)
{
    gfx_dev *g = calloc(1, sizeof(*g));
    if (!g)
        return NULL;
    g->gdc_ead = 0x4000;
    g->gdc_mask = 0xFFFFu;
    g->gdc_pitch = 40;
    g->gdc_display_zoom = 0;
    g->text_gdc_display_on = 1;
    g->gdc_pram[8] = 0xFFu;
    g->gdc_pram[9] = 0xFFu;
    return g;
}

void gfx_destroy(void *vg)
{
    free(vg);
}

void gfx_reset(void *vg)
{
    gfx_dev *g = vg;
    uc_engine *uc;
    uc_hook io_hooks[2];
    int io_armed, p;
    const uint8_t *gaiji;
    uint32_t gaiji_len;
    if (!g)
        return;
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
    memset(g, 0, sizeof(*g));
    g->uc = uc;
    g->io_armed = io_armed;
    g->io_hooks[0] = io_hooks[0];
    g->io_hooks[1] = io_hooks[1];
    g->gaiji = gaiji;
    g->gaiji_len = gaiji_len;
    g->gdc_ead = 0x4000;
    g->gdc_mask = 0xFFFFu;
    g->gdc_pitch = 40;
    g->gdc_display_zoom = 0;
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
    (void)vg;
    if (port == 0x60 || port == 0xA0) {
        *value = 0x04;
        return 1;
    }
    if (port == 0x62 || port == 0xA2) {
        *value = 0x00;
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

int gfx_port_out(void *vg, uint32_t port, uint32_t value)
{
    uint8_t b = (uint8_t)value;
    gfx_dev *g = vg;
    switch (port) {
    case 0x62:
        g->text_gdc_cmd = b;
        g->text_gdc_param_cnt = 0;
        if (b == 0x0Cu || b == 0x6Cu || b == 0x6Du || b == 0x00u || b == 0x01u)
            g->text_gdc_display_on = 0u;
        else if (b == 0x0Du || b == 0x6Bu)
            g->text_gdc_display_on = 1u;
        return 1;
    case 0x60:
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
        }
        return 1;
    case 0x68: mode_ff_write(&g->mode_68, b); return 1;
    case 0x6A: mode_ff_write(&g->mode_6a, b); return 1;
    case 0x7C:
        g->grcg_mode = b;
        g->grcg_tile_idx = 0;
        arm_vram_hooks(g, (b & 0x80) != 0);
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
        if (g->mode_6a & 0x01u)
            g->analog_idx = (uint8_t)(b & 0x0Fu);
        else
            g->palette[0] = b;
        return 1;
    case 0xAA:
        if (g->mode_6a & 0x01u)
            g->analog_pal[g->analog_idx][1] = (uint8_t)(b & 0x0Fu);
        else
            g->palette[1] = b;
        return 1;
    case 0xAC:
        if (g->mode_6a & 0x01u)
            g->analog_pal[g->analog_idx][0] = (uint8_t)(b & 0x0Fu);
        else
            g->palette[2] = b;
        return 1;
    case 0xAE:
        if (g->mode_6a & 0x01u)
            g->analog_pal[g->analog_idx][2] = (uint8_t)(b & 0x0Fu);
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
int gfx_mode_6a(void *vg) { return ((gfx_dev *)vg)->mode_6a; }
static unsigned gfx_vertical_repeat(const gfx_dev *g)
{
    unsigned zoom = (unsigned)g->gdc_display_zoom + 1u;
    unsigned sl1 = ((unsigned)(g->gdc_pram[3] & 0x3Fu) << 4) |
                   (g->gdc_pram[2] >> 4);
    /* Port 68h commands 08h/09h clear/set the 200LINE flip-flop;
     * Graphic GDC CSRFORM (4Bh) LR=1 sets 2 scanlines per row. */
    if (zoom == 1u && g->gdc_lr > 0u)
        return (unsigned)g->gdc_lr + 1u;
    if (zoom == 1u && ((g->mode_68 & 0x10u) || sl1 == 200u))
        return 2u;
    return zoom;
}

int gfx_is_200(void *vg)
{
    return vg && gfx_vertical_repeat(vg) == 2u;
}

/* Command, pitch, display zoom, mode 6Ah, PRAM, digital, analog RGB. */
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
    if (g && (lm == 0 || lm == 2)) {
        int analog16 = (g->mode_6a & 0x01u) != 0;
        uint32_t sad1_bytes = ((uint32_t)g->gdc_pram[0] | ((uint32_t)(g->gdc_pram[1] & 0x3Fu) << 8)) * 2u;
        unsigned repeat = gfx_vertical_repeat(g);
        for (p = 0; p < N_PLANES; p++)
            gfx_plane_read(g, p, -1, planes[p], PLANE_SIZE);

        for (y = 0; y < 400u; y++) {
            if (scanlines && repeat > 1u && (y & 1u))
                continue;
            uint32_t row_off = (sad1_bytes + (y / repeat) * 80u) & 0x7FFFu;
            uint8_t *dst = out_rgb24 + y * 640u * 3u;
            for (x = 0; x < 640u; x++) {
                uint32_t boff = row_off + (x >> 3);
                uint8_t mask = (uint8_t)(0x80u >> (x & 7u));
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

    /* Layer 2: TVRAM (lm 0 = Composite when Text GDC display is on, 1 = TVRAM only) */
    if (bda_053e && tvram_a0000 && (lm == 0 || lm == 1) &&
            (lm == 1 || !g || g->text_gdc_display_on)) {
        uint32_t row, col, py, px;
        int blink_en = bda_053e[0x01u] != 0;
        int cur_base_on = (g && g->text_gdc_csrform_set)
                              ? (g->text_gdc_cur_on != 0)
                              : (bda_053e[0x00u] != 0);
        int cur_on = cur_base_on && !(hide_cursor && blink_en);
        uint16_t cur_byte = (uint16_t)(bda_053e[0x0Cu] | ((uint16_t)bda_053e[0x0Du] << 8));
        uint32_t cur_cell = (g && g->text_gdc_csrw_set) ? g->text_gdc_cur_addr : (cur_byte >> 1);
        for (row = 0; row < 25u; row++) {
            int prev_full_left = 0;
            uint8_t prev_lo7 = 0, prev_hi7 = 0;
            for (col = 0; col < 80u; col++) {
                uint32_t cell = row * 80u + col;
                if (g && g->text_gdc_pram_set) {
                    uint32_t top = 0, slot;
                    int found = 0;
                    for (slot = 0; slot < 4; slot++) {
                        const uint8_t *pram = &g->text_gdc_pram[slot * 4u];
                        uint32_t len = ((uint32_t)(pram[3] & 0x3fu) << 4) | (pram[2] >> 4);
                        uint32_t start = pram[0] | ((uint32_t)(pram[1] & 0x3fu) << 8);
                        if (row * 16u >= top && row * 16u < top + len) {
                            cell = (start + ((row * 16u - top) / 16u) * 80u + col) & 0xfffu;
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
                            hi7 >= 0x21u && hi7 <= 0x7Eu) {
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
                    uint8_t *dst = out_rgb24 + ((row * 16u + py) * 640u + col * 8u) * 3u;
                    int cur_line = is_cursor && (
                        !g || !g->text_gdc_csrform_lines_set ||
                        (py >= g->text_gdc_cur_sc && py <= g->text_gdc_cur_ec));
                    if (visible && (font || (g && g->gaiji))) {
                        if (cell_lo7 != 0 || cell_hi7 != 0) {
                            uint8_t krow = (uint8_t)(cell_lo7 + 0x20u);
                            int half = (cell_lo7 == 0x09u || cell_lo7 == 0x0Au || cell_lo7 == 0x0Bu);
                            if (!(half && cell_is_right)) {
                                if ((cell_lo7 == 0x56u || cell_lo7 == 0x57u) && g && g->gaiji) {
                                    uint32_t goff =
                                        (uint32_t)(krow - 0x76u) * 0xC00u +
                                        (uint32_t)(cell_hi7 - 0x20u) * 32u +
                                        (cell_is_right ? 16u : 0u) + py;
                                    if (goff < g->gaiji_len)
                                        bits = g->gaiji[goff];
                                } else {
                                    uint32_t foff = 0x1800u +
                                        (uint32_t)(krow - 0x21u) * 0xC00u +
                                        (uint32_t)(cell_hi7 - 0x20u) * 32u +
                                        ((!half && cell_is_right) ? 16u : 0u) + py;
                                    if (foff < font_len)
                                        bits = font[foff];
                                }
                            }
                        } else if (ch_hi == 0) {
                            uint32_t foff = 0x800u + (uint32_t)ch_lo * 16u + py;
                            if (foff < font_len)
                                bits = font[foff];
                        }
                    }
                    for (px = 0; px < 8u; px++) {
                        int on = visible ? ((bits & (0x80u >> px)) != 0) : 0;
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

uint32_t gfx_render_rgb24(void *vg, const uint8_t *low_mem, const uint8_t *font,
                          uint32_t font_len, uint8_t *out_rgb24, uint32_t cap,
                          int layer_mode)
{
    return gfx_render_rgb24_tvram(
        vg,
        low_mem ? low_mem + 0x053Eu : NULL,
        low_mem ? low_mem + 0xA0000u : NULL,
        font, font_len, out_rgb24, cap, layer_mode);
}
