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

    def test_non_bpb_2hd_hdm_falls_back_by_size(self):
        bps, spt, heads, cyls = 1024, 8, 2, 77
        total = cyls * heads * spt
        img = bytearray(total * bps)
        for idx in range(total):
            struct.pack_into("<I", img, idx * bps, idx + 0x1000)
        # Non-DOS proprietary IPL header (like ARTDINK 2HD) with invalid BPB
        img[0:20] = b"\xEB\x4E\x90ARTDINK 2HD\x00\x00\x80\x00\x0A\x04"
        media = self._load(bytes(img))
        self.assertEqual(media["n"], 3)
        self.assertEqual(len(media["sectors"]), total)
        self.assertEqual(media["sectors"][(0, 0, 1)][:14],
                         b"\xEB\x4E\x90ARTDINK 2HD")
        self.assertEqual(
            struct.unpack("<I", media["sectors"][(76, 1, 8)][:4])[0],
            total - 1 + 0x1000)

    def test_too_short_image_is_rejected(self):
        with self.assertRaises(ValueError):
            self._load(b"\x00" * 100)


class ContainerFdLoaderTests(unittest.TestCase):
    def _load_into_machine(self, suffix, data):
        m = bios_harness.Machine(_banks())
        if not hasattr(m, "load_fd_file"):
            self.skipTest("C core backend required")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "disk" + suffix)
            with open(path, "wb") as fh:
                fh.write(data)
            m.load_fd_file(path)
        return m

    def test_fdi_loader(self):
        bps, spt, heads, cyls = 1024, 4, 2, 2
        hdr = bytearray(4096)
        struct.pack_into("<IIIIII", hdr, 0x08, 4096, cyls * heads * spt * bps,
                         bps, spt, heads, cyls)
        body = bytearray(cyls * heads * spt * bps)
        for idx in range(cyls * heads * spt):
            struct.pack_into("<I", body, idx * bps, idx + 0x100)
        m = self._load_into_machine(".fdi", bytes(hdr + body))
        secs = m.fdc.media["sectors"]
        self.assertEqual(struct.unpack("<I", secs[(0, 0, 1)][:4])[0], 0x100)
        self.assertEqual(struct.unpack("<I", secs[(0, 1, 4)][:4])[0], 0x107)
        self.assertEqual(struct.unpack("<I", secs[(1, 1, 4)][:4])[0], 0x10F)

    def test_d88_mixed_sector_sizes(self):
        hdr = bytearray(0x2B0)
        t0_off = 0x2B0
        t0 = bytearray()
        for r, tag in ((1, 0xAA01), (2, 0xAA02)):
            sh = bytearray(16)
            sh[0], sh[1], sh[2], sh[3] = 0, 0, r, 0  # 128 bytes (N=0)
            struct.pack_into("<H", sh, 4, 2)
            struct.pack_into("<H", sh, 14, 128)
            sec = bytearray(128)
            struct.pack_into("<I", sec, 0, tag)
            t0 += sh + sec
        t1_off = t0_off + len(t0)
        sh1 = bytearray(16)
        sh1[0], sh1[1], sh1[2], sh1[3] = 0, 1, 1, 3  # 1024 bytes (N=3)
        struct.pack_into("<H", sh1, 4, 1)
        struct.pack_into("<H", sh1, 14, 1024)
        sec1 = bytearray(1024)
        struct.pack_into("<I", sec1, 0, 0xBB01)
        t1 = sh1 + sec1
        img = hdr + t0 + t1
        struct.pack_into("<I", img, 0x1C, len(img))
        struct.pack_into("<I", img, 0x20, t0_off)
        struct.pack_into("<I", img, 0x24, t1_off)
        m = self._load_into_machine(".d88", bytes(img))
        secs = m.fdc.media["sectors"]
        self.assertEqual(len(secs[(0, 0, 1)]), 128)
        self.assertEqual(struct.unpack("<I", secs[(0, 0, 2)][:4])[0], 0xAA02)
        self.assertEqual(len(secs[(0, 1, 1)]), 1024)
        self.assertEqual(struct.unpack("<I", secs[(0, 1, 1)][:4])[0], 0xBB01)

    def test_nfd_r0_loader(self):
        hdr_size = 0x120 + 3 * 16
        hdr = bytearray(hdr_size)
        hdr[0:15] = b"T98FDDIMAGE.R0\x00"
        struct.pack_into("<I", hdr, 0x110, hdr_size)
        hdr[0x120:0x124] = bytes([0, 0, 1, 2])      # 512B
        hdr[0x130:0x134] = bytes([0xFF, 0, 0, 0])   # unused slot
        hdr[0x140:0x144] = bytes([1, 1, 3, 3])      # 1024B
        s0 = bytearray(512)
        s1 = bytearray(1024)
        struct.pack_into("<I", s0, 0, 0xC001)
        struct.pack_into("<I", s1, 0, 0xC002)
        m = self._load_into_machine(".nfd", bytes(hdr + s0 + s1))
        secs = m.fdc.media["sectors"]
        self.assertEqual(len(secs[(0, 0, 1)]), 512)
        self.assertEqual(struct.unpack("<I", secs[(0, 0, 1)][:4])[0], 0xC001)
        self.assertEqual(len(secs[(1, 1, 3)]), 1024)
        self.assertEqual(struct.unpack("<I", secs[(1, 1, 3)][:4])[0], 0xC002)

    def test_nfd_r1_loader(self):
        hdr_size = 0x120 + 164 * 4
        hdr = bytearray(hdr_size)
        hdr[0:15] = b"T98FDDIMAGE.R1\x00"
        struct.pack_into("<I", hdr, 0x110, hdr_size)
        toff = hdr_size
        struct.pack_into("<I", hdr, 0x120, toff)
        thdr = bytearray(16 + 2 * 16)  # 1 sector + 1 diag
        struct.pack_into("<HH", thdr, 0, 1, 1)
        thdr[16:20] = bytes([2, 0, 5, 2])  # 512B
        s0 = bytearray(512)
        struct.pack_into("<I", s0, 0, 0xD005)
        m = self._load_into_machine(".nfd", bytes(hdr + thdr + s0))
        secs = m.fdc.media["sectors"]
        self.assertEqual(len(secs[(2, 0, 5)]), 512)
        self.assertEqual(struct.unpack("<I", secs[(2, 0, 5)][:4])[0], 0xD005)

    def test_invalid_containers_rejected(self):
        for suffix in (".fdi", ".d88", ".nfd"):
            with self.assertRaises(ValueError):
                self._load_into_machine(suffix, b"\x00" * 64)


