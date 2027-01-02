/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * PC-98 Sound Blaster 16 (CT2720) emulation: OPL3 (YMF262), CT1745 mixer,
 * and DSP v4.13 (direct DAC + 8/16-bit DMA PCM playback + IRQ).
 */
#ifndef PC98_SB16_H
#define PC98_SB16_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct pc98_sb16 pc98_sb16_t;

pc98_sb16_t *sb16_create(void);
void sb16_destroy(pc98_sb16_t *sb);
void sb16_reset(pc98_sb16_t *sb);

/* OPL3 (YMF262) registers: offset 0..3 (20D2h..23D2h, 28D2h..29D2h) */
uint8_t sb16_opl_read(pc98_sb16_t *sb, unsigned offset);
void sb16_opl_write(pc98_sb16_t *sb, unsigned offset, uint8_t value);

/* CT1745 Mixer: 24D2h (addr), 25D2h (data) */
uint8_t sb16_mixer_read(pc98_sb16_t *sb);
void sb16_mixer_write_addr(pc98_sb16_t *sb, uint8_t addr);
void sb16_mixer_write_data(pc98_sb16_t *sb, uint8_t value);

/* SB16 DSP: 26D2h (reset), 2AD2h (read), 2CD2h (write/status),
 * 2ED2h (read status / 8-bit IRQ ack), 2FD2h (16-bit IRQ ack) */
void sb16_dsp_write_reset(pc98_sb16_t *sb, uint8_t value);
uint8_t sb16_dsp_read_data(pc98_sb16_t *sb);
uint8_t sb16_dsp_read_write_status(pc98_sb16_t *sb);
void sb16_dsp_write_cmd(pc98_sb16_t *sb, uint8_t value);
uint8_t sb16_dsp_read_status(pc98_sb16_t *sb);
uint8_t sb16_dsp_ack16(pc98_sb16_t *sb);

/* IRQ / DMA query helpers for pc98_core.c */
int sb16_irq_pending(const pc98_sb16_t *sb);
/* Returns selected PC-98 IRQ bitmask from CT1745 reg 0x80 (default 0x02 = INT1/IR5) */
uint8_t sb16_irq_select(const pc98_sb16_t *sb);
/* Returns selected PC-98 DMA channel (0 or 3, default 0) */
int sb16_dma_channel(const pc98_sb16_t *sb);
/* Returns how many DMA bytes the DSP wants fetched right now (0 if idle/full) */
uint32_t sb16_dma_needs_bytes(pc98_sb16_t *sb);
/* Feed bytes fetched via PC-98 DMAC into DSP playback FIFO */
void sb16_dma_feed(pc98_sb16_t *sb, const uint8_t *data, uint32_t len);

/* Mix OPL3 + DSP PCM into interleaved 48 kHz signed 16-bit stereo buffer */
void sb16_mix_pcm(pc98_sb16_t *sb, int16_t *pcm, size_t frames);

/* Export 72-byte SB16 debug snapshot (DSP/Mixer/OPL3 18ch) for GUI */
void sb16_debug(const pc98_sb16_t *sb, uint8_t out[72]);

#ifdef __cplusplus
}
#endif

#endif /* PC98_SB16_H */
