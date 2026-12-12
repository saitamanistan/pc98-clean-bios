#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for the shared PC-98 GRCG and graphic GDC Unicorn device.

Every model test runs against every available backend: the pure-Python
reference model and, when libpc98_gfx_hw.so can be built, the C fast
path that runs the IN/OUT and VRAM hooks inside Unicorn.
"""

import os
import sys
import unittest

from unicorn import UC_ARCH_X86, UC_MODE_16, Uc
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_IP

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from pc98_gfx_hw import (  # noqa: E402
    PLANE_BASES, Pc98GfxDevice, available_backends)


def _pixel(planes, x, y):
    off = y * 80 + (x >> 3)
    mask = 0x80 >> (x & 7)
    c = 0
    for p in range(4):
        if planes[p][off] & mask:
            c |= 1 << p
    return c


class Pc98GfxHwTests(unittest.TestCase):
    def _make_uc(self, backend):
        uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc.mem_map(0, 0x100000)
        gfx = Pc98GfxDevice(backend=backend)
        gfx.attach(uc, attach_io=True)
        return uc, gfx

    def _run(self, uc, code, entry=0x1000):
        uc.mem_write(entry, code)
        uc.emu_start(entry, entry + len(code) - 1)

    def test_backend_selection(self):
        self.assertIn("python", available_backends())
        for backend in available_backends():
            with self.subTest(backend=backend):
                gfx = Pc98GfxDevice(backend=backend)
                self.assertEqual(gfx.backend, backend)

    def test_grcg_rmw_and_tdw(self):
        for backend in available_backends():
            with self.subTest(backend=backend):
                uc, gfx = self._make_uc(backend)
                # Write 1 byte to A8000h with GRCG RMW colour=5 (B+G, E masked)
                # x=2 (mask 0x20) at y=0
                code = bytes([
                    0xB0, 0xC8,       # mov al, 0C8h (RMW, mask E)
                    0xE6, 0x7C,       # out 7Ch, al
                    0xB0, 0xFF,       # mov al, 0FFh (B)
                    0xE6, 0x7E,       # out 7Eh, al
                    0xB0, 0x00,       # mov al, 00h (R)
                    0xE6, 0x7E,       # out 7Eh, al
                    0xB0, 0xFF,       # mov al, 0FFh (G)
                    0xE6, 0x7E,       # out 7Eh, al
                    0xB0, 0x00,       # mov al, 00h (E)
                    0xE6, 0x7E,       # out 7Eh, al
                    0xB8, 0x00, 0xA8, # mov ax, 0A800h
                    0x8E, 0xD8,       # mov ds, ax
                    0xC6, 0x06, 0x00, 0x00, 0x20,  # mov byte ptr [0], 20h
                    0xB0, 0x00,       # mov al, 0
                    0xE6, 0x7C,       # out 7Ch, al
                    0xF4,             # hlt
                ])
                self._run(uc, code)
                planes = [gfx.plane_bytes(p) for p in range(4)]
                self.assertEqual(_pixel(planes, 2, 0), 5)
                self.assertEqual(_pixel(planes, 0, 0), 0)

    def test_gdc_line_and_circle_via_grcg(self):
        for backend in available_backends():
            with self.subTest(backend=backend):
                uc, gfx = self._make_uc(backend)
                # Set GRCG RMW colour 7 (B+R+G)
                gfx.handle_port_out(0x7C, 0xC8)
                for v in (0xFF, 0xFF, 0xFF, 0x00):
                    gfx.handle_port_out(0x7E, v)
                # CSRW (0,0) -> EAD=0x4000, dAD=0
                gfx.handle_port_out(0xA2, 0x49)
                for v in (0x00, 0x40, 0x00):
                    gfx.handle_port_out(0xA0, v)
                # FIGS line (0,0)-(10,10): dir=1, DC=10, D=10, D2=0, D1=20
                gfx.handle_port_out(0xA2, 0x4C)
                for v in (0x09, 10, 0, 10, 0, 0, 0, 20, 0):
                    gfx.handle_port_out(0xA0, v)
                gfx.handle_port_out(0xA2, 0x6C)

                planes = [gfx.plane_bytes(p) for p in range(4)]
                self.assertEqual(_pixel(planes, 0, 0), 7)
                self.assertEqual(_pixel(planes, 5, 5), 7)
                self.assertEqual(_pixel(planes, 10, 10), 7)
                self.assertEqual(_pixel(planes, 5, 6), 0)

                # Bank separation: draw on bank 1 while displaying bank 0
                gfx.handle_port_out(0xA6, 1)
                gfx.handle_port_out(0xA2, 0x49)
                for v in (0x00, 0x40, 0x00):
                    gfx.handle_port_out(0xA0, v)
                gfx.handle_port_out(0xA2, 0x4C)
                for v in (0x0A, 4, 0, 0xFC, 0x3F, 0xF8, 0x3F, 0, 0):
                    gfx.handle_port_out(0xA0, v)
                gfx.handle_port_out(0xA2, 0x6C)

                self.assertEqual(
                    _pixel([gfx.plane_bytes(p, bank=0) for p in range(4)],
                           1, 0), 0)
                self.assertEqual(
                    _pixel([gfx.plane_bytes(p, bank=1) for p in range(4)],
                           1, 0), 7)

    def test_status_ports(self):
        for backend in available_backends():
            with self.subTest(backend=backend):
                uc, gfx = self._make_uc(backend)
                self.assertEqual(gfx.handle_port_in(0x60), 0x04)
                self.assertEqual(gfx.handle_port_in(0xA0), 0x04)
                self.assertEqual(gfx.handle_port_in(0x62), 0x00)
                self.assertEqual(gfx.handle_port_in(0xA2), 0x00)
                self.assertIsNone(gfx.handle_port_in(0x1234))

                code = bytes([
                    0xE4, 0x60,             # in al, 60h
                    0xA2, 0x00, 0x05,       # mov [0500h], al
                    0xE4, 0xA2,             # in al, A2h
                    0xA2, 0x01, 0x05,       # mov [0501h], al
                    0xF4,                   # hlt
                ])
                self._run(uc, code)
                self.assertEqual(uc.mem_read(0x500, 1), b"\x04")
                self.assertEqual(uc.mem_read(0x501, 1), b"\x00")

    def test_grcg_arm_disarm_and_guest_sync(self):
        for backend in available_backends():
            with self.subTest(backend=backend):
                uc, gfx = self._make_uc(backend)
                # GRCG off: guest writes are the plane contents.
                uc.mem_write(PLANE_BASES[0], b"\x81")
                self.assertEqual(gfx.plane_bytes(0)[:1], b"\x81")

                # Enabling GRCG snapshots the live planes, then tile
                # writes land in the CPU's view too (write hook).
                gfx.handle_port_out(0x7C, 0x88)   # TDW, only B and G
                for v in (0xFF, 0x00, 0xFF, 0x00):
                    gfx.handle_port_out(0x7E, v)
                self._run(uc, bytes([
                    0xB8, 0x00, 0xA8,       # mov ax, 0A800h
                    0x8E, 0xD8,             # mov ds, ax
                    0xC6, 0x06, 0x01, 0x00, 0x5A,  # mov byte [1], 5Ah
                    0xA0, 0x01, 0x00,       # mov al, ds:[0001h]
                    0x26, 0xA2, 0x00, 0x06, # mov es:[0600h], al
                    0xF4,                   # hlt
                ]))
                planes = [gfx.plane_bytes(p) for p in range(4)]
                self.assertEqual(_pixel(planes, 8, 0), 5)
                # The read hook feeds the modelled planes back to the CPU.
                self.assertEqual(uc.mem_read(0x600, 1), b"\xFF")
                self.assertEqual(uc.mem_read(PLANE_BASES[0] + 1, 1), b"\xFF")
                self.assertEqual(uc.mem_read(PLANE_BASES[1] + 1, 1), b"\x00")
                self.assertEqual(uc.mem_read(PLANE_BASES[2] + 1, 1), b"\xFF")
                self.assertEqual(uc.mem_read(PLANE_BASES[3] + 1, 1), b"\x00")

                # Disabling GRCG syncs the modelled planes back.
                gfx.handle_port_out(0x7C, 0x00)
                self.assertEqual(uc.mem_read(PLANE_BASES[1] + 1, 1), b"\x00")
                self.assertEqual(uc.mem_read(PLANE_BASES[2] + 1, 1), b"\xFF")
                uc.mem_write(PLANE_BASES[2] + 1, b"\x23")
                self.assertEqual(gfx.plane_bytes(2)[1:2], b"\x23")

    def test_write_plane(self):
        for backend in available_backends():
            with self.subTest(backend=backend):
                gfx = Pc98GfxDevice(backend=backend)
                gfx.write_plane(1, 0x10, b"\xAA\x55")
                self.assertEqual(gfx.plane_bytes(1)[0x10:0x12], b"\xAA\x55")
                gfx.handle_port_out(0xA6, 1)
                gfx.write_plane(1, 0x20, b"\x0F", bank=1)
                self.assertEqual(gfx.plane_bytes(1, bank=1)[0x20:0x21],
                                 b"\x0F")
                self.assertEqual(gfx.plane_bytes(1)[0x20:0x21], b"\x00")

    def test_c_and_python_parity(self):
        backends = available_backends()
        if "c" not in backends or "python" not in backends:
            self.skipTest("C backend not available")
        results = {}
        for backend in ("python", "c"):
            uc, gfx = self._make_uc(backend)
            gfx.handle_port_out(0x7C, 0xC8)
            for v in (0xFF, 0x11, 0x22, 0x00):
                gfx.handle_port_out(0x7E, v)
            # CSRW + FIGS line across a byte boundary
            gfx.handle_port_out(0xA2, 0x49)
            for v in (0x08, 0x40, 0x00):
                gfx.handle_port_out(0xA0, v)
            gfx.handle_port_out(0xA2, 0x4C)
            for v in (0x09, 40, 0, 40, 0, 0, 0, 80, 0):
                gfx.handle_port_out(0xA0, v)
            gfx.handle_port_out(0xA2, 0x6C)
            gfx.handle_port_out(0xA6, 1)
            gfx.handle_port_out(0xA4, 1)
            results[backend] = [gfx.plane_bytes(p) for p in range(4)]
        for p in range(4):
            self.assertEqual(results["c"][p], results["python"][p],
                             "plane %d differs" % p)


if __name__ == "__main__":
    unittest.main()
