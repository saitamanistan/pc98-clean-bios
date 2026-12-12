#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
r"""Interactive PC-98 BIOS and BASIC runner using Unicorn and SDL.

Boots the built bank set (the minimal BIOS + the in-tree
BASIC) on the Unicorn Engine and shows the machine in an SDL
window: the 80x25 text screen rendered from emulated text
RAM, and the graphics planes rendered under the four
organisations of the original model's 96 KB graphics VRAM.
Host keystrokes are delivered to the guest as PC-98 keyboard
make/break codes through a hardware-style IRQ1 frame, so the
BASIC prompt is fully usable: type `print 8/2`, get `4`.

This interactive tool is separate from the automated test
suite. Its machine model (bank window, port stubs, interrupt
dispatch) is a small standalone copy of the model the test
harness uses, kept here so the tool runs on its own.

Views (function keys, shown in the window title):

  F1  text 80x25
  F2  graphics 640x200 monochrome   (6 screens)
  F3  graphics 640x200 8-colour     (2 screens)
  F4  graphics 640x400 monochrome   (3 screens)
  F5  graphics 640x400 8-colour     (1 screen)
  F6/F7 (or PageUp/PageDown)  previous / next screen

Usage:

  uv run tools/pc98-basic/pc98_basic.py [--font PATH] [--banks DIR]
          [--view NAME] [--page N] [--scale N]
          [--script "wait:Ok;keys:print 8/2\r;shot:out.png"]

The font is the PC-98 CG image in the compact layout the
project's font work targets (ANK 8x16 at 0800h, JIS X 0208
16x16 at 1800h). It defaults to build/font/pc98font.bin;
override it with --font or $PC98FONT. The bank set defaults
to the repository's build/banks directory.

Script steps (separated by ';', '\;' is a literal semicolon):

  wait:TEXT    run until TEXT appears on the text screen
  keys:TEXT    type TEXT (\r = Enter, \t = Tab)
  view:NAME    switch the view (text, gfx200m, gfx200c,
               gfx400m, gfx400c)
  page:N       select the screen/page of the graphics view
  pattern      write a test card into the graphics planes,
               in the current view's organisation
  shot:PATH    save the current window content as a PNG
  sleep:SEC    let the guest run for SEC seconds
"""
import argparse
import ctypes
import json
import os
import socket
import struct
import sys
import time

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_PROT_ALL, \
    UC_HOOK_CODE, UC_HOOK_INSN, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UcError
from unicorn.x86_const import (
    UC_X86_INS_IN, UC_X86_INS_OUT,
    UC_X86_REG_CS, UC_X86_REG_IP, UC_X86_REG_SS, UC_X86_REG_SP,
    UC_X86_REG_EFLAGS,
)

TEXT_CHARS = 0xA0000
TEXT_ATTRS = 0xA2000
GFX_PLANES = (0xA8000, 0xB0000, 0xB8000)   # B, R, G

_HARNESS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "unicorn-harness", "bios"))
if _HARNESS_DIR not in sys.path:
    sys.path.insert(0, _HARNESS_DIR)
from pc98_gfx_hw import Pc98GfxDevice
PLANE_SIZE = 0x8000
COLS, ROWS = 80, 25


# ---------------------------------------------------------------- machine

