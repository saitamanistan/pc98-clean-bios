# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for the CC0 YM2608 ADPCM-A rhythm ROM builder."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_rhythm_rom as brr  # noqa: E402


class RhythmRomTests(unittest.TestCase):
    def test_slots_cover_exact_8kib_without_overlap(self):
        self.assertEqual(brr.ROM_SIZE, 8192)
        cursor = 0
        for slot in brr.SLOTS:
            self.assertEqual(slot.start, cursor, f"gap or overlap at {slot.name}")
            self.assertGreaterEqual(slot.end, slot.start)
            cursor = slot.end + 1
        self.assertEqual(cursor, brr.ROM_SIZE)

    def test_adpcm_a_roundtrip_tracks_sine_without_wrap(self):
        samples = [int(round(1200.0 * math.sin(2.0 * math.pi * i / 32.0))) for i in range(256)]
        encoded = brr.encode_adpcm_a(samples)
        self.assertEqual(len(encoded), 128)
        decoded = brr.decode_adpcm_a(encoded)
        self.assertEqual(len(decoded), 256)
        # Ensure strong correlation and low error.
        mse = sum((a - b) ** 2 for a, b in zip(samples, decoded)) / len(samples)
        rmse = math.sqrt(mse)
        self.assertLess(rmse, 180.0)
        # No large DC bias.
        self.assertLess(abs(sum(decoded) / len(decoded)), 80.0)

    def test_build_from_bundled_cc0_acoustic_samples(self):
        src = ROOT / "tools" / "rhythm_rom" / "acoustic"
        self.assertTrue((src / "LICENSE").is_file())
        rom = brr.build_rom(src)
        self.assertEqual(len(rom), 8192)
        for slot in brr.SLOTS:
            st = brr.slot_stats(rom, slot)
            self.assertGreater(st["rms"], 80.0, f"{slot.name} decoded RMS too low")
            self.assertGreater(st["peak"], 400, f"{slot.name} decoded peak too low")
            self.assertLess(abs(st["dc"]), 250.0, f"{slot.name} excessive DC offset")

    def test_build_from_bundled_cc0_tr808_samples(self):
        src = ROOT / "tools" / "rhythm_rom" / "tr808"
        self.assertTrue((src / "LICENSE").is_file())
        rom = brr.build_rom(src)
        self.assertEqual(len(rom), 8192)
        for slot in brr.SLOTS:
            st = brr.slot_stats(rom, slot)
            self.assertGreater(st["rms"], 80.0, f"{slot.name} decoded RMS too low")
            self.assertGreater(st["peak"], 400, f"{slot.name} decoded peak too low")
            self.assertLess(abs(st["dc"]), 250.0, f"{slot.name} excessive DC offset")


if __name__ == "__main__":
    unittest.main()