class TimerIrqTests(unittest.TestCase):
    def _machine(self):
        return bios_harness.Machine(
            _banks(), timer_irq=True, timer_cpu_hz=2_457_600)

    def _handler(self, m, eoi=True):
        code = bytearray([
            0x50,                   # push ax
            0xFF, 0x06, 0x00, 0x03, # inc word [0300h]
        ])
        if eoi:
            code += bytes([
                0xB0, 0x20,         # mov al, 20h
                0xE6, 0x00,         # out 00h, al
            ])
        code += bytes([0x58, 0xCF])  # pop ax; iret
        m.uc.mem_write(0x1000, bytes(code))
        m.uc.mem_write(0x20, struct.pack("<HH", 0x1000, 0x0000))

    def _arm(self, m, divisor=0x10, mask=0xFE):
        m.port_out(0x77, 0x36)
        m.port_out(0x71, divisor & 0xFF)
        m.port_out(0x71, (divisor >> 8) & 0xFF)
        m.port_out(0x02, mask)

    def _loop(self, m, budget=0x1000):
        m.uc.reg_write(bios_harness.UC_X86_REG_SS, 0)
        m.uc.reg_write(bios_harness.UC_X86_REG_SP, 0x8000)
        m.uc.mem_write(0x2000, bytes([0xFB, 0xEB, 0xFE]))  # sti; jmp $
        m.run(0, 0x2000, budget=budget)

    def test_irq0_ticks_and_eoi(self):
        m = self._machine()
        self._handler(m)
        self._arm(m)
        self._loop(m)
        self.assertGreater(m.timer_ticks, 0)
        self.assertGreater(
            struct.unpack("<H", m.uc.mem_read(0x300, 2))[0], 0)

    def test_masked_irq0_stays_pending(self):
        m = self._machine()
        self._handler(m)
        self._arm(m, mask=0xFF)
        self._loop(m)
        self.assertEqual(m.timer_ticks, 0)
        self.assertTrue(m.irq0_pending)

    def test_missing_eoi_blocks_further_ticks(self):
        m = self._machine()
        self._handler(m, eoi=False)
        self._arm(m)
        self._loop(m)
        self.assertEqual(m.timer_ticks, 1)
        self.assertTrue(m.irq0_in_service)

    def test_pit_divisor_programming(self):
        m = self._machine()
        self._arm(m, divisor=0x6000)
        self.assertEqual(m.pit_divisor, 0x6000)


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


class DmacCacheInvalidationTests(unittest.TestCase):
    def test_dev_write_invalidates_unicorn_tb_cache(self):
        from unicorn import UC_ARCH_X86, UC_HOOK_INTR, UC_MODE_16, Uc
        from unicorn.x86_const import UC_X86_REG_AX

        uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc.mem_map(0x0000, 0x10000)
        uc.hook_add(UC_HOOK_INTR, lambda u, intno, ud: u.emu_stop())

        prog1 = bytes([0xB8, 0x11, 0x11, 0xCD, 0x20])  # mov ax, 0x1111; int 20h
        prog2 = bytes([0xB8, 0x22, 0x22, 0xCD, 0x20])  # mov ax, 0x2222; int 20h

        uc.mem_write(0x0900, prog1)
        uc.emu_start(0x0900, 0x0910)
        self.assertEqual(uc.reg_read(UC_X86_REG_AX), 0x1111)

        dmac = bios_harness.DMAC(uc)
        ch = dmac.chan[2]
        ch.page = 0
        ch.base_addr = 0x0900
        ch.base_count = len(prog2) - 1
        ch.now_count = 0
        ch.mode = 0x04  # single transfer, increment, device -> memory write
        dmac.mask = 0x00

        moved = dmac.dev_write(2, prog2)
        self.assertEqual(moved, len(prog2))
        self.assertEqual(bytes(uc.mem_read(0x0900, len(prog2))), prog2)

        uc.emu_start(0x0900, 0x0910)
        self.assertEqual(uc.reg_read(UC_X86_REG_AX), 0x2222)


if __name__ == "__main__":
    unittest.main()
