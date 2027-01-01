/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "pc98_opna.h"
#include "ymfm_opn.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstring>
#include <mutex>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
constexpr unsigned CHIP_HZ = 7987200;
constexpr unsigned PCM_HZ = 48000;
constexpr unsigned PCM_CAPACITY = 4096;

struct Chip : ymfm::ymfm_interface {
    uint64_t clock = 0;
    uint64_t busy_end = 0;
    std::array<uint64_t, 2> timer{};
    std::atomic<bool> irq{false};
    std::array<uint8_t, 8192> rhythm_rom{};
    std::vector<uint8_t> adpcm_ram;
    ymfm::ym2608 synth{*this};

    Chip() : adpcm_ram(256u * 1024u, 0u) {
        rhythm_rom.fill(0x08u);
        synth.set_fidelity(ymfm::OPN_FIDELITY_MIN);
        reset();
    }

    void reset() {
        timer = {};
        busy_end = 0;
        irq.store(false, std::memory_order_relaxed);
        synth.reset();
    }

    void ymfm_set_timer(uint32_t num, int32_t duration) override {
        timer[num] = duration < 0 ? 0 : clock + std::max(duration, 1);
    }

    void ymfm_set_busy_end(uint32_t clocks) override { busy_end = clock + clocks; }
    bool ymfm_is_busy() override { return clock < busy_end; }
    void ymfm_update_irq(bool asserted) override { irq.store(asserted, std::memory_order_relaxed); }
    uint8_t ymfm_external_read(ymfm::access_class type, uint32_t address) override {
        if (type == ymfm::ACCESS_ADPCM_A)
            return rhythm_rom[address & 0x1FFFu];
        if (type == ymfm::ACCESS_ADPCM_B && !adpcm_ram.empty())
            return adpcm_ram[address & 0x3FFFFu];
        return 0;
    }
    void ymfm_external_write(ymfm::access_class type, uint32_t address, uint8_t data) override {
        if (type == ymfm::ACCESS_ADPCM_B && !adpcm_ram.empty())
            adpcm_ram[address & 0x3FFFFu] = data;
    }

    void advance(uint64_t clocks) {
        const uint64_t end = clock + clocks;
        while (true) {
            unsigned num = timer[0] && (!timer[1] || timer[0] <= timer[1]) ? 0 : 1;
            if (!timer[num] || timer[num] > end)
                break;
            clock = timer[num];
            timer[num] = 0;
            m_engine->engine_timer_expired(num);
        }
        clock = end;
    }
};

int16_t clip(int32_t sample) {
    return static_cast<int16_t>(std::clamp(sample, -32768, 32767));
}

struct Pcm86 {
    static constexpr size_t FIFO_SIZE = 0x8000;
    static constexpr std::array<uint32_t, 8> RATES = {
        44100, 33075, 22050, 16537, 11025, 8268, 5512, 4134
    };
    // 1.5 dB attenuation per step (0 = 256/256, 15 = mute).
    static constexpr std::array<int32_t, 16> VOL_SCALE = {
        256, 215, 181, 152, 128, 108, 91, 76, 64, 54, 45, 38, 32, 27, 23, 0
    };

    std::array<uint8_t, FIFO_SIZE> fifo{};
    size_t head = 0;
    size_t count = 0;
    uint8_t mask = 0;
    uint8_t vol = 0;
    uint8_t fifoctrl = 0;
    uint8_t dactrl = 0x30;
    uint32_t irq_size = 0x4000;
    bool irq_req = false;
    std::atomic<bool> irq{false};
    uint64_t phase = 0;
    int16_t cur_l = 0;
    int16_t cur_r = 0;
    uint8_t clk_bit = 0;

    void reset_fifo() {
        head = 0;
        count = 0;
        cur_l = 0;
        cur_r = 0;
    }

    void reset() {
        reset_fifo();
        mask = 0;
        vol = 0;
        fifoctrl = 0;
        dactrl = 0x30;
        irq_size = 0x4000;
        irq_req = false;
        irq.store(false, std::memory_order_relaxed);
        phase = 0;
        clk_bit = 0;
    }

    uint8_t pop_byte() {
        if (!count)
            return 0;
        uint8_t b = fifo[head];
        head = (head + 1) % FIFO_SIZE;
        --count;
        return b;
    }

    void push_byte(uint8_t b) {
        if (count >= FIFO_SIZE)
            return;
        fifo[(head + count++) % FIFO_SIZE] = b;
    }

    void set_irq(bool asserted) {
        irq_req = asserted;
        irq.store(asserted, std::memory_order_relaxed);
    }

