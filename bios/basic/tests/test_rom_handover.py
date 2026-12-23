#!/usr/bin/env python3
"""Regression tests for the disk-boot 1600:0000 handover path."""

import os
import struct
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))
import harness  # noqa: E402

# push ax; push ds; xor ax,ax; mov ds,ax; inc byte [7F00h]; pop ds; pop ax; retf
LOADER_1600 = "50 1E 31 C0 8E D8 FE 06 00 7F 1F 58 CB"


class DiskBootHandoverTests(unittest.TestCase):
    def test_resident_c6_handover_calls_1600_once(self):
        with open(harness.BANK, "rb") as bank_file:
            bank = bank_file.read()
        cfg = {
            "entry": 3,
            "resident": True,
            "resident_reserved": 0xFFFF,
            # The overlay's C6 load service calls 1600:0000, as the real
            # DISK-BASIC resident does when 0000:0500 bit 4 is set.
            "resident_calls_1600": True,
            "loader_1600": LOADER_1600,
            # 0060:0505h is the boot sector's SRV-type cell (1 = N88-BASIC),
            # not a ROM-side handover flag; the loader must run exactly once.
            "seg0": {"0500": 0x10, "0501": 1, "0B05": 1},
        }
        uc, _ = harness.run_cold(bank, harness.symbols(), cfg)
        self.assertEqual(bytes(uc.mem_read(0x7F00, 1)), b"\x01")
        self.assertEqual(bytes(uc.mem_read(0x0B05, 1)), b"\x01")

    def test_ext1200_module_registered_by_scan(self):
        # The extension module (disk-basic/ext1200.asm) lives inside
        # segment 1200 at offset 1000h, alongside the resident INT C6h
        # handler; the segment-1200 registration table (genuine form:
        # C6h and C7h in one table) must make the cold start's
        # scan_segment(0x1200) install IVT[C7h], and the module's M26X
        # gate signature must be visible at 1200:1008.
        ext1200 = os.path.join(ROOT, "disk-basic", "ext1200.bin")
        if not os.path.exists(ext1200):
            self.skipTest("disk-basic/ext1200.bin not built")
        with open(harness.BANK, "rb") as bank_file:
            bank = bank_file.read()
        cfg = {
            "entry": 3,
            "resident": True,
            "seg0": {"0500": 16, "0501": 1},
        }
        uc, _ = harness.run_cold(bank, harness.symbols(), cfg)
        off, seg = struct.unpack("<HH", uc.mem_read(0x31C, 4))
        self.assertEqual((off, seg), (0x101F, 0x1200))
        self.assertEqual(bytes(uc.mem_read(0x13008, 4)), b"M26X")

    def test_resident_start_ff_prompts_despite_program_area_data(self):
        with open(harness.BANK, "rb") as bank_file:
            bank = bank_file.read()
        cfg = {
            "entry": 3,
            "resident": True,
            "resident_reserved": 0xFFFF,
            # The real system disk's C6 start service returns FFh and the
            # loader leaves system data (not a tokenized program) at 1600h.
            "patches": [
                (0x12100 + 37, bytes([0xB0, 0xFF])),
                (0x16000, b"\x00BUNSET  SU \x00"),
            ],
            "keys": "\r",
            "seg0": {"0500": 0x50, "0501": 4, "0B05": 1},
        }
        _, output = harness.run_cold(bank, harness.symbols(), cfg)
        self.assertIn(b"How many files(0-15)?", output)
        self.assertNotIn(b"Syntax error", output)
        self.assertNotIn(b"20053", output)


if __name__ == "__main__":
    unittest.main()
