/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * PC-98 Sound Blaster 16 (CT2720) emulation: OPL3 (YMF262 via ymfm),
 * CT1745 mixer, and DSP v4.13 (direct DAC + 8/16-bit DMA PCM playback).
 */
#include "pc98_sb16.h"
#include "ymfm_opl.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstring>
#include <mutex>

namespace {

constexpr uint32_t OPL3_CLOCK = 14318180u;
constexpr uint32_t PCM_HZ = 48000u;
constexpr size_t DSP_FIFO_SIZE = 16384u;

int16_t clip16(int32_t v) {
    return static_cast<int16_t>(std::clamp(v, -32768, 32767));
}

struct Opl3Chip : ymfm::ymfm_interface {
    ymfm::ymf262 synth{*this};
    ymfm::ymf262::output_data last_out{};
    uint64_t sample_rate = 49716u;
    uint64_t phase = 0;

    Opl3Chip() { reset(); }

    void reset() {
        synth.reset();
        sample_rate = synth.sample_rate(OPL3_CLOCK);
        if (sample_rate == 0)
            sample_rate = 49716u;
        phase = 0;
        last_out.clear();
    }

    void step_frame(int32_t &out_l, int32_t &out_r) {
        phase += sample_rate;
        while (phase >= PCM_HZ) {
            phase -= PCM_HZ;
            synth.generate(&last_out, 1);
        }
        /* YMF262 outputs 4 channels: 0+2 -> Left, 1+3 -> Right */
        out_l = last_out.data[0] + last_out.data[2];
        out_r = last_out.data[1] + last_out.data[3];
    }
};

}  // namespace

struct pc98_sb16 {
    std::mutex lock;
    Opl3Chip opl3;

    /* CT1745 Mixer */
    uint8_t mixer_addr = 0;
    std::array<uint8_t, 256> mixer_regs{};

    /* Shadowed OPL3 channel state for GUI display (18 2-op channels) */
    uint8_t opl_addr[2]{};
    uint8_t opl_key[18]{};
    uint16_t opl_fnum[18]{};

    /* DSP v4.13 state */
    uint8_t dsp_reset_state = 0;
    uint8_t dsp_test_reg = 0;
    uint8_t dsp_speaker = 1;
    std::array<uint8_t, 16> dsp_in_q{};
    uint32_t dsp_in_head = 0;
    uint32_t dsp_in_tail = 0;
    uint32_t dsp_in_len = 0;

    uint8_t dsp_cmd = 0;
    uint8_t dsp_cmd_args[4]{};
    uint8_t dsp_cmd_expect = 0;
    uint8_t dsp_cmd_pos = 0;

    /* DSP DMA / PCM playback */
    uint32_t sample_rate = 22050u;
    uint32_t block_size = 0x1000u;
    uint32_t dma_remaining = 0;
    std::atomic<bool> dma_active{false};
    std::atomic<bool> audio_active{false};
    bool opl3_touched = false;
    bool dma_paused = false;
    bool dma_autoinit = false;
    bool dma_16bit = false;
    bool dma_signed = false;
    bool dma_stereo = false;

    std::atomic<bool> irq8{false};
    std::atomic<bool> irq16{false};

    std::array<uint8_t, DSP_FIFO_SIZE> pcm_fifo{};
    size_t pcm_head = 0;
    size_t pcm_count = 0;
    uint64_t pcm_phase = 0;
    int16_t cur_l = 0;
    int16_t cur_r = 0;

    void dsp_push_read(uint8_t b) {
        if (dsp_in_len < dsp_in_q.size()) {
            dsp_in_q[dsp_in_head] = b;
            dsp_in_head = (dsp_in_head + 1u) % static_cast<uint32_t>(dsp_in_q.size());
            dsp_in_len++;
        }
    }