class FDStub:
    """The 1 MB floppy interface with no media fitted: command
    level only (ports 90h MSR, 92h data, 94h status/control),
    enough for an FDD-less POST to probe and move on."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.cmd = None
        self.params = []
        self.need = 0
        self.data_out = bytearray()
        self.result = bytearray()

    def msr(self):
        return 0xD0 if (self.data_out or self.result) else 0x80

    def status(self):
        return 0x04 | 0x40          # no READY: no disk

    def write_data(self, byte):
        if self.cmd is None:
            self.cmd = byte
            self.params = []
            self.need = {0x03: 2, 0x07: 1, 0x0F: 2, 0x08: 0,
                         0x0A: 1, 0x4A: 1, 0x06: 8, 0x46: 8}.get(byte, 0)
            if byte == 0x08:        # SENSE INTERRUPT
                self.result = bytearray([0x20, 0x00])
                self.cmd = None
            elif self.need == 0:
                self.cmd = None
            return
        self.params.append(byte)
        if len(self.params) < self.need:
            return
        cmd, self.cmd = self.cmd, None
        if cmd in (0x0A, 0x4A, 0x06, 0x46):
            # READ ID / READ with no media: abnormal termination
            self.result = bytearray([0x40, 0x01, 0, 0, 0, 0, 0])

    def read_data(self):
        if self.data_out:
            return self.data_out.pop(0)
        if self.result:
            return self.result.pop(0)
        return 0xFF


class Machine:
    """1 MiB of RAM, the bank container in the E8000h window
    with the switchable F8000h window, and the port stubs the
    minimal BIOS touches.  Software interrupts are dispatched
    through the IVT by a hook (Unicorn raises UC_ERR_EXCEPTION
    for the int instruction itself); hardware IRQ1 for the
    keyboard is delivered by inject_irq1() between slices."""

    def __init__(self, banks, cmt_stream=b""):
        self.banks = banks
        self.uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc = self.uc
        uc.mem_map(0, 0x100000)
        # Extended-memory hole model: the ITF/POST probe walks past
        # 1 MiB, and an absent block is all any address in the hole
        # would read back as (the harness's _mem_invalid model), so
        # the probe terminates instead of aborting the slice on an
        # unmapped read.
        self.hole_pages = set()
        self._hole_buf = ctypes.create_string_buffer(0x1000)
        uc.hook_add(UC_HOOK_MEM_INVALID, self._mem_invalid)
        uc.mem_write(0xE8000, banks[5] + banks[6] + banks[7])
        self.window = 4
        uc.mem_write(0xF8000, banks[4])
        self.fdc = FDStub()
        self.kbd_rx = bytearray()
        self.serial_rx = bytearray()
        self.cmt_rx = bytearray(cmt_stream)
        self.serial_tx = bytearray()
        self.port_log = []
        self.errors = 0
        # CG window model (spec/bios/spec-18-14.md), the same
        # model as the BIOS core harness: the project font
        # image served through ports A1h/A3h/A5h/A9h with a
        # RAM gaiji store; the KCG mode is tracked from port
        # 68h writes.
        self.font = None
        font_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "dist", "font", "pc98font.bin")
        if os.path.exists(font_path):
            data = open(font_path, "rb").read()
            if len(data) == 0x46800:
                self.font = data
        self.cg_code = 0
        self.cg_line = 0
        self.cg_right = 0
        self.kcg_dot = 0
        self.gaiji = bytearray(2 * 0xC00)
        self.gfx = Pc98GfxDevice()
        self.gfx.attach(uc)
        uc.hook_add(UC_HOOK_INTR, self._intr_hook)
        uc.hook_add(UC_HOOK_INSN, self._in_hook, None, 1, 0,
                    UC_X86_INS_IN)
        uc.hook_add(UC_HOOK_INSN, self._out_hook, None, 1, 0,
                    UC_X86_INS_OUT)

    def _mem_invalid(self, uc, access, address, size, value, _):
        """Map a faulting extended-memory page onto one shared
        scratch page, so every hole address aliases (an absent
        block).  This is the BIOS harness's hole model; the
        standalone tool has no extended RAM of its own."""
        if not (0x100000 <= address < 0x10000000):
            return False
        page = address & ~0xFFF
        if page not in self.hole_pages:
            uc.mem_map_ptr(page, 0x1000, UC_PROT_ALL,
                           ctypes.addressof(self._hole_buf))
            self.hole_pages.add(page)
        return True

    # -- bank window ----
    def _set_window(self, bank):
        self.window = bank
        self.uc.mem_write(0xF8000, self.banks[bank])

    # -- ports ----
    def port_in(self, port):
        if port == 0x60:
            return 0x04             # text GDC status: FIFO empty
        if port == 0x62:
            return 0x00             # text GDC FIFO data: empty
        if port == 0x43:
            val = 0x85              # TXRDY | TXEMPTY | DSR
            if self.kbd_rx:
                val |= 0x02         # RXRDY
            return val
        if port == 0x32:
            return 0x01 | (0x02 if self.serial_rx else 0)
        if port == 0x30:
            return self.serial_rx.pop(0) if self.serial_rx else 0
        if port == 0x93:
            return 0x01 | (0x02 if self.cmt_rx else 0)
        if port == 0x91:
            return self.cmt_rx.pop(0) if self.cmt_rx else 0
        if port == 0x41:
            return self.kbd_rx.pop(0) if self.kbd_rx else 0
        if port == 0x90:
            return self.fdc.msr()
        if port == 0x92:
            return self.fdc.read_data()
        if port == 0x94:
            return self.fdc.status()
        if port == 0xBE:
            return 0xFC             # 1 MB interface selected
        if port == 0xA9:
            return self._cg_read()
        return 0xFF

    # -- CG window ------------------------------------------------
    def _cg_offset(self, row, cell):
        base = (row - 0x21) * 0xC00 + (cell - 0x20) * 32
        return base + (16 if self.cg_right else 0) + (self.cg_line & 0x0F)

    def _cg_read(self):
        if self.font is None:
            return 0xFF
        hi = (self.cg_code >> 8) & 0xFF   # JIS cell (ten)
        lo = self.cg_code & 0xFF          # JIS row (ku) - 20h
        if hi == 0:                       # ANK: the low byte is the code
            if self.kcg_dot:
                return self.font[0x800 + lo * 16 + (self.cg_line & 0x0F)]
            return self.font[lo * 8 + (self.cg_line & 0x07)]
        row = lo + 0x20
        if lo in (0x56, 0x57):            # gaiji rows 76h/77h: RAM store
            off = self._cg_offset(row, hi) - (0x76 - 0x21) * 0xC00
            return self.gaiji[off] if 0 <= off < len(self.gaiji) else 0
        if not (0x21 <= row <= 0x7C and 0x21 <= hi <= 0x7E):
            return 0
        if lo in (0x09, 0x0A, 0x0B):      # half-width rows 29h-2Bh
            if self.cg_right:
                return 0
            off = (row - 0x21) * 0xC00 + (hi - 0x20) * 32 \
                + (self.cg_line & 0x0F)
            return self.font[0x1800 + off]
        return self.font[0x1800 + self._cg_offset(row, hi)]

    def _cg_write(self, value):
        # The window accepts pattern writes for the gaiji area
        # only (code low byte 56h/57h, the hardware gate).
        if (self.cg_code & 0x7E) != 0x56:
            return
        hi = (self.cg_code >> 8) & 0xFF
        row = (self.cg_code & 0xFF) + 0x20
        off = self._cg_offset(row, hi) - (0x76 - 0x21) * 0xC00
        if 0 <= off < len(self.gaiji):
            self.gaiji[off] = value

    def port_out(self, port, value):
        self.port_log.append((port, value & 0xFF))
        if port == 0x68:
            if value in (0x0A, 0x0B):
                self.kcg_dot = value & 1
        elif port == 0xA1:
            self.cg_code = (value << 8) | (self.cg_code & 0xFF)
        elif port == 0xA3:
            self.cg_code = (self.cg_code & 0xFF00) | value
        elif port == 0xA5:
            self.cg_line = value & 0x1F
            self.cg_right = 0 if (value & 0x20) else 1
        elif port == 0xA9:
            self._cg_write(value)
        elif port == 0x43D:
            if value in (0x02, 0x12):
                self._set_window(7)
            elif value in (0x00, 0x10, 0x18):
                self._set_window(4)
        elif port == 0x43F:
            if (value & 0xF0) == 0xE0:
                self._set_window((value >> 1) & 7)
        elif port == 0x92:
            self.fdc.write_data(value)
        elif port == 0x94:
            if not (value & 0x80):
                self.fdc.reset()
        elif port == 0x30:
            self.serial_tx.append(value & 0xFF)
        self.gfx.handle_port_out(port, value)

    def _in_hook(self, uc, port, size, _ud):
        val = self.port_in(port)
        return val & (0xFF if size == 1 else 0xFFFF)

    def _out_hook(self, uc, port, size, value, _ud):
        self.port_out(port, value & (0xFF if size == 1 else 0xFFFF))

    # -- interrupt dispatch ----
    def _push_frame(self, ret_ip=None):
        uc = self.uc
        ss = uc.reg_read(UC_X86_REG_SS)
        sp = uc.reg_read(UC_X86_REG_SP)

        def push(v):
            nonlocal sp
            sp = (sp - 2) & 0xFFFF
            uc.mem_write(ss * 16 + sp, struct.pack("<H", v & 0xFFFF))

        push(uc.reg_read(UC_X86_REG_EFLAGS))
        push(uc.reg_read(UC_X86_REG_CS))
        push(uc.reg_read(UC_X86_REG_IP) if ret_ip is None else ret_ip)
        uc.reg_write(UC_X86_REG_SP, sp)
        uc.reg_write(UC_X86_REG_EFLAGS,
                     uc.reg_read(UC_X86_REG_EFLAGS) & ~0x300)

    def _intr_hook(self, uc, intno, _ud):
        # IP in the hook is already the return address.
        self._push_frame()
        off, seg = struct.unpack("<HH", uc.mem_read(4 * intno, 4))
        uc.reg_write(UC_X86_REG_CS, seg)
        uc.reg_write(UC_X86_REG_IP, off)

    def inject_irq1(self):
        """Deliver one pending keyboard byte as IRQ1: push the
        interrupt frame on the guest stack and enter the
        IVT[09h] handler, as the PIC would.  Only when the
        handler is installed and the guest has IF set."""
        uc = self.uc
        if not self.kbd_rx:
            return False
        if not (uc.reg_read(UC_X86_REG_EFLAGS) & 0x200):
            return False
        off, seg = struct.unpack("<HH", uc.mem_read(4 * 0x09, 4))
        if (seg, off) == (0, 0):
            return False
        self._push_frame()
        uc.reg_write(UC_X86_REG_CS, seg)
        uc.reg_write(UC_X86_REG_IP, off)
        return True

    # -- execution ----
    def start(self):
        """First slice, from the reset vector."""
        self.uc.reg_write(UC_X86_REG_CS, 0xF800)
        self.uc.reg_write(UC_X86_REG_IP, 0x7FF0)
        self._slice(20_000_000)

    def _slice(self, count):
        uc = self.uc
        cs = uc.reg_read(UC_X86_REG_CS)
        ip = uc.reg_read(UC_X86_REG_IP)
        try:
            uc.emu_start(cs * 16 + ip, 0, count=count)
        except UcError as exc:
            self.errors += 1
            if self.errors <= 3:
                print("pc98-basic: guest exception %r at %04x:%04x"
                      % (exc, cs, ip), file=sys.stderr)

    def run_slice(self, count=60000):
        self._slice(count)

    # -- memory views for the renderers ----
    def text_region(self):
        return bytes(self.uc.mem_read(TEXT_CHARS, 0x4000))

    def plane(self, idx):
        return self.gfx.plane_bytes(idx)

    def write_plane(self, idx, offset, data):
        self.gfx.write_plane(idx, offset, data)

    def screen_text(self):
        raw = self.text_region()
        lines = []
        for row in range(ROWS):
            chars = []
            for col in range(COLS):
                lo = raw[(row * COLS + col) * 2]
                chars.append(chr(lo) if 0x20 <= lo < 0x7F else " ")
            lines.append("".join(chars))
        return "\n".join(lines)


def load_banks(banks_dir):
    banks = []
    for b in range(8):
        path = os.path.join(banks_dir, "pc98bank%d.bin" % b)
        with open(path, "rb") as f:
            data = f.read()
        if len(data) != 32768:
            raise SystemExit("%s: %d bytes, want 32768"
                             % (path, len(data)))
        banks.append(data)
    return banks


class _CUnicornAdapter:
    """Adapter running either clean or genuine ROM on libunicorn_pc98.so."""

    def __init__(self, rom_kind, banks_dir=None, genuine_dir=None):
        import ctypes
        from pathlib import Path
        ud_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "unicorn-harness", "diff")
        )
        if ud_dir not in sys.path:
            sys.path.insert(0, ud_dir)
        import run_unicorn_diff as ud

        self._ctypes = ctypes
        gdir = Path(genuine_dir).resolve() if genuine_dir else Path(
            os.path.join(repo_root(), "np21w-0.86-rev107beta9_genuine_rom", "bin")
        )
        self._gr = ud.load_genuine_mod(gdir)
        self._lib = self._gr.lib()
        if rom_kind == "genuine":
            self._r = self._gr.GenuineRun()
        else:
            self._r = ud.CleanRun(self._gr, Path(banks_dir).resolve())
        self.kbd_rx = bytearray()
        self.errors = 0

    def start(self):
        self._r.boot()

    def run_slice(self, budget=60000):
        self._lib.gr_slice(self._r._sess, budget)

    def inject_irq1(self):
        if self.kbd_rx:
            data = bytes(self.kbd_rx)
            self.kbd_rx.clear()
            self._lib.gr_type_makes(self._r._sess, data, len(data), 4)

    def text_region(self):
        return self._r.mem_read(TEXT_CHARS, 0x4000)

    def plane(self, idx):
        buf = self._ctypes.create_string_buffer(PLANE_SIZE)
        n = self._lib.gr_read_gvram(self._r._sess, idx, buf, PLANE_SIZE)
        return buf.raw[:n]

    def write_plane(self, idx, offset, data):
        self._r.mem_write(GFX_PLANES[idx] + offset, data)

    def screen_text(self):
        return self._r.screen_text()

    def close(self):
        self._r.close()


# ---------------------------------------------------------------- keyboard

# The BIOS translation tables (src/bios/keyboard.c): unshifted and
# shifted ASCII per PC-98 make code, 00h-34h. The tool sends
# make/break codes; the BIOS interrupt handler translates.
KEYMAP_LO = [
    "\x1b", '1', '2', '3', '4', '5', '6', '7',
    '8', '9', '0', '-', '^', '\\', "\x08", "\x09",
    'q', 'w', 'e', 'r', 't', 'y', 'u', 'i',
    'o', 'p', '@', '[', "\r", 'a', 's', 'd',
    'f', 'g', 'h', 'j', 'k', 'l', ';', ':',
    ']', 'z', 'x', 'c', 'v', 'b', 'n', 'm',
    ',', '.', '/', '\\', ' ',
]
KEYMAP_HI = [
    "\x1b", '!', '"', '#', '$', '%', '&', "'",
    '(', ')', '', '=', '~', '|', "\x08", "\x09",
    'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I',
    'O', 'P', '`', '{', "\r", 'A', 'S', 'D',
    'F', 'G', 'H', 'J', 'K', 'L', '+', '*',
    '}', 'Z', 'X', 'C', 'V', 'B', 'N', 'M',
    '<', '>', '?', '_', ' ',
]
MAKE_SHIFT = 0x70
MAKE_CTRL = 0x74


def key_bytes(ch):
    """Make/break byte sequence delivering one character,
    synthesising SHIFT around the key when the shifted table
    holds the character."""
    for tab, shift in ((KEYMAP_LO, False), (KEYMAP_HI, True)):
        for make, val in enumerate(tab):
            if val and val == ch:
                seq = [MAKE_SHIFT] if shift else []
                seq += [make, make | 0x80]
                if shift:
                    seq.append(MAKE_SHIFT | 0x80)
                return seq
    return []


def ctrl_bytes(ch):
    """CTRL+letter: the BIOS handler folds it to the control
    code when CTRL is held."""
    low = ch.lower()
    for make, val in enumerate(KEYMAP_LO):
        if val == low:
            return [MAKE_CTRL, make, make | 0x80, MAKE_CTRL | 0x80]
    return []


# ---------------------------------------------------------------- font

class Font:
    """The compact CG image: ANK 8x8 at 0000h, ANK 8x16 at
    0800h, JIS X 0208 16x16 at 1800h (96 slots per row,
    3072 bytes per row)."""

    def __init__(self, data):
        if len(data) != 0x46800:
            print("pc98-basic: warning: font is %d bytes, "
                  "the compact layout is 288768" % len(data),
                  file=sys.stderr)
        self.data = data

    def ank_rows(self, code):
        off = 0x800 + (code & 0xFF) * 16
        return self.data[off:off + 16]

    def kanji_rows(self, word):
        """32 bytes (16 rows of 2) for a text-RAM kanji code
        word, or None when the code is outside JIS X 0208.

        In the file the glyph sits at
        1800h + (ku - 21h) * 0C00h + (ten - 20h) * 32 and is
        stored as the left half (16 rows of 1 byte) followed
        by the right half; the bytes returned here are
        interleaved into display rows (left, right) per row.
        """
        ku = (word >> 8) & 0x7F
        ten = word & 0x7F
        if not (0x21 <= ku <= 0x7E and 0x21 <= ten <= 0x7E):
            return None
        off = 0x1800 + (ku - 0x21) * 0xC00 + (ten - 0x20) * 32
        if off + 32 > len(self.data):
            return None
        raw = self.data[off:off + 32]
        rows = bytearray(32)
        for r in range(16):
            rows[2 * r] = raw[r]            # left half, row r
            rows[2 * r + 1] = raw[16 + r]   # right half, row r
        return bytes(rows)


# ---------------------------------------------------------------- views

VIEWS = {
    "text":    ("TEXT 80x25", 1),
    "gfx200m": ("GFX 640x200 monochrome", 6),
    "gfx200c": ("GFX 640x200 8-colour", 2),
    "gfx400m": ("GFX 640x400 monochrome", 3),
    "gfx400c": ("GFX 640x400 8-colour", 1),
}

GFX_PALETTE = [(r * 255, g * 255, b * 255)
               for r, g, b in ((0, 0, 0), (0, 0, 1), (1, 0, 0),
                               (1, 0, 1), (0, 1, 0), (0, 1, 1),
                               (1, 1, 0), (1, 1, 1))]
# colour index = B + 2*R + 4*G (plane order A8000/B0000/B8000)


def gfx_geometry(view):
    """(lines, colour, screens) for a graphics view name."""
    if view == "gfx200m":
        return 200, False, 6
    if view == "gfx200c":
        return 200, True, 2
    if view == "gfx400m":
        return 400, False, 3
    if view == "gfx400c":
        return 400, True, 1
    raise ValueError(view)


def gfx_source(view, page):
    """Where a screen lives: list of (plane index, offset)
    in display order B, R, G for colour; one entry for mono."""
    lines, colour, _ = gfx_geometry(view)
    if colour:
        off = page * 16000 if lines == 200 else 0
        return [(0, off), (1, off), (2, off)]
    if lines == 200:
        return [(page // 2, (page % 2) * 16000)]
    return [(page, 0)]


# ---------------------------------------------------------------- render

class Renderer:
    """Renders the emulated screens into a 640x400 surface
    (the caller scales it to the window).  Text glyphs are
    cached per (code, colours, decorations); the graphics
    view is composed with numpy from the plane bytes."""

    def __init__(self, pygame, font):
        self.pg = pygame
        self.font = font
        self.surface = pygame.Surface((640, 400))
        self._glyphs = {}
        self._last_key = None

    # -- text ----
    def _glyph(self, kind, code, fg, bg, underline):
        key = (kind, code, fg, bg, underline)
        surf = self._glyphs.get(key)
        if surf is not None:
            return surf
        import numpy as np
        if kind == "ank":
            rows = self.font.ank_rows(code)
            bits = np.zeros((16, 8), dtype=np.uint8)
            for r, byte in enumerate(rows):
                for i in range(8):
                    bits[r, i] = (byte >> (7 - i)) & 1
            w = 8
        else:
            rows = self.font.kanji_rows(code)
            bits = np.zeros((16, 16), dtype=np.uint8)
            if rows is not None:
                for r in range(16):
                    pair = (rows[2 * r] << 8) | rows[2 * r + 1]
                    for i in range(16):
                        bits[r, i] = (pair >> (15 - i)) & 1
            w = 16
        if underline:
            bits[15, :] = 1
        rgb = np.empty((bits.shape[1], bits.shape[0], 3), dtype=np.uint8)
        rgb[:] = bg
        rgb[bits.T == 1] = fg
        surf = self.pg.surfarray.make_surface(rgb)
        self._glyphs[key] = surf
        return surf

    def render_text(self, region):
        pg = self.pg
        self.surface.fill((0, 0, 0))
        kanji2nd = False
        for row in range(ROWS):
            for col in range(COLS):
                i = row * COLS + col
                word = region[i * 2] | (region[i * 2 + 1] << 8)
                attr = region[0x2000 + i * 2]
                if kanji2nd:
                    kanji2nd = False
                    continue
                idx = (attr >> 5) & 7
                if idx == 0:
                    fg = (255, 255, 255)    # the fork's colour 8
                else:
                    fg = ((255 if idx & 2 else 0),
                          (255 if idx & 4 else 0),
                          (255 if idx & 1 else 0))
                bg = (0, 0, 0)
                if attr & 0x04:             # RV: reverse video
                    fg, bg = bg, fg
                x, y = col * 8, row * 16
                if not (attr & 0x01):       # ST clear: blank cell
                    self.surface.fill(bg, (x, y, 8, 16))
                    continue
                ul = bool(attr & 0x08)      # UL: underline
                if word & 0xFF00:
                    lo = word & 0xFF
                    surf = self._glyph("kanji", word, fg, bg, ul)
                    self.surface.blit(surf, (x, y))
                    if lo < 0x09 or lo >= 0x0C:
                        kanji2nd = True    # the pair's right half
                else:
                    surf = self._glyph("ank", word & 0xFF, fg, bg, ul)
                    self.surface.blit(surf, (x, y))
        return self.surface

    # -- graphics ----
    def render_gfx(self, machine, view, page):
        import numpy as np
        lines, colour, _ = gfx_geometry(view)
        src = gfx_source(view, page)
        planes = []
        for plane_idx, off in src:
            raw = machine.plane(plane_idx)[off:off + lines * 80]
            arr = np.frombuffer(raw, dtype=np.uint8).reshape(lines, 80)
            planes.append(np.unpackbits(arr, axis=1))
        if colour:
            idx = (planes[0] + 2 * planes[1] + 4 * planes[2])
            pal = np.array(GFX_PALETTE, dtype=np.uint8)
            img = pal[idx]                       # (lines, 640, 3)
        else:
            img = np.repeat((planes[0] * 255).astype(np.uint8)[:, :, None],
                            3, axis=2)
        if lines == 200:
            img = np.repeat(img, 2, axis=0)      # line doubling
        self.surface = self.pg.surfarray.make_surface(
            np.ascontiguousarray(img.transpose(1, 0, 2)))
        return self.surface


def gfx_region_bytes(machine, view, page):
    """The plane bytes a graphics view reads (for change
    detection)."""
    lines, _, _ = gfx_geometry(view)
    out = []
    for plane_idx, off in gfx_source(view, page):
        out.append(machine.plane(plane_idx)[off:off + lines * 80])
    return b"".join(out)


def write_test_pattern(machine, view, page):
    """A test card in the current view's organisation: colour
    bands over the top half, diagonal stripes and a border
    over the bottom half (a checkerboard in monochrome)."""
    import numpy as np
    lines, colour, _ = gfx_geometry(view)
    xs = np.arange(640)[None, :]
    ys = np.arange(lines)[:, None]
    idx = np.zeros((lines, 640), dtype=np.uint8)
    top = ys < lines // 2
    if colour:
        idx = np.where(top, (xs // 80) % 8, idx)
        idx = np.where(~top & (((xs + ys) % 48) < 4), 7, idx)
    else:
        checker = ((xs // 16) + (ys // 16)) % 2
        idx = np.where(top, checker, idx)
        idx = np.where(~top & (((xs + ys) % 48) < 4), 1, idx)
    border = (xs == 0) | (xs == 639) | (ys == 0) | (ys == lines - 1)
    idx = np.where(border, 7 if colour else 1, idx)
    if colour:
        for plane_idx, bit in ((0, 1), (1, 2), (2, 4)):
            packed = np.packbits(((idx & bit) != 0).astype(np.uint8),
                                   axis=1)
            off = gfx_source(view, page)[plane_idx][1]
            machine.write_plane(plane_idx, off,
                                packed.tobytes())
    else:
        plane_idx, off = gfx_source(view, page)[0]
        packed = np.packbits((idx != 0).astype(np.uint8), axis=1)
        machine.write_plane(plane_idx, off, packed.tobytes())


# ---------------------------------------------------------------- script

def parse_script(text):
    """Split on ';' ('\\;' is a literal semicolon) into steps."""
    steps, cur, i = [], [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text) and text[i + 1] == ";":
            cur.append(";")
            i += 2
        elif ch == ";":
            steps.append("".join(cur))
            cur = []
            i += 1
        else:
            cur.append(ch)
            i += 1
    steps.append("".join(cur))
    return [s.strip() for s in steps if s.strip()]


def unescape_keys(text):
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "r" or nxt == "n":
                out.append("\r")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


class Script:
    """The --script step engine, driven from the main loop so
    the guest keeps running while a wait is pending."""

    def __init__(self, steps, wait_timeout):
        self.steps = steps
        self.pos = 0
        self.wait_timeout = wait_timeout
        self.deadline = None
        self.failed = None

    def done(self):
        return self.pos >= len(self.steps)

    def current(self):
        return self.steps[self.pos] if not self.done() else None

    def advance(self):
        self.pos += 1
        self.deadline = None

    def begin_wait(self, now):
        if self.deadline is None:
            self.deadline = now + self.wait_timeout

    def expired(self, now):
        return self.deadline is not None and now > self.deadline


# ---------------------------------------------------------------- main

def repo_root():
    return os.path.abspath(os.path.join(os.path.dirname(__file__),
                                        "..", ".."))


def main():
    ap = argparse.ArgumentParser(
        description="Interactive PC-98 BIOS and BASIC runner")
    ap.add_argument("--banks", default=None,
                    help="bank set directory (default: dist/banks "
                         "of this repository)")
    ap.add_argument("--rom", choices=("clean", "genuine"), default=None,
                    help="ROM set to boot: clean (default) or genuine")
    ap.add_argument("--genuine-dir", default=None,
                    help="directory containing genuine bios.rom/itf.rom "
                         "(implies --rom genuine)")
    ap.add_argument("--font", default=None,
                    help="PC-98 CG font image (default: dist/font/pc98font.bin; or $PC98FONT)")
    ap.add_argument("--view", default="text", choices=list(VIEWS),
                    help="initial view (default: text)")
    ap.add_argument("--page", type=int, default=0,
                    help="initial graphics screen/page")
    ap.add_argument("--scale", type=int, default=2,
                    help="window scale (default: 2)")
    ap.add_argument("--script", default=None,
                    help="semicolon-separated steps: wait:/keys:/"
                         "view:/page:/pattern/shot:/sleep:")
    ap.add_argument("--screenshot", default=None,
                    help="save a PNG after the script completes")
    ap.add_argument("--wait-timeout", type=float, default=30.0,
                    help="per-step wait timeout in seconds")
    ap.add_argument("--control-socket", default=None,
                    help="accept JSON line submissions from a local UI")
    ap.add_argument("--headless", action=argparse.BooleanOptionalAction,
                    default=False,
                    help="run without opening a window (uses SDL dummy video driver)")
    args = ap.parse_args()

    rom_kind = args.rom or ("genuine" if args.genuine_dir else "clean")
    genuine_dir = (args.genuine_dir or os.environ.get("PC98_GENUINE_DIR")
                   or os.path.join(repo_root(), "np21w-0.86-rev107beta9_genuine_rom", "bin"))
    banks_dir = args.banks or os.path.join(repo_root(), "build", "banks")
    default_font = (os.path.join(genuine_dir, "font.rom")
                    if rom_kind == "genuine"
                    else os.path.join(repo_root(), "dist", "font", "pc98font.bin"))
    font_path = args.font or os.environ.get("PC98FONT") or default_font
    if not font_path:
        ap.error("no font: run 'make -C font', pass --font, or set PC98FONT")
    try:
        if rom_kind == "clean":
            banks = load_banks(banks_dir)
        with open(font_path, "rb") as f:
            font = Font(f.read())
    except OSError as exc:
        print("pc98-basic: %s" % exc, file=sys.stderr)
        return 1

    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    else:
        os.environ.setdefault("SDL_VIDEO_X11_NETWM_BYPASS_COMPOSITOR", "1")
    import pygame
    pygame.init()
    scale = max(1, args.scale)
    window = pygame.display.set_mode((640 * scale, 400 * scale))
    renderer = Renderer(pygame, font)
    if rom_kind == "genuine":
        machine = _CUnicornAdapter("genuine", genuine_dir=genuine_dir)
    else:
        machine = _CUnicornAdapter("clean", banks_dir=banks_dir, genuine_dir=genuine_dir)
    machine.start()

    view = args.view
    page = max(0, min(args.page, VIEWS[view][1] - 1))
    type_queue = bytearray()
    control_sock = None
    control_buffer = bytearray()
    if args.control_socket:
        control_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        control_sock.connect(args.control_socket)
        control_sock.setblocking(False)
    script = None
    if args.script is not None:
        script = Script(parse_script(args.script), args.wait_timeout)

    def set_caption():
        label, screens = VIEWS[view]
        if view == "text":
            text = "PC-98 BASIC - %s" % label
        else:
            text = "PC-98 BASIC - %s, screen %d/%d" \
                   % (label, page + 1, screens)
        pygame.display.set_caption(text)

    def present():
        if view == "text":
            surf = renderer.render_text(machine.text_region())
        else:
            surf = renderer.render_gfx(machine, view, page)
        if scale != 1:
            surf = pygame.transform.scale(surf,
                                          (640 * scale, 400 * scale))
        window.blit(surf, (0, 0))
        pygame.display.flip()
        return surf

    set_caption()
    last_frame = None
    present()
    rc = 0
    running = True
    sleep_until = 0.0
    try:
        while running:
            now = time.time()
            # Optional GTK front-end control channel. Each submit becomes
            # ordinary guest keyboard input, including the Enter key.
            if control_sock is not None:
                try:
                    incoming = control_sock.recv(4096)
                    if not incoming:
                        control_sock.close()
                        control_sock = None
                    else:
                        control_buffer.extend(incoming)
                except BlockingIOError:
                    pass
                except OSError:
                    control_sock.close()
                    control_sock = None
                while b"\n" in control_buffer:
                    raw, _, tail = control_buffer.partition(b"\n")
                    control_buffer[:] = tail
                    try:
                        message = json.loads(raw.decode("utf-8"))
                        line = message.get("text", "")
                        if message.get("op") == "submit" and \
                                isinstance(line, str) and len(line) <= 128 and \
                                all(" " <= ch <= "~" for ch in line):
                            for ch in line:
                                type_queue += bytes(key_bytes(ch))
                            type_queue += bytes(key_bytes("\r"))
                    except (UnicodeDecodeError, ValueError, AttributeError):
                        pass
            # ---- host key events ----
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    key = event.key
                    if key in (pygame.K_F1, pygame.K_F2, pygame.K_F3,
                               pygame.K_F4, pygame.K_F5):
                        view = ["text", "gfx200m", "gfx200c",
                                "gfx400m", "gfx400c"][key - pygame.K_F1]
                        page = max(0, min(page, VIEWS[view][1] - 1))
                        set_caption()
                        last_frame = None
                    elif key in (pygame.K_F6, pygame.K_PAGEUP):
                        page = max(0, page - 1)
                        set_caption()
                        last_frame = None
                    elif key in (pygame.K_F7, pygame.K_PAGEDOWN):
                        page = min(VIEWS[view][1] - 1, page + 1)
                        set_caption()
                        last_frame = None
                    elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        type_queue += bytes(key_bytes("\r"))
                    elif key == pygame.K_BACKSPACE:
                        type_queue += bytes(key_bytes("\x08"))
                    elif key == pygame.K_TAB:
                        type_queue += bytes(key_bytes("\t"))
                    elif key == pygame.K_ESCAPE:
                        type_queue += bytes(key_bytes("\x1b"))
                    elif (event.mod & pygame.KMOD_CTRL) and \
                            event.unicode and \
                            "\x01" <= event.unicode <= "\x1a":
                        type_queue += bytes(ctrl_bytes(
                            chr(ord(event.unicode) + 0x60)))
                    elif event.unicode and \
                            " " <= event.unicode <= "~":
                        type_queue += bytes(key_bytes(event.unicode))
            # ---- script engine ----
            if script is not None and not script.done():
                step = script.current()
                kind, _, arg = step.partition(":")
                if kind == "wait":
                    script.begin_wait(now)
                    if arg in machine.screen_text():
                        print("script: wait %r ok" % arg)
                        script.advance()
                    elif script.expired(now):
                        print("script: wait %r timed out" % arg,
                              file=sys.stderr)
                        script.failed = step
                        rc = 1
                        running = False
                elif kind == "keys":
                    for ch in unescape_keys(arg):
                        type_queue += bytes(key_bytes(ch))
                    print("script: typed %r" % arg)
                    script.advance()
                elif kind == "view" and arg in VIEWS:
                    view = arg
                    page = max(0, min(page, VIEWS[view][1] - 1))
                    set_caption()
                    last_frame = None
                    script.advance()
                elif kind == "page":
                    page = max(0, min(int(arg), VIEWS[view][1] - 1))
                    set_caption()
                    last_frame = None
                    script.advance()
                elif kind == "pattern":
                    write_test_pattern(machine, view, page)
                    print("script: test pattern written (%s)" % view)
                    last_frame = None
                    script.advance()
                elif kind == "shot":
                    surf = present()
                    pygame.image.save(surf, arg)
                    print("script: screenshot saved to %s" % arg)
                    script.advance()
                elif kind == "sleep":
                    if script.deadline is None:
                        script.deadline = now + float(arg)
                    elif now >= script.deadline:
                        script.advance()
                else:
                    print("script: unknown step %r" % step,
                          file=sys.stderr)
                    script.failed = step
                    rc = 1
                    running = False
            elif script is not None and script.done():
                if args.screenshot:
                    surf = present()
                    pygame.image.save(surf, args.screenshot)
                    print("screenshot saved to %s" % args.screenshot)
                    args.screenshot = None
                running = False
            # ---- key delivery: host queue -> 8251 -> IRQ1 ----
            if type_queue and not machine.kbd_rx:
                machine.kbd_rx += type_queue[:16]
                del type_queue[:16]
            delivered = 0
            while machine.kbd_rx and delivered < 32:
                if machine.inject_irq1():
                    delivered += 1
                    machine.run_slice(4000)
                else:
                    break
            # ---- guest slice ----
            machine.run_slice(60000)
            # ---- redraw on change ----
            if view == "text":
                frame = machine.text_region()
            else:
                frame = gfx_region_bytes(machine, view, page)
            if frame != last_frame:
                last_frame = frame
                present()
            time.sleep(0.004)
    except KeyboardInterrupt:
        pass
    finally:
        pygame.quit()
    if machine.errors:
        print("pc98-basic: %d guest exception(s)" % machine.errors,
              file=sys.stderr)
        if script is not None:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
