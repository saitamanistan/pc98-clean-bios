#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build a freely distributable 8 KiB YM2608 (OPNA) ADPCM-A rhythm ROM.

Encodes 6 mono WAV files into the fixed YM2608 ADPCM-A address map matching
ymfm's ym2608 implementation (unicorn-harness/core/third_party/ymfm/ymfm_opn.cpp
and ymfm_adpcm.cpp). Uses only the Python standard library.

Default source samples are CC0-1.0 acoustic drum recordings (Virtuosity Drums)
stored in tools/rhythm_rom/acoustic/ (see docs/rhythm-rom.md for provenance and
license). A classic TR-808 CC0 kit is also included in tools/rhythm_rom/tr808/.
"""

from __future__ import annotations

import argparse
import math
import os
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

ROM_SIZE = 8192

# PC-98 OPNA master clock: 7.9872 MHz.
# FM sample rate = 7987200 / (6 * 24) = 55466.666... Hz.
# In ymfm_opn.cpp, ADPCM-A ch 0-3 clock every 4 FM samples, ch 4-5 every 8.
RATE_HIGH = 7987200.0 / (6.0 * 24.0 * 4.0)  # ~13866.67 Hz
RATE_LOW = 7987200.0 / (6.0 * 24.0 * 8.0)   # ~6933.33 Hz

# Exact step table and step increments from YM2608 / ymfm_adpcm.cpp.
STEPS: Tuple[int, ...] = (
    16, 17, 19, 21, 23, 25, 28,
    31, 34, 37, 41, 45, 50, 55,
    60, 66, 73, 80, 88, 97, 107,
    118, 130, 143, 157, 173, 190, 209,
    230, 253, 279, 307, 337, 371, 408,
    449, 494, 544, 598, 658, 724, 796,
    876, 963, 1060, 1166, 1282, 1411, 1552,
)
STEP_INC: Tuple[int, ...] = (-1, -1, -1, -1, 2, 5, 7, 9)


@dataclass(frozen=True)
class RhythmSlot:
    name: str
    start: int
    end: int  # inclusive byte offset
    sample_rate: float
    filename: str
    fade_ms: float = 12.0

    @property
    def num_bytes(self) -> int:
        return self.end - self.start + 1

    @property
    def num_samples(self) -> int:
        return self.num_bytes * 2


SLOTS: Tuple[RhythmSlot, ...] = (
    RhythmSlot("bd",  0x0000, 0x01BF, RATE_HIGH, "bd.wav",  fade_ms=10.0),
    RhythmSlot("sd",  0x01C0, 0x043F, RATE_HIGH, "sd.wav",  fade_ms=12.0),
    RhythmSlot("top", 0x0440, 0x1B7F, RATE_HIGH, "top.wav", fade_ms=80.0),
    RhythmSlot("hh",  0x1B80, 0x1CFF, RATE_HIGH, "hh.wav",  fade_ms=8.0),
    RhythmSlot("tom", 0x1D00, 0x1F7F, RATE_LOW,  "tom.wav", fade_ms=20.0),
    RhythmSlot("rim", 0x1F80, 0x1FFF, RATE_LOW,  "rim.wav", fade_ms=6.0),
)


def read_wav_mono(path: Path) -> Tuple[List[float], int]:
    """Read an uncompressed PCM WAV file and return normalized mono samples [-1, 1]."""
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if sampwidth == 1:
        vals = [(b - 128) / 128.0 for b in raw]
    elif sampwidth == 2:
        fmt = f"<{len(raw) // 2}h"
        vals = [s / 32768.0 for s in struct.unpack(fmt, raw)]
    elif sampwidth == 3:
        vals = []
        for i in range(0, len(raw), 3):
            v = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if v & 0x800000:
                v -= 0x1000000
            vals.append(v / 8388608.0)
    elif sampwidth == 4:
        fmt = f"<{len(raw) // 4}i"
        vals = [s / 2147483648.0 for s in struct.unpack(fmt, raw)]
    else:
        raise ValueError(f"{path}: unsupported WAV sample width: {sampwidth} bytes")

    if channels == 1:
        return vals, framerate
    mono = [
        sum(vals[i:i + channels]) / channels
        for i in range(0, len(vals) - (len(vals) % channels), channels)
    ]
    return mono, framerate


def trim_leading_silence(samples: Sequence[float], threshold: float = 0.005) -> List[float]:
    """Trim leading silence so the drum transient starts immediately."""
    for idx, s in enumerate(samples):
        if abs(s) >= threshold:
            return list(samples[idx:])
    return list(samples)


def resample_sinc(samples: Sequence[float], src_rate: float, dst_rate: float, out_len: int) -> List[float]:
    """Resample with a Hann-windowed sinc kernel for crisp transients and clean low end."""
    if not samples or out_len <= 0:
        return [0.0] * max(0, out_len)
    ratio = src_rate / dst_rate
    cutoff = min(1.0, 0.92 / ratio) if ratio > 1.0 else 1.0
    taps = 6
    src_len = len(samples)
    out: List[float] = []
    for i in range(out_len):
        pos = i * ratio
        if pos >= src_len:
            out.append(0.0)
            continue
        center = int(math.floor(pos))
        lo = max(0, center - taps)
        hi = min(src_len - 1, center + taps)
        acc = 0.0
        wsum = 0.0
        for j in range(lo, hi + 1):
            x = j - pos
            # Hann window
            wx = (x + taps) / (2.0 * taps)
            win = 0.5 - 0.5 * math.cos(2.0 * math.pi * wx)
            sx = x * cutoff
            if abs(sx) < 1e-8:
                sinc = 1.0
            else:
                sinc = math.sin(math.pi * sx) / (math.pi * sx)
            w = sinc * win
            acc += samples[j] * w
            wsum += w
        out.append(acc / wsum if abs(wsum) > 1e-8 else 0.0)
    return out


def apply_low_shelf(samples: Sequence[float], sample_rate: float, freq: float, gain_db: float) -> List[float]:
    """Boost low frequencies with a 1-pole low-pass parallel shelf (zero-dependency)."""
    if not samples or abs(gain_db) < 0.01:
        return list(samples)
    rc = 1.0 / (2.0 * math.pi * freq)
    dt = 1.0 / sample_rate
    alpha = dt / (rc + dt)
    boost = 10.0 ** (gain_db / 20.0) - 1.0
    lp = 0.0
    out: List[float] = []
    for x in samples:
        lp += alpha * (x - lp)
        out.append(x + boost * lp)
    return out


def soft_saturate(samples: Sequence[float], drive: float) -> List[float]:
    """Warm analog-style tanh saturation to increase perceived drum weight and RMS."""
    if drive <= 0.0:
        return list(samples)
    norm = math.tanh(drive)
    return [math.tanh(x * drive) / norm for x in samples]


# Per-slot mastering tuned for YM2608 PC-98 playback:
# (low_shelf_hz, low_shelf_db, drive, decay_tau_ms_or_None)
SLOT_MASTERING = {
    "bd":  (140.0, 12.0, 4.5, None),
    "sd":  (220.0, 6.0, 2.6, None),
    "top": (180.0, 0.0, 0.0, 220.0),
    "hh":  (300.0, 0.0, 0.0, None),
    "tom": (160.0, 6.5, 2.6, None),
    "rim": (260.0, 4.0, 2.4, None),
}


def prepare_slot_pcm(
    samples: Sequence[float],
    src_rate: int,
    slot: RhythmSlot,
    target_peak: int = 1980,
    extra_boost_db: float = 0.0,
    extra_drive: float = 0.0,
) -> List[int]:
    """Trim, resample, shape low-end body, saturate, fade out, and scale to signed 12-bit PCM."""
    trimmed = trim_leading_silence(samples)
    resampled = resample_sinc(trimmed, float(src_rate), slot.sample_rate, slot.num_samples)

    if not resampled:
        return [0] * slot.num_samples

    # Remove DC offset.
    mean = sum(resampled) / len(resampled)
    centered = [s - mean for s in resampled]

    # Pre-normalize before shelf/saturation.
    peak0 = max((abs(s) for s in centered), default=0.0)
    if peak0 > 1e-6:
        centered = [s / peak0 for s in centered]

    # Add punch/weight tailored per drum slot.
    shelf_hz, shelf_db, drive, decay_tau_ms = SLOT_MASTERING.get(slot.name, (180.0, 0.0, 0.0, None))
    shaped = apply_low_shelf(centered, slot.sample_rate, shelf_hz, shelf_db + extra_boost_db)
    peak1 = max((abs(s) for s in shaped), default=0.0)
    if peak1 > 1e-6:
        shaped = [s / peak1 for s in shaped]
    shaped = soft_saturate(shaped, max(0.0, drive + extra_drive))

    # Optional exponential decay shaping (e.g. tighten long cymbal tail).
    if decay_tau_ms is not None and decay_tau_ms > 0.0:
        tau_samples = slot.sample_rate * decay_tau_ms / 1000.0
        shaped = [s * math.exp(-i / tau_samples) for i, s in enumerate(shaped)]

    # Remove any tiny DC introduced by shaping.
    mean2 = sum(shaped) / len(shaped)
    shaped = [s - mean2 for s in shaped]

    # Peak normalize to target_peak inside signed 12-bit [-2048, +2047].
    peak = max((abs(s) for s in shaped), default=0.0)
    scale = (target_peak / peak) if peak > 1e-6 else 0.0

    # Gentle fade-out at tail to prevent end-of-slot clicks.
    fade_samples = min(slot.num_samples, max(8, int(round(slot.sample_rate * slot.fade_ms / 1000.0))))
    fade_start = slot.num_samples - fade_samples

    out: List[int] = []
    for i, s in enumerate(shaped):
        gain = 1.0
        if i >= fade_start:
            gain = max(0.0, (slot.num_samples - 1 - i) / max(1, fade_samples - 1))
        v = int(round(s * scale * gain))
        out.append(max(-2000, min(2000, v)))
    return out


def encode_adpcm_a(samples: Sequence[int]) -> bytes:
    """Encode signed 12-bit PCM samples into YM2608 ADPCM-A bytes (high nibble first)."""
    if len(samples) % 2 != 0:
        raise ValueError("ADPCM-A sample count must be even")

    acc = 0  # signed 12-bit accumulator in [-2048, 2047]
    step_idx = 0
    nibbles: List[int] = []

    for target in samples:
        step = STEPS[step_idx]
        best_nibble = 0
        best_err = None
        best_acc = acc
        for nib in range(16):
            mag = nib & 7
            delta = ((2 * mag + 1) * step) // 8
            if nib & 8:
                delta = -delta
            cand = acc + delta
            # Avoid 12-bit wraparound completely.
            if cand < -2048 or cand > 2047:
                continue
            err = abs(cand - target)
            if best_err is None or err < best_err:
                best_err = err
                best_nibble = nib
                best_acc = cand
        if best_err is None:
            # Fallback toward zero if every candidate overflows (should not occur).
            best_nibble = 8 if acc >= 0 else 0
            delta = ((1) * step) // 8
            if best_nibble & 8:
                delta = -delta
            best_acc = max(-2048, min(2047, acc + delta))
        acc = best_acc
        step_idx = max(0, min(48, step_idx + STEP_INC[best_nibble & 7]))
        nibbles.append(best_nibble)

    out = bytearray(len(nibbles) // 2)
    for i in range(0, len(nibbles), 2):
        out[i // 2] = ((nibbles[i] & 0xF) << 4) | (nibbles[i + 1] & 0xF)
    return bytes(out)


def decode_adpcm_a(data: bytes) -> List[int]:
    """Decode YM2608 ADPCM-A bytes using exact ymfm_adpcm.cpp math."""
    acc = 0  # unsigned 12-bit accumulator (wraps identically to hardware)
    step_idx = 0
    out: List[int] = []

    for byte in data:
        for nib in ((byte >> 4) & 0xF, byte & 0xF):
            delta = ((2 * (nib & 7) + 1) * STEPS[step_idx]) // 8
            if nib & 8:
                delta = -delta
            acc = (acc + delta) & 0xFFF
            step_idx = max(0, min(48, step_idx + STEP_INC[nib & 7]))
            signed = acc - 0x1000 if acc >= 0x800 else acc
            out.append(signed)
    return out


def build_rom(
    src_dir: Path,
    slots: Iterable[RhythmSlot] = SLOTS,
    bd_boost_db: float = 0.0,
    bd_drive: float = 0.0,
) -> bytes:
    """Build the complete 8,192-byte YM2608 ADPCM-A rhythm ROM."""
    rom = bytearray([0x08] * ROM_SIZE)
    for slot in slots:
        wav_path = src_dir / slot.filename
        samples, src_rate = read_wav_mono(wav_path)
        extra_boost = bd_boost_db if slot.name == "bd" else 0.0
        extra_drv = bd_drive if slot.name == "bd" else 0.0
        pcm = prepare_slot_pcm(samples, src_rate, slot, extra_boost_db=extra_boost, extra_drive=extra_drv)
        encoded = encode_adpcm_a(pcm)
        if len(encoded) != slot.num_bytes:
            raise AssertionError(f"{slot.name}: expected {slot.num_bytes} bytes, got {len(encoded)}")
        rom[slot.start:slot.end + 1] = encoded
    return bytes(rom)


def slot_stats(rom: bytes, slot: RhythmSlot) -> dict:
    """Return decode-back RMS, peak, and DC stats for one slot."""
    decoded = decode_adpcm_a(rom[slot.start:slot.end + 1])
    n = len(decoded)
    rms = math.sqrt(sum(s * s for s in decoded) / n) if n else 0.0
    peak = max((abs(s) for s in decoded), default=0)
    mean = sum(decoded) / n if n else 0.0
    return {"name": slot.name, "bytes": slot.num_bytes, "rms": rms, "peak": peak, "dc": mean}


def main(argv: Sequence[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    default_src = repo_root / "tools" / "rhythm_rom" / "tr808"
    default_out = repo_root / "dist" / "roms" / "ym2608_adpcm_rom.bin"

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", type=Path, default=default_src, help="Directory containing bd/sd/top/hh/tom/rim.wav")
    parser.add_argument("--out", type=Path, default=default_out, help="Output 8 KiB ROM path")
    parser.add_argument("--bd-boost-db", type=float, default=0.0, help="Extra low-shelf boost (dB) for BD slot")
    parser.add_argument("--bd-drive", type=float, default=0.0, help="Extra tanh saturation drive for BD slot")
    parser.add_argument("--verify", action="store_true", help="Print decode-back verification stats")
    args = parser.parse_args(argv)

    rom = build_rom(args.src, bd_boost_db=args.bd_boost_db, bd_drive=args.bd_drive)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(args.out.suffix + f".{os.getpid()}.tmp")
    tmp.write_bytes(rom)
    os.replace(tmp, args.out)

    print(f"Wrote {args.out} ({len(rom)} bytes)")
    if args.verify:
        for slot in SLOTS:
            st = slot_stats(rom, slot)
            print(
                f"  {st['name']:3s} 0x{slot.start:04X}-0x{slot.end:04X} ({st['bytes']:4d} B): "
                f"rms={st['rms']:6.1f} peak={st['peak']:4d} dc={st['dc']:+6.1f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
