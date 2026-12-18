#!/usr/bin/env python3
"""Regression tests for the disk-boot 1600:0000 handover path."""

import os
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


if __name__ == "__main__":
    unittest.main()