    void reset_mixer() {
        mixer_regs.fill(0);
        mixer_regs[0x30] = 0xC0u; /* Master L */
        mixer_regs[0x31] = 0xC0u; /* Master R */
        mixer_regs[0x32] = 0xC0u; /* Voice L */
        mixer_regs[0x33] = 0xC0u; /* Voice R */
        mixer_regs[0x34] = 0xC0u; /* FM/OPL3 L */
        mixer_regs[0x35] = 0xC0u; /* FM/OPL3 R */
        mixer_regs[0x80] = 0x02u; /* PC-98 default: INT1 (Master IR5) */
        mixer_regs[0x81] = 0x01u; /* PC-98 default: DMA ch0 */
        mixer_regs[0x82] = 0x20u; /* CT1745 ID bits */
    }

    void reset_dsp() {
        dsp_in_head = dsp_in_tail = dsp_in_len = 0;
        dsp_cmd = 0;
        dsp_cmd_expect = 0;
        dsp_cmd_pos = 0;
        dsp_speaker = 1;
        sample_rate = 22050u;
        block_size = 0x1000u;
        dma_remaining = 0;
        dma_active.store(false, std::memory_order_release);
        dma_paused = false;
        dma_autoinit = false;
        dma_16bit = false;
        dma_signed = false;
        dma_stereo = false;
        irq8.store(false, std::memory_order_relaxed);
        irq16.store(false, std::memory_order_relaxed);
        pcm_head = pcm_count = 0;
        pcm_phase = 0;
        cur_l = cur_r = 0;
    }

    void reset_all() {
        opl3.reset();
        opl3_touched = false;
        std::memset(opl_addr, 0, sizeof(opl_addr));
        std::memset(opl_key, 0, sizeof(opl_key));
        std::memset(opl_fnum, 0, sizeof(opl_fnum));
        audio_active.store(false, std::memory_order_release);
        reset_mixer();
        dsp_reset_state = 0;
        dsp_test_reg = 0;
        reset_dsp();
    }

