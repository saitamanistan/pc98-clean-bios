#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for the BIOS harness's FD image loader and GDC status model."""

import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import bios_harness  # noqa: E402


def _raw_image(bps=1024, spt=8, heads=2, total=32, bpb_total=None):
    """A synthetic raw floppy: each sector is marked with its linear index."""
    img = bytearray(total * bps)
    for idx in range(total):
        off = idx * bps
        img[off:off + 4] = struct.pack("<I", idx)
    struct.pack_into("<H", img, 0x0B, bps)
    struct.pack_into("<H", img, 0x13,
                     total if bpb_total is None else bpb_total)
    img[0x18] = spt
    struct.pack_into("<H", img, 0x1A, heads)
    return bytes(img)


def _banks():
    return [bytes(32768) for _ in range(8)]


class RawFdLoaderTests(unittest.TestCase):
    def _load(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "disk.img")
            with open(path, "wb") as fh:
                fh.write(data)
            return bios_harness.load_raw_fd(path)

    def test_2hd_geometry_and_sector_order(self):
        media = self._load(_raw_image())
        self.assertEqual(media["n"], 3)  # 1024-byte sectors
        self.assertEqual(len(media["sectors"]), 32)
        for idx, key in ((0, (0, 0, 1)), (7, (0, 0, 8)),
                         (8, (0, 1, 1)), (15, (0, 1, 8)),
                         (16, (1, 0, 1)), (31, (1, 1, 8))):
            self.assertEqual(
                struct.unpack("<I", media["sectors"][key][:4])[0], idx,
                "sector %d mapped to %r" % (idx, key))

    def test_144m_geometry(self):
        media = self._load(_raw_image(bps=512, spt=18, total=37))
        self.assertEqual(media["n"], 2)  # 512-byte sectors
        self.assertEqual(len(media["sectors"]), 37)
        for idx, key in ((0, (0, 0, 1)), (17, (0, 0, 18)),
                         (18, (0, 1, 1)), (36, (1, 0, 1))):
            self.assertEqual(
                struct.unpack("<I", media["sectors"][key][:4])[0], idx)

    def test_total_sectors_zero_falls_back_to_file_length(self):
        media = self._load(_raw_image(bpb_total=0))
        self.assertEqual(len(media["sectors"]), 32)

    def test_unusable_bpb_is_rejected(self):
        data = bytearray(512)
        struct.pack_into("<H", data, 0x0B, 999)
        with self.assertRaises(ValueError):
            self._load(bytes(data))

    def test_too_short_image_is_rejected(self):
        with self.assertRaises(ValueError):
            self._load(b"\x00" * 100)