    void step_sample() {
        const size_t prev_count = count;
        const bool is_8bit = (dactrl & 0x40u) != 0;
        const uint8_t pan = (dactrl >> 4) & 3u;
        const size_t ch = (pan == 3u) ? 2u : (pan ? 1u : 0u);
        const size_t bytes_needed = ch * (is_8bit ? 1u : 2u);
        if (bytes_needed > 0 && count >= bytes_needed) {
            auto read_sample = [&]() -> int16_t {
                if (is_8bit)
                    return static_cast<int16_t>(static_cast<int8_t>(pop_byte()) << 8);
                uint8_t hi = pop_byte();
                uint8_t lo = pop_byte();
                return static_cast<int16_t>((hi << 8) | lo);
            };
            int16_t s0 = read_sample();
            int16_t s1 = (pan == 3u) ? read_sample() : 0;
            if (pan == 3u) {
                cur_l = s0;
                cur_r = s1;
            } else if (pan == 2u) {
                cur_l = s0;
                cur_r = 0;
            } else {
                cur_l = 0;
                cur_r = s0;
            }
        } else if (count == 0) {
            cur_l = 0;
            cur_r = 0;
        }
        if ((fifoctrl & 0x20u) && prev_count > irq_size && count <= irq_size)
            set_irq(true);
    }

    void advance_frame(int32_t &out_l, int32_t &out_r, uint32_t pcm_hz) {
        const uint32_t rate = RATES[fifoctrl & 7u];
        const bool playing = (fifoctrl & 0xC0u) == 0x80u;
        phase += rate;
        while (phase >= pcm_hz) {
            phase -= pcm_hz;
            clk_bit ^= 1u;
            if (playing)
                step_sample();
        }
        if (!playing)
            return;
        const int32_t scale = VOL_SCALE[vol & 0x0Fu];
        out_l += (static_cast<int32_t>(cur_l) * scale) >> 8;
        out_r += (static_cast<int32_t>(cur_r) * scale) >> 8;
    }
};
}

struct pc98_opna {
    Chip control;
    Clock::time_point control_time = Clock::now();
    uint64_t pcm_remainder = 0;
    uint64_t control_phase = 0;
    ymfm::ym2608::output_data last_sample{};
    std::array<uint8_t, 2> address{};
    std::array<uint8_t, 6> keys{};
    std::array<uint16_t, 6> pitch{};
    std::array<uint8_t, 14> ssg{};
    std::array<uint8_t, 16> adpcm{};
    std::atomic<uint8_t> rhythm_latch{0};
    std::atomic<uint8_t> rhythm_tl{0};
    std::array<uint8_t, 6> rhythm_ch{};
    std::mutex lock;
    std::array<int16_t, PCM_CAPACITY * 2> pcm{};
    size_t head = 0;
    size_t size = 0;
    std::array<uint8_t, 8192> rhythm_rom{};
    std::atomic<int> fm_gain_pct{100};
    std::atomic<int> ssg_gain_pct{100};
    Pcm86 pcm86{};

    pc98_opna() { rhythm_rom.fill(0x08u); }
};

namespace {
void advance_frames_locked(pc98_opna_t *opna, uint64_t pcm_frames) {
    const uint32_t rate = opna->control.synth.sample_rate(CHIP_HZ);
    const uint32_t clocks_per_sample = rate ? CHIP_HZ / rate : 144;
    const int32_t fm_pct = opna->fm_gain_pct.load(std::memory_order_relaxed);
    const int32_t ssg_pct = opna->ssg_gain_pct.load(std::memory_order_relaxed);
    for (uint64_t i = 0; i < pcm_frames; ++i) {
        opna->control_phase += rate;
        while (opna->control_phase >= PCM_HZ) {
            opna->control_phase -= PCM_HZ;
            opna->control.advance(clocks_per_sample);
            opna->control.synth.generate(&opna->last_sample);
        }
        const int32_t ssg = (opna->last_sample.data[2] * ssg_pct) / 200;
        int32_t mix_l = (opna->last_sample.data[0] * fm_pct) / 100 + ssg;
        int32_t mix_r = (opna->last_sample.data[1] * fm_pct) / 100 + ssg;
        opna->pcm86.advance_frame(mix_l, mix_r, PCM_HZ);
        const int16_t l = clip(mix_l);
        const int16_t r = clip(mix_r);
        if (opna->size == PCM_CAPACITY) {
            opna->head = (opna->head + 1) % PCM_CAPACITY;
            --opna->size;
        }
        size_t pos = (opna->head + opna->size++) % PCM_CAPACITY;
        opna->pcm[2 * pos] = l;
        opna->pcm[2 * pos + 1] = r;
    }
}

void advance_locked(pc98_opna_t *opna) {
    const auto now = Clock::now();
    const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
        now - opna->control_time).count();
    if (elapsed <= 0)
        return;
    opna->control_time = now;
    // After a host pause, keep one short interval instead of replaying a backlog.
    const uint64_t ns = std::min<int64_t>(elapsed, 50000000);
    const uint64_t scaled_pcm = ns * PCM_HZ + opna->pcm_remainder;
    opna->pcm_remainder = scaled_pcm % 1000000000u;
    advance_frames_locked(opna, scaled_pcm / 1000000000u);
}
}