    void exec_dsp_command() {
        const uint8_t cmd = dsp_cmd;
        switch (cmd) {
        case 0x10u: { /* Direct 8-bit DAC output */
            int16_t s = static_cast<int16_t>((static_cast<int>(dsp_cmd_args[0]) - 128) << 8);
            cur_l = cur_r = s;
            audio_active.store(true, std::memory_order_release);
            break;
        }
        case 0x14u: { /* 8-bit single-cycle DMA DAC */
            uint32_t cnt = static_cast<uint32_t>(dsp_cmd_args[0]) |
                           (static_cast<uint32_t>(dsp_cmd_args[1]) << 8);
            block_size = cnt + 1u;
            dma_remaining = block_size;
            dma_16bit = false;
            dma_signed = false;
            dma_stereo = false;
            dma_autoinit = false;
            dma_paused = false;
            dma_active.store(true, std::memory_order_release);
            audio_active.store(true, std::memory_order_release);
            break;
        }
        case 0x1Cu:
        case 0x90u: { /* 8-bit auto-init DMA DAC */
            dma_remaining = block_size ? block_size : 1u;
            dma_16bit = false;
            dma_signed = false;
            dma_stereo = false;
            dma_autoinit = true;
            dma_paused = false;
            dma_active.store(true, std::memory_order_release);
            audio_active.store(true, std::memory_order_release);
            break;
        }
        case 0x40u: { /* Set Time Constant */
            uint32_t denom = 256u - static_cast<uint32_t>(dsp_cmd_args[0]);
            if (denom == 0)
                denom = 1u;
            sample_rate = std::clamp<uint32_t>(1000000u / denom, 4000u, 48000u);
            break;
        }
        case 0x41u:
        case 0x42u: { /* Set Output/Input Sample Rate (big-endian) */
            uint32_t sr = (static_cast<uint32_t>(dsp_cmd_args[0]) << 8) |
                          static_cast<uint32_t>(dsp_cmd_args[1]);
            sample_rate = std::clamp<uint32_t>(sr, 4000u, 48000u);
            break;
        }
        case 0x48u: { /* Set DMA Block Transfer Size */
            uint32_t cnt = static_cast<uint32_t>(dsp_cmd_args[0]) |
                           (static_cast<uint32_t>(dsp_cmd_args[1]) << 8);
            block_size = cnt + 1u;
            break;
        }
        case 0xD0u: /* Halt 8-bit DMA */
            if (!dma_16bit) dma_paused = true;
            break;
        case 0xD1u: /* Enable speaker */
            dsp_speaker = 1;
            break;
        case 0xD3u: /* Disable speaker */
            dsp_speaker = 0;
            break;
        case 0xD4u: /* Continue 8-bit DMA */
            if (!dma_16bit) dma_paused = false;
            break;
        case 0xD5u: /* Halt 16-bit DMA */
            if (dma_16bit) dma_paused = true;
            break;
        case 0xD6u: /* Continue 16-bit DMA */
            if (dma_16bit) dma_paused = false;
            break;
        case 0xD8u: /* Speaker status */
            dsp_push_read(dsp_speaker ? 0xFFu : 0x00u);
            break;
        case 0xD9u: /* Exit 16-bit auto-init DMA */
            if (dma_16bit) dma_autoinit = false;
            break;
        case 0xDAu: /* Exit 8-bit auto-init DMA */
            if (!dma_16bit) dma_autoinit = false;
            break;
        case 0xE0u: /* DSP Identification */
            dsp_push_read(static_cast<uint8_t>(~dsp_cmd_args[0]));
            break;
        case 0xE1u: /* DSP Version (v4.13) */
            dsp_push_read(0x04u);
            dsp_push_read(0x0Du);
            break;
        case 0xE4u: /* Write Test Register */
            dsp_test_reg = dsp_cmd_args[0];
            break;
        case 0xE8u: /* Read Test Register */
            dsp_push_read(dsp_test_reg);
            break;
        case 0xF2u: /* Trigger 8-bit IRQ */
            irq8.store(true, std::memory_order_release);
            break;
        case 0xF3u: /* Trigger 16-bit IRQ */
            irq16.store(true, std::memory_order_release);
            break;
        default:
            if ((cmd & 0xF0u) == 0xB0u || (cmd & 0xF0u) == 0xC0u) {
                /* SB16 16-bit (0xBx) / 8-bit (0xCx) DMA playback */
                bool is_16 = ((cmd & 0xF0u) == 0xB0u);
                bool is_in = ((cmd & 0x08u) != 0u);
                if (!is_in) {
                    uint8_t mode = dsp_cmd_args[0];
                    uint32_t cnt = static_cast<uint32_t>(dsp_cmd_args[1]) |
                                   (static_cast<uint32_t>(dsp_cmd_args[2]) << 8);
                    uint32_t samples = cnt + 1u;
                    block_size = is_16 ? (samples * 2u) : samples;
                    dma_remaining = block_size;
                    dma_16bit = is_16;
                    dma_signed = ((mode & 0x10u) != 0u);
                    dma_stereo = ((mode & 0x20u) != 0u);
                    dma_autoinit = ((cmd & 0x04u) != 0u);
                    dma_paused = false;
                    dma_active.store(true, std::memory_order_release);
                    audio_active.store(true, std::memory_order_release);
                }
            }
            break;
        }
    }

    uint8_t pop_pcm_byte() {
        uint8_t b = pcm_fifo[pcm_head];
        pcm_head = (pcm_head + 1u) % DSP_FIFO_SIZE;
        pcm_count--;
        return b;
    }

    void step_dsp_pcm(int32_t &out_l, int32_t &out_r) {
        const size_t bytes_per_frame =
            (dma_16bit ? 2u : 1u) * (dma_stereo ? 2u : 1u);
        if (pcm_count >= bytes_per_frame) {
            pcm_phase += sample_rate;
            while (pcm_phase >= PCM_HZ && pcm_count >= bytes_per_frame) {
                pcm_phase -= PCM_HZ;
                auto read_sample = [&]() -> int16_t {
                    if (dma_16bit) {
                        uint8_t lo = pop_pcm_byte();
                        uint8_t hi = pop_pcm_byte();
                        uint16_t u = static_cast<uint16_t>(lo | (static_cast<uint16_t>(hi) << 8));
                        return dma_signed ? static_cast<int16_t>(u)
                                          : static_cast<int16_t>(static_cast<int32_t>(u) - 32768);
                    }
                    uint8_t b = pop_pcm_byte();
                    return dma_signed ? static_cast<int16_t>(static_cast<int8_t>(b) << 8)
                                      : static_cast<int16_t>((static_cast<int>(b) - 128) << 8);
                };
                if (dma_stereo) {
                    cur_l = read_sample();
                    cur_r = read_sample();
                } else {
                    cur_l = cur_r = read_sample();
                }
            }
        }
        if (!dsp_speaker) {
            out_l = out_r = 0;
        } else {
            out_l = cur_l;
            out_r = cur_r;
        }
    }
};