class A20WrapTests(unittest.TestCase):
    def _machine(self, ext_mib):
        return bios_harness.Machine(_banks(), ext_mib=ext_mib)

    def test_masked_gate_aliases_conventional_memory(self):
        m = self._machine(15)
        m.uc.mem_write(0x0000, b"\x11")
        m.uc.mem_write(0x100000, b"\x22")
        self.assertEqual(bytes(m.uc.mem_read(0x0000, 1)), b"\x22")
        self.assertEqual(bytes(m.uc.mem_read(0x100000, 1)), b"\x22")

    def test_open_gate_uses_real_extended_memory(self):
        m = self._machine(15)
        m.port_out(0xF6, 0x02)
        m.uc.mem_write(0x0000, b"\x33")
        m.uc.mem_write(0x100000, b"\x44")
        self.assertEqual(bytes(m.uc.mem_read(0x0000, 1)), b"\x33")
        self.assertEqual(bytes(m.uc.mem_read(0x100000, 1)), b"\x44")
        m.port_out(0xF6, 0x03)
        self.assertEqual(bytes(m.uc.mem_read(0x0000, 1)), b"\x33")
        m.uc.mem_write(0x100000, b"\x55")
        self.assertEqual(bytes(m.uc.mem_read(0x0000, 1)), b"\x55")
        m.port_out(0xF6, 0x02)
        self.assertEqual(bytes(m.uc.mem_read(0x100000, 1)), b"\x44")

    def test_cpu_read_above_one_mib_wraps_while_masked(self):
        m = self._machine(15)
        code = bytes([
            0xB8, 0xFF, 0xFF,       # mov ax, 0FFFFh
            0x8E, 0xD8,             # mov ds, ax
            0xA0, 0x10, 0x00,       # mov al, [0010h]  (linear 100000h)
            0x26, 0xA2, 0x00, 0x02, # mov es:[0200h], al
            0xF4,                   # hlt
        ])
        m.uc.mem_write(0x1000, code)
        m.uc.mem_write(0x0000, b"\x66")
        m.uc.emu_start(0x1000, 0x1000 + len(code) - 1)
        self.assertEqual(bytes(m.uc.mem_read(0x200, 1)), b"\x66")

    def test_no_extended_memory_removes_hole_pages_when_masking(self):
        m = self._machine(0)
        m.port_out(0xF6, 0x02)      # open: 100000h is a hole
        code = bytes([
            0xB8, 0xFF, 0xFF,       # mov ax, 0FFFFh
            0x8E, 0xD8,             # mov ds, ax
            0x8E, 0xC0,             # mov es, ax
            0xA0, 0x10, 0x00,       # mov al, [0010h]
            0x26, 0xA2, 0x00, 0x02, # mov es:[0200h], al
            0xF4,                   # hlt
        ])
        m.uc.mem_write(0x1000, code)
        m.uc.mem_write(0x0000, b"\x77")
        m.uc.emu_start(0x1000, 0x1000 + len(code) - 1)
        m.port_out(0xF6, 0x03)      # mask: hole page gives way
        m.uc.mem_write(0x100000, b"\x88")
        self.assertEqual(bytes(m.uc.mem_read(0x0000, 1)), b"\x88")


class BankLoaderTests(unittest.TestCase):
    def test_explicit_banks_directory_and_missing_bank(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(8):
                with open(os.path.join(tmp, "pc98bank%d.bin" % i), "wb") as fh:
                    fh.write(bytes([i]) * 32768)
            banks = bios_harness.load_banks(tmp)
            self.assertEqual(len(banks), 8)
            self.assertEqual(banks[3], bytes([3]) * 32768)

            os.remove(os.path.join(tmp, "pc98bank7.bin"))
            self.assertIsNone(bios_harness.load_banks(tmp))


class GdcStatusTests(unittest.TestCase):
    def test_status_is_static_by_default(self):
        machine = bios_harness.Machine(_banks())
        for port in (0x60, 0xA0):
            for _ in range(500):
                self.assertEqual(machine.port_in(port), 0x04)

    def test_vsync_toggles_after_the_period(self):
        machine = bios_harness.Machine(
            _banks(), gdc_vsync=True, gdc_vsync_period=4)
        self.assertEqual([machine.port_in(0x60) for _ in range(8)],
                         [0x04, 0x04, 0x04, 0x24,
                          0x24, 0x24, 0x24, 0x04])

    def test_vsync_phases_are_per_gdc(self):
        machine = bios_harness.Machine(
            _banks(), gdc_vsync=True, gdc_vsync_period=4)
        # One graphics read starts that counter only.
        self.assertEqual(machine.port_in(0xA0), 0x04)
        self.assertEqual([machine.port_in(0x60) for _ in range(4)],
                         [0x04, 0x04, 0x04, 0x24])
        # The graphics status still has three reads before its flip.
        self.assertEqual([machine.port_in(0xA0) for _ in range(3)],
                         [0x04, 0x04, 0x24])
        # FIFO data ports stay empty and do not advance a phase.
        self.assertEqual(machine.port_in(0x62), 0x00)
        self.assertEqual(machine.port_in(0xA2), 0x00)
        self.assertEqual(machine.port_in(0x60), 0x24)

    def test_period_zero_is_clamped_to_one(self):
        machine = bios_harness.Machine(
            _banks(), gdc_vsync=True, gdc_vsync_period=0)
        self.assertEqual(machine.port_in(0x60), 0x24)


if __name__ == "__main__":
    unittest.main()