// Same-process only. Save device values, never mutexes or synth pointers.
namespace {
using DebugAudio = std::vector<uint8_t>;

void audio_state(pc98_opna_t &o, DebugAudio &data, bool saving) {
    std::lock_guard<std::mutex> guard(o.lock);
    ymfm::ymfm_saved_state state(data, saving);
    Chip &c = o.control;
    c.synth.save_restore(state);
    auto field = [&](auto &v) {
        auto *bytes = reinterpret_cast<uint8_t *>(&v);
        for (size_t i = 0; i < sizeof(v); ++i)
            state.save_restore(bytes[i]);
    };
    auto latch = [&](auto &v) {
        auto value = v.load();
        field(value);
        if (!saving) v.store(value);
    };
    field(c.clock);
    field(c.busy_end);
    field(c.timer);
    latch(c.irq);
    for (auto &b : c.adpcm_ram) state.save_restore(b);
    field(o.pcm_remainder);
    field(o.control_phase);
    field(o.last_sample.data);
    field(o.address);
    field(o.keys);
    field(o.pitch);
    field(o.ssg);
    field(o.adpcm);
    latch(o.rhythm_latch);
    latch(o.rhythm_tl);
    field(o.rhythm_ch);
    auto &p = o.pcm86;
    field(p.fifo);
    field(p.head);
    field(p.count);
    field(p.mask);
    field(p.vol);
    field(p.fifoctrl);
    field(p.dactrl);
    field(p.irq_size);
    field(p.irq_req);
    latch(p.irq);
    field(p.phase);
    field(p.cur_l);
    field(p.cur_r);
    field(p.clk_bit);
    if (!saving) {
        o.head = o.size = 0;
        o.control_time = Clock::now();
    }
}
}

void *opna_debug_save(pc98_opna_t *opna) {
    auto *data = new (std::nothrow) DebugAudio;
    if (!data) return nullptr;
    try {
        audio_state(*opna, *data, true);
        return data;
    } catch (...) {
        delete data;
        return nullptr;
    }
}

void opna_debug_restore(pc98_opna_t *opna, void *state) {
    audio_state(*opna, *static_cast<DebugAudio *>(state), false);
}

void opna_debug_free(void *state) {
    delete static_cast<DebugAudio *>(state);
}

