#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for the shared PC-98 GRCG and graphic GDC Unicorn device."""

import os
import sys
import unittest

from unicorn import UC_ARCH_X86, UC_MODE_16, Uc
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_IP

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from pc98_gfx_hw import PLANE_BASES, Pc98GfxDevice  # noqa: E402


def _pixel(planes, x, y):
    off = y * 80 + (x >> 3)
    mask = 0x80 >> (x & 7)
    c = 0
    for p in range(4):
        if planes[p][off] & mask:
            c |= 1 << p
    return c


class Pc98GfxHwTests(unittest.TestCase):
    def _make_uc(self):
        uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc.mem_map(0, 0x100000)
        gfx = Pc98GfxDevice()
        gfx.attach(uc, attach_io=True)
        return uc, gfx

    def test_grcg_rmw_and_tdw(self):
        uc, gfx = self._make_uc()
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
        uc.mem_write(0x1000, code)
        uc.emu_start(0x1000, 0x1000 + len(code) - 1)
        planes = [gfx.plane_bytes(p) for p in range(4)]
        self.assertEqual(_pixel(planes, 2, 0), 5)
        self.assertEqual(_pixel(planes, 0, 0), 0)

    def test_gdc_line_and_circle_via_grcg(self):
        uc, gfx = self._make_uc()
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

        self.assertEqual(_pixel([gfx.plane_bytes(p, bank=0) for p in range(4)], 1, 0), 0)
        self.assertEqual(_pixel([gfx.plane_bytes(p, bank=1) for p in range(4)], 1, 0), 7)


if __name__ == "__main__":
    unittest.main()