pc98_sb16_t *sb16_create(void) {
    auto *sb = new (std::nothrow) pc98_sb16();
    if (sb)
        sb->reset_all();
    return sb;
}

void sb16_destroy(pc98_sb16_t *sb) {
    delete sb;
}

void sb16_reset(pc98_sb16_t *sb) {
    if (!sb) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    sb->reset_all();
}

uint8_t sb16_opl_read(pc98_sb16_t *sb, unsigned offset) {
    if (!sb) return 0xFFu;
    std::lock_guard<std::mutex> guard(sb->lock);
    unsigned o = offset & 3u;
    if (o == 0u || o == 2u)
        return sb->opl3.synth.read_status();
    return 0xFFu;
}

void sb16_opl_write(pc98_sb16_t *sb, unsigned offset, uint8_t value) {
    if (!sb) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    unsigned o = offset & 3u;
    sb->opl3.synth.write(o, value);
    sb->opl3_touched = true;
    sb->audio_active.store(true, std::memory_order_release);
    unsigned bank = (o >> 1) & 1u;
    if ((o & 1u) == 0u) {
        sb->opl_addr[bank] = value;
    } else {
        uint8_t reg = sb->opl_addr[bank];
        if (reg >= 0xA0u && reg <= 0xA8u) {
            unsigned ch = bank * 9u + (reg - 0xA0u);
            sb->opl_fnum[ch] = static_cast<uint16_t>((sb->opl_fnum[ch] & 0xFF00u) | value);
        } else if (reg >= 0xB0u && reg <= 0xB8u) {
            unsigned ch = bank * 9u + (reg - 0xB0u);
            sb->opl_key[ch] = (value & 0x20u) ? 1u : 0u;
            sb->opl_fnum[ch] = static_cast<uint16_t>((sb->opl_fnum[ch] & 0x00FFu) |
                                                     (static_cast<uint16_t>(value & 0x1Fu) << 8));
        }
    }
}

uint8_t sb16_mixer_read(pc98_sb16_t *sb) {
    if (!sb) return 0xFFu;
    std::lock_guard<std::mutex> guard(sb->lock);
    if (sb->mixer_addr == 0x82u) {
        uint8_t st = 0x20u;
        if (sb->irq8.load(std::memory_order_acquire)) st |= 0x01u;
        if (sb->irq16.load(std::memory_order_acquire)) st |= 0x02u;
        return st;
    }
    return sb->mixer_regs[sb->mixer_addr];
}

void sb16_mixer_write_addr(pc98_sb16_t *sb, uint8_t addr) {
    if (!sb) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    sb->mixer_addr = addr;
}

void sb16_mixer_write_data(pc98_sb16_t *sb, uint8_t value) {
    if (!sb) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    if (sb->mixer_addr == 0x00u) {
        sb->reset_mixer();
        return;
    }
    if (sb->mixer_addr == 0x82u)
        return; /* read-only IRQ status */
    sb->mixer_regs[sb->mixer_addr] = value;
}

void sb16_dsp_write_reset(pc98_sb16_t *sb, uint8_t value) {
    if (!sb) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    if (value & 1u) {
        sb->dsp_reset_state = 1;
        sb->reset_dsp();
    } else if (sb->dsp_reset_state) {
        sb->dsp_reset_state = 0;
        sb->reset_dsp();
        sb->dsp_push_read(0xAAu);
    }
}

uint8_t sb16_dsp_read_data(pc98_sb16_t *sb) {
    if (!sb) return 0xFFu;
    std::lock_guard<std::mutex> guard(sb->lock);
    if (sb->dsp_in_len == 0)
        return 0xFFu;
    uint8_t v = sb->dsp_in_q[sb->dsp_in_tail];
    sb->dsp_in_tail = (sb->dsp_in_tail + 1u) % static_cast<uint32_t>(sb->dsp_in_q.size());
    sb->dsp_in_len--;
    return v;
}