pc98_opna_t *opna_create(void) {
    try { return new pc98_opna; }
    catch (...) { return nullptr; }
}
void opna_destroy(pc98_opna_t *opna) { delete opna; }
void opna_reset(pc98_opna_t *opna) {
    if (!opna)
        return;
    std::lock_guard<std::mutex> guard(opna->lock);
    opna->control.reset();
    opna->control_time = Clock::now();
    opna->pcm_remainder = 0;
    opna->control_phase = 0;
    opna->last_sample = {};
    opna->address = {};
    opna->keys = {};
    opna->pitch = {};
    opna->ssg = {};
    opna->adpcm = {};
    opna->rhythm_latch.store(0, std::memory_order_relaxed);
    opna->rhythm_tl.store(0, std::memory_order_relaxed);
    opna->rhythm_ch = {};
    opna->head = opna->size = 0;
    opna->pcm86.reset();
}
uint8_t opna_read(pc98_opna_t *opna, unsigned offset) {
    if (!opna)
        return 0xff;
    std::lock_guard<std::mutex> guard(opna->lock);
    advance_locked(opna);
    // Keep a ~20ms PCM cushion while the CPU polls 18Ch for ADPCM-B BRDY so frame-render pauses do not starve the stream.
    if (offset == 2 && (opna->adpcm[0] & 0xA0u) == 0x80u && opna->size < 960 &&
            opna->control_time < Clock::now() + std::chrono::milliseconds(25)) {
        advance_frames_locked(opna, 1);
        opna->control_time += std::chrono::nanoseconds(1000000000u / PCM_HZ);
    }
    // SSG port A includes the board's IRQ strap in bits 7:6.
    // 11 selects IRQ12 and the low six inputs are high with no joystick.
    if (offset == 1 && opna->address[0] == 0x0e)
        return 0xff;
    return opna->control.synth.read(offset);
}
void opna_write(pc98_opna_t *opna, unsigned offset, uint8_t value) {
    if (!opna)
        return;
    std::lock_guard<std::mutex> guard(opna->lock);
    advance_locked(opna);
    const unsigned bank = offset >> 1;
    if (!(offset & 1))
        opna->address[bank] = value;
    else {
        uint8_t reg = opna->address[bank];
        if (!bank && reg < opna->ssg.size())
            opna->ssg[reg] = value;
        if (!bank && reg == 0x10 && !(value & 0x80u)) {
            uint8_t prev = opna->rhythm_latch.load(std::memory_order_relaxed);
            opna->rhythm_latch.store((uint8_t)(prev | (value & 0x3Fu)), std::memory_order_relaxed);
        }
        if (!bank && reg == 0x11)
            opna->rhythm_tl.store(value & 0x3Fu, std::memory_order_relaxed);
        if (!bank && reg >= 0x18 && reg <= 0x1D)
            opna->rhythm_ch[reg - 0x18] = value;
        if (bank == 1 && reg < opna->adpcm.size())
            opna->adpcm[reg] = value;
        if (!bank && reg == 0x28 && (value & 3) != 3) {
            unsigned channel = (value & 3) + ((value & 4) ? 3 : 0);
            opna->keys[channel] = value >> 4;
        }
        if ((reg >= 0xa0 && reg <= 0xa2) || (reg >= 0xa4 && reg <= 0xa6)) {
            uint16_t &pitch = opna->pitch[3 * bank + (reg & 3)];
            pitch = reg & 4 ? (pitch & 0xff) | ((value & 0x3f) << 8)
                            : (pitch & 0x3f00) | value;
        }
    }
    opna->control.synth.write(offset, value);
}
void opna_advance(pc98_opna_t *opna) {
    if (!opna)
        return;
    std::lock_guard<std::mutex> guard(opna->lock);
    advance_locked(opna);
}

int opna_irq(const pc98_opna_t *opna) {
    return opna && (opna->control.irq.load(std::memory_order_relaxed) ||
                    opna->pcm86.irq.load(std::memory_order_relaxed));
}

uint8_t opna_pcm86_read(pc98_opna_t *opna, uint32_t port) {
    if (!opna)
        return 0xff;
    std::lock_guard<std::mutex> guard(opna->lock);
    advance_locked(opna);
    switch (port & 0x0Eu) {
    case 0x00:
        return static_cast<uint8_t>(0x40u | (opna->pcm86.mask & 0x03u));
    case 0x06:
        return static_cast<uint8_t>(
            (opna->pcm86.count >= Pcm86::FIFO_SIZE ? 0x80u : 0x00u) |
            (opna->pcm86.count == 0 ? 0x40u : 0x00u) |
            (opna->pcm86.clk_bit & 0x01u));
    case 0x08:
        return static_cast<uint8_t>(opna->pcm86.fifoctrl | (opna->pcm86.irq_req ? 0x10u : 0x00u));
    case 0x0A:
        return opna->pcm86.dactrl;
    case 0x0C:
        return opna->pcm86.pop_byte();
    default:
        return 0xff;
    }
}

