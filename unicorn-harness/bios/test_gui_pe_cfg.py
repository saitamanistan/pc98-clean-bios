#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for clear_cfg_flag.clear_guard_cfg (PE GUARD_CF patching)."""

import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GUI_DIR = os.path.join(os.path.dirname(HERE), "gui")
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)
import clear_cfg_flag  # noqa: E402


def make_pe(path, dll_characteristics, magic=0x20B):
    """Write a minimal MZ + PE header with the given DllCharacteristics."""
    pe_off = 0x80
    buf = bytearray(pe_off + 4 + 20 + 0x70)
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, pe_off)
    buf[pe_off:pe_off + 4] = b"PE\0\0"
    opt = pe_off + 4 + 20
    struct.pack_into("<H", buf, opt, magic)
    struct.pack_into("<H", buf, opt + clear_cfg_flag.DLL_CHARACTERISTICS_OFFSET,
                     dll_characteristics)
    with open(path, "wb") as f:
        f.write(buf)
    return opt + clear_cfg_flag.DLL_CHARACTERISTICS_OFFSET


class ClearCfgFlagTests(unittest.TestCase):
    def test_clears_only_guard_cf(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "app.exe")
            off = make_pe(path, 0xC160)  # HIGH_ENTROPY_VA|GUARD_CF|NX|DYNAMIC_BASE...
            self.assertTrue(clear_cfg_flag.clear_guard_cfg(path))
            with open(path, "rb") as f:
                data = f.read()
            self.assertEqual(struct.unpack_from("<H", data, off)[0], 0x8160)
            self.assertEqual(data[:2], b"MZ")
            # Second run is a no-op.
            self.assertFalse(clear_cfg_flag.clear_guard_cfg(path))
            with open(path, "rb") as f:
                self.assertEqual(f.read(), data)

    def test_pe32_and_no_cfg(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "app32.exe")
            off = make_pe(path, 0x0140, magic=0x10B)
            self.assertFalse(clear_cfg_flag.clear_guard_cfg(path))
            with open(path, "rb") as f:
                data = f.read()
            self.assertEqual(struct.unpack_from("<H", data, off)[0], 0x0140)

    def test_rejects_non_pe(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "junk.bin")
            with open(path, "wb") as f:
                f.write(b"not a pe" * 4)
            with self.assertRaises(ValueError):
                clear_cfg_flag.clear_guard_cfg(path)


if __name__ == "__main__":
    unittest.main()
