/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "pc98_opna.h"
#include "ymfm_opn.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <deque>
#include <mutex>
#include <thread>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
constexpr unsigned CHIP_HZ = 7987200;
constexpr unsigned PCM_HZ = 48000;
constexpr unsigned BLOCK_FRAMES = 240;
constexpr unsigned PCM_CAPACITY = 4096;
constexpr int RESET = -1;

struct Chip : ymfm::ymfm_interface {
    uint64_t clock = 0;
    uint64_t busy_end = 0;
    std::array<uint64_t, 2> timer{};
    bool irq = false;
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
        irq = false;
        synth.reset();
    }

    void ymfm_set_timer(uint32_t num, int32_t duration) override {
        timer[num] = duration < 0 ? 0 : clock + std::max(duration, 1);
    }

    void ymfm_set_busy_end(uint32_t clocks) override { busy_end = clock + clocks; }
    bool ymfm_is_busy() override { return clock < busy_end; }
    void ymfm_update_irq(bool asserted) override { irq = asserted; }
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

struct Write {
    Clock::time_point time;
    int port;
    uint8_t value;
};

int16_t clip(int32_t sample) {
    return static_cast<int16_t>(std::clamp(sample, -32768, 32767));
}
}

struct pc98_opna {
    Chip control;
    Clock::time_point control_time = Clock::now();
    uint64_t remainder = 0;
    uint64_t control_sample_phase = 0;
    std::array<uint8_t, 2> address{};
    std::array<uint8_t, 6> keys{};
    std::array<uint16_t, 6> pitch{};
    std::array<uint8_t, 14> ssg{};
    std::array<uint8_t, 16> adpcm{};
    std::atomic<uint8_t> rhythm_latch{0};
    std::atomic<uint8_t> rhythm_tl{0};
    std::array<uint8_t, 6> rhythm_ch{};
    std::mutex lock;
    std::condition_variable wake;
    std::deque<Write> writes;
    std::array<int16_t, PCM_CAPACITY * 2> pcm{};
    size_t head = 0;
    size_t size = 0;
    bool stopping = false;
    std::array<uint8_t, 8192> rhythm_rom{};
    bool rhythm_dirty = false;
    std::atomic<int> fm_gain_pct{100};
    std::atomic<int> ssg_gain_pct{100};
    std::thread worker;

    pc98_opna() : worker(&pc98_opna::run, this) { rhythm_rom.fill(0x08u); }
    ~pc98_opna() {
        {
            std::lock_guard<std::mutex> guard(lock);
            stopping = true;
        }
        wake.notify_one();
        worker.join();
    }

    void queue(int port, uint8_t value) {
        std::lock_guard<std::mutex> guard(lock);
        if (port == RESET || writes.size() >= 65536) {
            writes.clear();
            head = size = 0;
            writes.push_back({Clock::now(), RESET, 0});
        }
        if (port != RESET)
            writes.push_back({Clock::now(), port, value});
    }