void opna_pcm86_write(pc98_opna_t *opna, uint32_t port, uint8_t value) {
    if (!opna)
        return;
    std::lock_guard<std::mutex> guard(opna->lock);
    advance_locked(opna);
    switch (port & 0x0Eu) {
    case 0x00:
        opna->pcm86.mask = value & 0x03u;
        break;
    case 0x06:
        if ((value >> 5) == 5u)
            opna->pcm86.vol = value & 0x0Fu;
        break;
    case 0x08:
        if (value & 0x08u)
            opna->pcm86.reset_fifo();
        if (!(value & 0x10u))
            opna->pcm86.set_irq(false);
        opna->pcm86.fifoctrl = value & ~0x18u;
        if ((value & 0x10u) && (opna->pcm86.fifoctrl & 0xA0u) == 0xA0u &&
            opna->pcm86.count <= opna->pcm86.irq_size)
            opna->pcm86.set_irq(true);
        break;
    case 0x0A:
        if (opna->pcm86.fifoctrl & 0x20u) {
            opna->pcm86.irq_size = (static_cast<uint32_t>(value) + 1u) << 7;
            if ((opna->pcm86.fifoctrl & 0x80u) &&
                opna->pcm86.count <= opna->pcm86.irq_size)
                opna->pcm86.set_irq(true);
        } else {
            opna->pcm86.dactrl = value;
        }
        break;
    case 0x0C:
        opna->pcm86.push_byte(value);
        break;
    default:
        break;
    }
}
size_t opna_read_pcm(pc98_opna_t *opna, int16_t *pcm, size_t frames) {
    if (!opna)
        return 0;
    std::lock_guard<std::mutex> guard(opna->lock);
    advance_locked(opna);
    frames = std::min(frames, opna->size);
    for (size_t i = 0; i < frames; ++i) {
        pcm[2 * i] = opna->pcm[2 * opna->head];
        pcm[2 * i + 1] = opna->pcm[2 * opna->head + 1];
        opna->head = (opna->head + 1) % PCM_CAPACITY;
    }
    opna->size -= frames;
    return frames;
}
void opna_set_mix(pc98_opna_t *opna, int fm_percent, int ssg_percent) {
    if (!opna)
        return;
    opna->fm_gain_pct.store(std::clamp(fm_percent, 0, 1000), std::memory_order_relaxed);
    opna->ssg_gain_pct.store(std::clamp(ssg_percent, 0, 1000), std::memory_order_relaxed);
}
int opna_load_rhythm_rom(pc98_opna_t *opna, const uint8_t *data, size_t len) {
    if (!opna)
        return -1;
    std::lock_guard<std::mutex> guard(opna->lock);
    opna->rhythm_rom.fill(0x08u);
    if (data && len > 0)
        std::memcpy(opna->rhythm_rom.data(), data, std::min(len, opna->rhythm_rom.size()));
    opna->control.rhythm_rom = opna->rhythm_rom;
    return 0;
}
void opna_debug(const pc98_opna_t *opna, uint8_t out[24]) {
    std::memset(out, 0, 24);
    if (!opna)
        return;
    out[0] = 1;
    out[1] = opna->control.irq.load(std::memory_order_relaxed);
    out[2] = (opna->control.timer[0] ? 1 : 0) | (opna->control.timer[1] ? 2 : 0);
    out[3] = opna->control.clock < opna->control.busy_end;
    out[4] = opna->address[0];
    out[5] = opna->address[1];
    for (unsigned i = 0; i < 6; ++i) {
        out[6 + 3 * i] = opna->keys[i];
        out[7 + 3 * i] = opna->pitch[i] & 0xff;
        out[8 + 3 * i] = opna->pitch[i] >> 8;
    }
}

void opna_ssg_debug(const pc98_opna_t *opna, uint8_t out[14]) {
    if (opna)
        std::memcpy(out, opna->ssg.data(), opna->ssg.size());
    else
        std::memset(out, 0, 14);
}

void opna_adpcm_debug(const pc98_opna_t *opna, uint8_t out[8]) {
    if (!opna) {
        std::memset(out, 0, 8);
        return;
    }
    out[0] = opna->adpcm[0x00];
    out[1] = opna->adpcm[0x01];
    out[2] = opna->adpcm[0x09];
    out[3] = opna->adpcm[0x0A];
    out[4] = opna->adpcm[0x0B];
    out[5] = opna->adpcm[0x02];
    out[6] = opna->adpcm[0x03];
    out[7] = opna->adpcm[0x04];
}

void opna_rhythm_debug(pc98_opna_t *opna, uint8_t out[8]) {
    if (!opna) {
        std::memset(out, 0, 8);
        return;
    }
    out[0] = opna->rhythm_latch.exchange(0, std::memory_order_relaxed);
    out[1] = opna->rhythm_tl.load(std::memory_order_relaxed);
    for (unsigned i = 0; i < 6; ++i)
        out[2 + i] = opna->rhythm_ch[i];
}

void opna_pcm86_debug(pc98_opna_t *opna, uint8_t out[8]) {
    if (!opna) {
        std::memset(out, 0, 8);
        return;
    }
    std::lock_guard<std::mutex> guard(opna->lock);
    const Pcm86 &p = opna->pcm86;
    int32_t peak = std::max(std::abs(static_cast<int32_t>(p.cur_l)),
                            std::abs(static_cast<int32_t>(p.cur_r)));
    uint8_t lvl = static_cast<uint8_t>(std::min<int32_t>(255, peak >> 7));
    out[0] = p.fifoctrl;
    out[1] = p.dactrl;
    out[2] = p.vol;
    out[3] = p.mask;
    out[4] = static_cast<uint8_t>(p.count & 0xFFu);
    out[5] = static_cast<uint8_t>((p.count >> 8) & 0xFFu);
    out[6] = lvl;
    out[7] = p.irq.load(std::memory_order_relaxed) ? 1u : 0u;
}