uint8_t sb16_dsp_read_write_status(pc98_sb16_t *sb) {
    if (!sb) return 0xFFu;
    /* Bit 7 = 0: DSP ready to accept command/data */
    return 0x7Fu;
}

void sb16_dsp_write_cmd(pc98_sb16_t *sb, uint8_t value) {
    if (!sb) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    if (sb->dsp_cmd_expect > 0) {
        sb->dsp_cmd_args[sb->dsp_cmd_pos++] = value;
        if (sb->dsp_cmd_pos >= sb->dsp_cmd_expect) {
            sb->dsp_cmd_expect = 0;
            sb->exec_dsp_command();
        }
        return;
    }
    sb->dsp_cmd = value;
    sb->dsp_cmd_pos = 0;
    switch (value) {
    case 0x10u:
    case 0x40u:
    case 0xE0u:
    case 0xE4u:
        sb->dsp_cmd_expect = 1;
        break;
    case 0x14u:
    case 0x41u:
    case 0x42u:
    case 0x48u:
        sb->dsp_cmd_expect = 2;
        break;
    default:
        if ((value & 0xF0u) == 0xB0u || (value & 0xF0u) == 0xC0u) {
            sb->dsp_cmd_expect = 3;
        } else {
            sb->dsp_cmd_expect = 0;
            sb->exec_dsp_command();
        }
        break;
    }
}

uint8_t sb16_dsp_read_status(pc98_sb16_t *sb) {
    if (!sb) return 0xFFu;
    std::lock_guard<std::mutex> guard(sb->lock);
    sb->irq8.store(false, std::memory_order_release);
    return sb->dsp_in_len > 0 ? 0xFFu : 0x7Fu;
}

uint8_t sb16_dsp_ack16(pc98_sb16_t *sb) {
    if (!sb) return 0xFFu;
    sb->irq16.store(false, std::memory_order_release);
    return 0xFFu;
}

int sb16_irq_pending(const pc98_sb16_t *sb) {
    if (!sb) return 0;
    return sb->irq8.load(std::memory_order_acquire) ||
           sb->irq16.load(std::memory_order_acquire);
}

uint8_t sb16_irq_select(const pc98_sb16_t *sb) {
    if (!sb) return 0x02u;
    return sb->mixer_regs[0x80] & 0x0Fu;
}

int sb16_dma_channel(const pc98_sb16_t *sb) {
    if (!sb) return 0;
    uint8_t sel = sb->mixer_regs[0x81];
    if (sel & 0x08u) return 3;
    return 0;
}

uint32_t sb16_dma_needs_bytes(pc98_sb16_t *sb) {
    if (!sb || !sb->dma_active.load(std::memory_order_acquire))
        return 0;
    std::lock_guard<std::mutex> guard(sb->lock);
    if (!sb->dma_active.load(std::memory_order_relaxed) ||
        sb->dma_paused || sb->dma_remaining == 0)
        return 0;
    const size_t free_space = DSP_FIFO_SIZE - sb->pcm_count;
    if (free_space < 256u)
        return 0;
    uint32_t want = std::min<uint32_t>(sb->dma_remaining,
                                       static_cast<uint32_t>(std::min<size_t>(free_space, 512u)));
    return want;
}

void sb16_dma_feed(pc98_sb16_t *sb, const uint8_t *data, uint32_t len) {
    if (!sb || !data || len == 0) return;
    std::lock_guard<std::mutex> guard(sb->lock);
    for (uint32_t i = 0; i < len && sb->pcm_count < DSP_FIFO_SIZE; ++i) {
        size_t tail = (sb->pcm_head + sb->pcm_count) % DSP_FIFO_SIZE;
        sb->pcm_fifo[tail] = data[i];
        sb->pcm_count++;
    }
    if (len >= sb->dma_remaining) {
        if (sb->dma_16bit)
            sb->irq16.store(true, std::memory_order_release);
        else
            sb->irq8.store(true, std::memory_order_release);
        if (sb->dma_autoinit) {
            sb->dma_remaining = sb->block_size ? sb->block_size : 1u;
        } else {
            sb->dma_remaining = 0;
            sb->dma_active.store(false, std::memory_order_release);
        }
    } else {
        sb->dma_remaining -= len;
    }
}