    void run() {
        Chip audio;
        ymfm::ym2608::output_data sample{};
        const auto block = std::chrono::milliseconds(5);
        auto next = Clock::now();
        unsigned phase = 0;
        std::deque<Write> current;
        for (;;) {
            next += block;
            {
                std::unique_lock<std::mutex> guard(lock);
                wake.wait_until(guard, next, [this] { return stopping; });
                if (stopping)
                    return;
                if (rhythm_dirty) {
                    audio.rhythm_rom = rhythm_rom;
                    rhythm_dirty = false;
                }
                while (!writes.empty() && writes.front().time <= next) {
                    current.push_back(writes.front());
                    writes.pop_front();
                }
            }
            std::array<int16_t, BLOCK_FRAMES * 2> output;
            for (unsigned i = 0; i < BLOCK_FRAMES; ++i) {
                const auto at = next - block +
                    std::chrono::microseconds(1000000u * i / PCM_HZ);
                while (!current.empty() && current.front().time <= at) {
                    const auto event = current.front();
                    current.pop_front();
                    if (event.port == RESET)
                        audio.reset();
                    else
                        audio.synth.write(event.port, event.value);
                }
                phase += audio.synth.sample_rate(CHIP_HZ);
                while (phase >= PCM_HZ) {
                    phase -= PCM_HZ;
                    audio.advance(48);
                    audio.synth.generate(&sample);
                }
                const int32_t fm_pct = fm_gain_pct.load(std::memory_order_relaxed);
                const int32_t ssg_pct = ssg_gain_pct.load(std::memory_order_relaxed);
                const int32_t ssg = (sample.data[2] * ssg_pct) / 200;
                output[2 * i] = clip((sample.data[0] * fm_pct) / 100 + ssg);
                output[2 * i + 1] = clip((sample.data[1] * fm_pct) / 100 + ssg);
            }
            {
                std::lock_guard<std::mutex> guard(lock);
                for (unsigned i = 0; i < BLOCK_FRAMES; ++i) {
                    if (size == PCM_CAPACITY) {
                        head = (head + 1) % PCM_CAPACITY;
                        --size;
                    }
                    size_t pos = (head + size++) % PCM_CAPACITY;
                    pcm[2 * pos] = output[2 * i];
                    pcm[2 * pos + 1] = output[2 * i + 1];
                }
            }
        }
    }
};

pc98_opna_t *opna_create(void) {
    try { return new pc98_opna; }
    catch (...) { return nullptr; }
}
void opna_destroy(pc98_opna_t *opna) { delete opna; }
void opna_reset(pc98_opna_t *opna) {
    if (!opna)
        return;
    opna->control.reset();
    opna->control_time = Clock::now();
    opna->remainder = 0;
    opna->control_sample_phase = 0;
    opna->address = {};
    opna->keys = {};
    opna->pitch = {};
    opna->ssg = {};
    opna->adpcm = {};
    opna->rhythm_latch.store(0, std::memory_order_relaxed);
    opna->rhythm_tl.store(0, std::memory_order_relaxed);
    opna->rhythm_ch = {};
    opna->queue(RESET, 0);
}
uint8_t opna_read(pc98_opna_t *opna, unsigned offset) {
    opna_advance(opna);
    // SSG port A includes the board's IRQ strap in bits 7:6.
    // 11 selects IRQ12 and the low six inputs are high with no joystick.
    if (offset == 1 && opna->address[0] == 0x0e)
        return 0xff;
    return opna->control.synth.read(offset);
}
void opna_write(pc98_opna_t *opna, unsigned offset, uint8_t value) {
    opna_advance(opna);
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
    opna->queue(offset, value);
}
void opna_advance(pc98_opna_t *opna) {
    if (!opna)
        return;
    const auto now = Clock::now();
    const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
        now - opna->control_time).count();
    opna->control_time = now;
    // After a host pause, keep one short interval instead of replaying a backlog.
    const uint64_t ns = std::min<int64_t>(elapsed, 50000000);
    const uint64_t scaled = ns * CHIP_HZ + opna->remainder;
    opna->remainder = scaled % 1000000000u;
    const uint64_t clocks = scaled / 1000000000u;
    opna->control.advance(clocks);
    const uint64_t sample_rate = opna->control.synth.sample_rate(CHIP_HZ);
    opna->control_sample_phase += clocks * sample_rate;
    ymfm::ym2608::output_data sample{};
    while (opna->control_sample_phase >= CHIP_HZ) {
        opna->control_sample_phase -= CHIP_HZ;
        opna->control.synth.generate(&sample);
    }
}

int opna_irq(const pc98_opna_t *opna) { return opna && opna->control.irq; }
size_t opna_read_pcm(pc98_opna_t *opna, int16_t *pcm, size_t frames) {
    if (!opna)
        return 0;
    std::lock_guard<std::mutex> guard(opna->lock);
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
    opna->rhythm_dirty = true;
    return 0;
}
void opna_debug(const pc98_opna_t *opna, uint8_t out[24]) {
    std::memset(out, 0, 24);
    if (!opna)
        return;
    out[0] = 1;
    out[1] = opna->control.irq;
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
