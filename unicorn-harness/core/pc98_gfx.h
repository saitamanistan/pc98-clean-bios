/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Shared PC-98 GRCG and graphic uPD7220 GDC device model for Unicorn harnesses.
 */
#ifndef PC98_GFX_H
#define PC98_GFX_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

void *gfx_create(void);
void gfx_destroy(void *vg);
void gfx_reset(void *vg);
void *gfx_debug_save(void *vg);
void gfx_debug_restore(void *vg, const void *saved);
void gfx_attach(void *vg, void *uc_engine_handle, int attach_io);
void gfx_set_gaiji(void *vg, const uint8_t *gaiji, uint32_t gaiji_len);
int gfx_port_in(void *vg, uint32_t port, uint32_t *value);
int gfx_port_out(void *vg, uint32_t port, uint32_t value);
int gfx_port_out_sized(void *vg, uint32_t port, uint32_t value, int size);
uint32_t gfx_plane_read(void *vg, int plane, int bank, uint8_t *out, uint32_t cap);
void gfx_write_plane(void *vg, int plane, int bank, uint32_t off,
                     const uint8_t *data, uint32_t len);
int gfx_disp_bank(void *vg);
int gfx_draw_bank(void *vg);
int gfx_grcg_mode(void *vg);
int gfx_mode_68(void *vg);
int gfx_mode_6a(void *vg);
void gfx_set_clock_override(void *vg, int v);
int gfx_clock_override(const void *vg);
int gfx_clock_effective(const void *vg);
void gfx_set_machine_model(void *vg, int model);
int gfx_machine_model(const void *vg);
int gfx_is_200(void *vg);
unsigned gfx_debug_flags(const void *vg);
void gfx_debug_state(const void *vg, uint8_t out[72]);
int gfx_pegc_state(const void *vg, uint8_t pal_out[768]);
void gfx_gdc_sync_params(const void *vg, uint8_t gfx_out[8],
                         uint8_t text_out[8]);
void gfx_palette(void *vg, uint8_t *out);
int gfx_vram_dirty(void *vg, int plane);
uint32_t gfx_snapshot_size(void);
void gfx_snapshot_prepare(void *dst, const void *src);
uint32_t gfx_render_rgb24_tvram(void *vg, const uint8_t *bda_053e,
                                const uint8_t *tvram_a0000,
                                const uint8_t *font, uint32_t font_len,
                                uint8_t *out_rgb24, uint32_t cap,
                                int layer_mode);
uint32_t gfx_render_rgb24(void *vg, const uint8_t *low_mem, const uint8_t *font,
                          uint32_t font_len, uint8_t *out_rgb24, uint32_t cap,
                          int layer_mode);
void gfx_set_text_20rows(void *vg, int enabled);

#ifdef __cplusplus
}
#endif

#endif /* PC98_GFX_H */