void sb16_mix_pcm(pc98_sb16_t *sb, int16_t *pcm, size_t frames) {
    if (!sb || !pcm || frames == 0) return;
    if (!sb->audio_active.load(std::memory_order_acquire))
        return;
    std::lock_guard<std::mutex> guard(sb->lock);
    /* CT1745 volumes: 5-bit (bits 7..3) in 0..31 */
    const int32_t master_l = (sb->mixer_regs[0x30] >> 3) & 0x1F;
    const int32_t master_r = (sb->mixer_regs[0x31] >> 3) & 0x1F;
    const int32_t voice_l = (sb->mixer_regs[0x32] >> 3) & 0x1F;
    const int32_t voice_r = (sb->mixer_regs[0x33] >> 3) & 0x1F;
    const int32_t fm_l = (sb->mixer_regs[0x34] >> 3) & 0x1F;
    const int32_t fm_r = (sb->mixer_regs[0x35] >> 3) & 0x1F;

    for (size_t i = 0; i < frames; ++i) {
        int32_t opl_l = 0, opl_r = 0;
        int32_t dsp_l = 0, dsp_r = 0;
        if (sb->opl3_touched)
            sb->opl3.step_frame(opl_l, opl_r);
        sb->step_dsp_pcm(dsp_l, dsp_r);

        int32_t mix_l = ((opl_l * fm_l) / 31 + (dsp_l * voice_l) / 31) * master_l / 31;
        int32_t mix_r = ((opl_r * fm_r) / 31 + (dsp_r * voice_r) / 31) * master_r / 31;
        pcm[2 * i] = clip16(static_cast<int32_t>(pcm[2 * i]) + mix_l);
        pcm[2 * i + 1] = clip16(static_cast<int32_t>(pcm[2 * i + 1]) + mix_r);
    }
}

void sb16_debug(const pc98_sb16_t *sb, uint8_t out[72]) {
    std::memset(out, 0, 72);
    if (!sb)
        return;
    out[0] = 1u;
    uint8_t flags = 0;
    if (sb->dma_active.load(std::memory_order_relaxed)) flags |= 0x01u;
    if (sb->dma_16bit) flags |= 0x02u;
    if (sb->dma_stereo) flags |= 0x04u;
    if (sb->dma_autoinit) flags |= 0x08u;
    if (sb->dsp_speaker) flags |= 0x10u;
    if (sb->irq8.load(std::memory_order_relaxed)) flags |= 0x20u;
    if (sb->irq16.load(std::memory_order_relaxed)) flags |= 0x40u;
    if (sb->opl3_touched) flags |= 0x80u;
    out[1] = flags;
    out[2] = static_cast<uint8_t>(sb->sample_rate & 0xFFu);
    out[3] = static_cast<uint8_t>((sb->sample_rate >> 8) & 0xFFu);
    out[4] = sb->mixer_regs[0x30];
    out[5] = sb->mixer_regs[0x31];
    out[6] = sb->mixer_regs[0x32];
    out[7] = sb->mixer_regs[0x33];
    out[8] = sb->mixer_regs[0x34];
    out[9] = sb->mixer_regs[0x35];
    out[10] = sb->mixer_regs[0x80];
    out[11] = sb->mixer_regs[0x81];
    int32_t peak = std::max(std::abs(static_cast<int32_t>(sb->cur_l)),
                            std::abs(static_cast<int32_t>(sb->cur_r)));
    out[12] = static_cast<uint8_t>(std::min<int32_t>(255, peak >> 7));
    for (unsigned ch = 0; ch < 18u; ++ch) {
        out[16u + ch * 3u] = sb->opl_key[ch];
        out[17u + ch * 3u] = static_cast<uint8_t>(sb->opl_fnum[ch] & 0xFFu);
        out[18u + ch * 3u] = static_cast<uint8_t>((sb->opl_fnum[ch] >> 8) & 0x1Fu);
    }
}
