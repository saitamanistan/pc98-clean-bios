#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the INT C4h ROM callback dispatcher through the cold boot path.

The test installs a synthetic resident INT C6h handler at 1200:0100.  During
the normal cold-boot resident probe, that handler invokes INT C4h with a
chosen DI command, records the returned register/FAC state, and jumps to the
harness halt address so no other boot output interferes with the assertions.
"""

import importlib.util
import os
import struct
import sys
import unittest
from fractions import Fraction

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))

import harness  # noqa: E402


def _load_tokenizer():
    path = os.path.join(ROOT, "bios", "basic", "tools", "tokenize.py")
    spec = importlib.util.spec_from_file_location("basic_c4_test_tokenize", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TOK = _load_tokenizer()
SYMS = harness.symbols()
BANK = open(harness.BANK, "rb").read()

SEG = 0x0060
RESULT_OFF = 0x1800
STATE_OFF = 0x1C00
STATE_LEN = 0x320            # 1400h..1720h: FAC/work area + C4 string scratch
WORK_OFF = 0x1F20
WORK_LEN = 0x60              # 06A0h..0700h
SLOT_SIZE = 0x40

RESULT_PHYS = SEG * 16 + RESULT_OFF
STATE_PHYS = SEG * 16 + STATE_OFF
WORK_PHYS = SEG * 16 + WORK_OFF


def _dw(value):
    return struct.pack("<H", value & 0xFFFF)


def _line_bytes(text):
    """Tokenize one source fragment and append the NUL token."""
    return TOK.tokenize_line(text) + b"\x00"


def _mbf32(value):
    if not isinstance(value, Fraction):
        value = Fraction(str(value))
    data = bytearray(TOK.mbf_pack(abs(value), False))
    if value < 0 and any(data):
        data[2] |= 0x80
    return bytes(data)


class C4Asm:
    """Tiny 16-bit code emitter for the synthetic INT C6h handler."""

    REG = {"ax": 0, "cx": 1, "dx": 2, "bx": 3,
           "sp": 4, "bp": 5, "si": 6, "di": 7}
    MOV_IMM = {"ax": 0xB8, "cx": 0xB9, "dx": 0xBA, "bx": 0xBB,
               "sp": 0xBC, "bp": 0xBD, "si": 0xBE, "di": 0xBF}

    def __init__(self):
        self.code = bytearray()
        self.slot = 0
        # DS = ES = 0060h, DF = 0
        self.code += b"\xB8\x60\x00\x8E\xD8\x8E\xC0\xFC"

    def raw(self, data):
        self.code += data

    def mov(self, reg, value):
        self.code.append(self.MOV_IMM[reg])
        self.code += _dw(value)

    def mov_byte_mem(self, addr, value):
        self.code += b"\xC6\x06" + _dw(addr) + bytes([value & 0xFF])

    def mov_word_mem(self, addr, value):
        self.code += b"\xC7\x06" + _dw(addr) + _dw(value)

    def mov_ax_mem(self, addr):
        self.code += b"\xA1" + _dw(addr)

    def store_reg(self, reg, addr):
        if reg == "ax":
            self.code += b"\xA3" + _dw(addr)
        elif reg == "bx":
            self.code += b"\x89\x1E" + _dw(addr)
        elif reg == "cx":
            self.code += b"\x89\x0E" + _dw(addr)
        elif reg == "dx":
            self.code += b"\x89\x16" + _dw(addr)
        elif reg == "si":
            self.code += b"\x89\x36" + _dw(addr)
        elif reg == "di":
            self.code += b"\x89\x3E" + _dw(addr)
        elif reg == "bp":
            self.code += b"\x89\x2E" + _dw(addr)
        else:
            raise ValueError(reg)

    def set_fac_single(self, base, value):
        data = _mbf32(value)
        self.mov_byte_mem(base, 4)
        self.mov_byte_mem(base + 1, 0x80 if data[2] & 0x80 else 0)
        self.mov_word_mem(base + 6, struct.unpack_from("<H", data, 0)[0])
        self.mov_word_mem(base + 8, struct.unpack_from("<H", data, 2)[0])

    def set_fac_int(self, base, value):
        self.mov_byte_mem(base, 2)
        self.mov_byte_mem(base + 1, 0)
        self.mov_word_mem(base + 6, value & 0xFFFF)
        self.mov_word_mem(base + 8, 0)

    def capture(self):
        slot = self.slot
        self.slot += 1
        base = RESULT_OFF + slot * SLOT_SIZE
        for i, reg in enumerate(("ax", "bx", "cx", "dx", "si", "di", "bp")):
            self.store_reg(reg, base + i * 2)
        # pushf; pop ax; store FLAGS
        self.raw(b"\x9C\x58")
        self.store_reg("ax", base + 0x0E)
        # Useful work-area words.
        for off, addr in ((0x10, 0x06EA), (0x12, 0x06B4),
                          (0x14, 0x1536), (0x16, 0x1538)):
            self.mov_ax_mem(addr)
            self.store_reg("ax", base + off)
        # Copy the 20-byte FAC1/FAC window (1414h..1427h).
        self.raw(b"\xFC")
        self.mov("si", 0x1414)
        self.mov("di", base + 0x20)
        self.mov("cx", 0x14)
        self.raw(b"\xF3\xA4")
        return slot

    def call_c4(self, fn, ax=None, bx=None, cx=None, dx=None, si=None,
                text=None):
        if text is not None:
            self.mov_word_mem(0x06EA, text)
        if ax is not None:
            self.mov("ax", ax)
        if bx is not None:
            self.mov("bx", bx)
        if cx is not None:
            self.mov("cx", cx)
        if dx is not None:
            self.mov("dx", dx)
        if si is not None:
            self.mov("si", si)
        self.mov("di", fn)
        self.raw(b"\xCD\xC4")           # int 0C4h
        return self.capture()

    def finish(self):
        # Snapshot work/FAC state for assertions after the harness stops.
        self.raw(b"\xFC")
        self.mov("si", 0x1400)
        self.mov("di", STATE_OFF)
        self.mov("cx", STATE_LEN)
        self.raw(b"\xF3\xA4")
        self.mov("si", 0x06A0)
        self.mov("di", WORK_OFF)
        self.mov("cx", WORK_LEN)
        self.raw(b"\xF3\xA4")
        # Jump to the harness's halt address; run_cold stops there.
        self.raw(b"\xEA" + _dw(SYMS["mdl_halt"]) + _dw(0x9000))
        return bytes(self.code)


def run_handler(asm, patches=(), keys=None):
    cfg = {
        "entry": 3,
        "resident": True,
        "seg0": {"0500": 16, "0501": 1},
        "patches": [(0x12100, asm.finish())] + list(patches),
    }
    if keys is not None:
        cfg["keys"] = keys
    return harness.run_cold(BANK, SYMS, cfg)


def slot_record(uc, slot):
    base = RESULT_PHYS + slot * SLOT_SIZE
    raw = bytes(uc.mem_read(base, SLOT_SIZE))
    regs = {}
    for i, name in enumerate(("ax", "bx", "cx", "dx", "si", "di", "bp")):
        regs[name] = struct.unpack_from("<H", raw, i * 2)[0]
    regs["flags"] = struct.unpack_from("<H", raw, 0x0E)[0]
    regs["6ea"] = struct.unpack_from("<H", raw, 0x10)[0]
    regs["6b4"] = struct.unpack_from("<H", raw, 0x12)[0]
    regs["1536"] = struct.unpack_from("<H", raw, 0x14)[0]
    regs["1538"] = struct.unpack_from("<H", raw, 0x16)[0]
    regs["fac_type"] = raw[0x20]
    regs["fac_sign"] = raw[0x21]
    regs["fac_value"] = raw[0x26:0x2A]
    regs["fac_int"] = struct.unpack_from("<H", raw, 0x26)[0]
    return regs


def state_bytes(uc, start, size):
    return bytes(uc.mem_read(STATE_PHYS + start - 0x1400, size))


def work_bytes(uc, start, size):
    return bytes(uc.mem_read(WORK_PHYS + start - 0x06A0, size))


def state_word(uc, addr):
    return struct.unpack("<H", state_bytes(uc, addr, 2))[0]


class C4Tests(unittest.TestCase):
    def test_ivt_installed(self):
        asm = C4Asm()
        uc, out = run_handler(asm)
        off, seg = struct.unpack("<HH", uc.mem_read(0x310, 4))
        self.assertEqual(seg, 0x9000)
        self.assertNotEqual(off, 0)
        self.assertEqual(out, b"")

    def test_error_vectors_and_output(self):
        asm = C4Asm()
        asm.call_c4(0x00, ax=2)
        asm.call_c4(0x04, ax=2)
        asm.call_c4(0x01)
        asm.call_c4(0x26)
        asm.call_c4(0x02)
        asm.call_c4(0x28)
        asm.call_c4(0x03)
        asm.call_c4(0x27)
        asm.call_c4(0x0A)
        asm.call_c4(0x0B)
        uc, out = run_handler(asm)
        self.assertEqual(
            bytes(out),
            b"Syntax error\n" * 4 +
            b"Illegal function call\n" * 2 +
            b"Type mismatch\n" * 2 +
            b"OV\n0/\n",
        )

    def test_expression_cint_and_string_descriptor(self):
        t_float = _line_bytes("42.6")
        t_sum = _line_bytes("12+30")
        t_str = _line_bytes('"ABC"')
        blob = bytearray(0x100 + len(t_float) + len(t_sum) + len(t_str) + 8)
        off_float = 0x100
        blob[off_float:off_float + len(t_float)] = t_float
        off_sum = off_float + len(t_float) + 4
        blob[off_sum:off_sum + len(t_sum)] = t_sum
        off_str = off_sum + len(t_sum) + 4
        blob[off_str:off_str + len(t_str)] = t_str

        asm = C4Asm()
        s_eval = asm.call_c4(0x0E, text=off_float)
        s_cint = asm.call_c4(0x0C)
        s_sum = asm.call_c4(0x0E, text=off_sum)
        s_str = asm.call_c4(0x0E, text=off_str)
        s_copy = asm.call_c4(0x0F)
        uc, out = run_handler(asm, [(0x16000, bytes(blob))])
        self.assertEqual(out, b"")

        r = slot_record(uc, s_eval)
        self.assertEqual(r["fac_type"], 4)
        self.assertEqual(r["fac_value"], _mbf32(Fraction("42.6")))
        self.assertEqual(r["6ea"], off_float + len(TOK.tokenize_line("42.6")))

        r = slot_record(uc, s_cint)
        self.assertEqual(r["fac_type"], 2)
        self.assertEqual(r["fac_int"], 43)

        r = slot_record(uc, s_sum)
        self.assertEqual(r["fac_type"], 4)
        self.assertEqual(r["fac_value"], _mbf32(42))

        r = slot_record(uc, s_str)
        self.assertEqual(r["fac_type"], 3)
        # String FAC holds a far pointer to the four-byte descriptor.
        self.assertEqual(r["fac_value"][:4],
                         struct.pack("<HH", 0x1700, 0x0060))

        r = slot_record(uc, s_copy)
        self.assertEqual(r["fac_type"], 3)
        self.assertEqual(state_bytes(uc, 0x1600, 3), b"ABC")
        self.assertEqual(state_bytes(uc, 0x1700, 4),
                         bytes([3, 1, 0x00, 0x16]))

    def test_token_extraction(self):
        # (text offset, token bytes, expected BL, expected DL/DX, expected SI)
        cases = [
            (0x100, b"\x8E\x00", 0x8E, None, 0x101),
            (0x110, b"\xFF\xBB\x00", 0x0C, 0x00BB, 0x112),
            (0x120, b"\xDD\x11\x00", 0x0A, 0x0001, 0x122),
            (0x130, b"\xA1\x00", 0x04, None, 0x131),
            (0x140, b"\x00\x00", 0x0E, None, 0x141),
            (0x150, b"\x0F\x2A\x00", 0x0F, None, 0x152),
            (0x160, b"\x1C\x2A\x00\x00", 0x1C, None, 0x163),
            (0x170, b"\xFF\x10\x00", 0x0E, None, 0x171),
            (0x180, b"\x41\x01\x42\x00", 0x41, None, 0x183),
        ]
        blob = bytearray(0x190)
        asm = C4Asm()
        slots = []
        for off, data, bl, dx, si in cases:
            blob[off:off + len(data)] = data
            slots.append(asm.call_c4(0x0D, text=off))
        uc, out = run_handler(asm, [(0x16000, bytes(blob))])
        self.assertEqual(out, b"")
        for (off, data, bl, dx, si), slot in zip(cases, slots):
            r = slot_record(uc, slot)
            self.assertEqual(r["bx"] & 0xFF, bl, hex(off))
            self.assertEqual(r["si"], si, hex(off))
            self.assertEqual(r["6ea"], si, hex(off))
            if dx is not None:
                self.assertEqual(r["dx"], dx, hex(off))
        # The 0Fh token loads its integer into FAC; 1Ch does the same.
        self.assertEqual(slot_record(uc, slots[5])["fac_int"], 42)
        self.assertEqual(slot_record(uc, slots[6])["fac_int"], 42)

    def test_file_number_and_filename_descriptor(self):
        t_name = _line_bytes('"2:DEMO.ASC"')
        t_file = _line_bytes("#3")
        t_bad = _line_bytes("#0")
        blob = bytearray(0x200)
        off_name = 0x100
        blob[off_name:off_name + len(t_name)] = t_name
        off_file = off_name + len(t_name) + 4
        blob[off_file:off_file + len(t_file)] = t_file
        off_bad = off_file + len(t_file) + 4
        blob[off_bad:off_bad + len(t_bad)] = t_bad

        asm = C4Asm()
        asm.mov_word_mem(0x050A, 0x1234)
        s_name = asm.call_c4(0x13, text=off_name)
        s_file = asm.call_c4(0x12, text=off_file)
        s_bad = asm.call_c4(0x12, text=off_bad)
        uc, out = run_handler(asm, [(0x16000, bytes(blob))])

        r = slot_record(uc, s_name)
        self.assertEqual(r["fac_type"], 3)
        self.assertEqual(r["6ea"], off_name + len(TOK.tokenize_line('"2:DEMO.ASC"')))
        self.assertEqual(state_bytes(uc, 0x152A, 1), b"\x00")
        self.assertEqual(state_bytes(uc, 0x152B, 1), b"\x02")
        self.assertEqual(state_bytes(uc, 0x152C, 9), b"DEMO  ASC")
        self.assertEqual(slot_record(uc, s_file)["1536"], 3)
        self.assertEqual(slot_record(uc, s_file)["1538"], 0x1234)
        self.assertEqual(out, b"Bad file number\n")

    def test_real_math_and_compare(self):
        asm = C4Asm()
        asm.set_fac_single(0x141E, 123)
        asm.set_fac_single(0x1414, 2)
        s_add = asm.call_c4(0x2B)
        asm.set_fac_single(0x141E, 123)
        asm.set_fac_single(0x1414, 2)
        s_sub = asm.call_c4(0x2C)
        asm.set_fac_single(0x141E, 42)
        asm.set_fac_single(0x1414, 2)
        s_mul = asm.call_c4(0x2D)
        asm.set_fac_single(0x141E, 42)
        asm.set_fac_single(0x1414, 2)
        s_div = asm.call_c4(0x2E)
        asm.set_fac_single(0x141E, 2)
        asm.set_fac_single(0x1414, 3)
        s_lt = asm.call_c4(0x2F)
        asm.set_fac_single(0x141E, 3)
        asm.set_fac_single(0x1414, 3)
        s_eq = asm.call_c4(0x2F)
        asm.set_fac_single(0x141E, 5)
        asm.set_fac_single(0x1414, 3)
        s_gt = asm.call_c4(0x2F)
        uc, out = run_handler(asm)
        self.assertEqual(out, b"")
        for slot, want in ((s_add, 125), (s_sub, 121),
                           (s_mul, 84), (s_div, 21)):
            r = slot_record(uc, slot)
            self.assertEqual(r["fac_type"], 4)
            self.assertEqual(r["fac_value"], _mbf32(want))
        self.assertEqual(slot_record(uc, s_lt)["fac_type"], 2)
        self.assertEqual(slot_record(uc, s_lt)["fac_int"], 0xFFFF)
        self.assertEqual(slot_record(uc, s_eq)["fac_int"], 0)
        self.assertEqual(slot_record(uc, s_gt)["fac_int"], 1)

    def test_division_by_zero_and_error_conditions(self):
        t_num = _line_bytes("42")
        t_badcomma = _line_bytes("42")
        t_zero = _line_bytes("0")
        blob = bytearray(0x180)
        blob[0x100:0x100 + len(t_num)] = t_num
        blob[0x110:0x110 + len(t_badcomma)] = t_badcomma
        blob[0x120:0x120 + len(t_zero)] = t_zero
        asm = C4Asm()
        asm.set_fac_single(0x141E, 1)
        asm.set_fac_single(0x1414, 0)
        asm.call_c4(0x2E)
        asm.call_c4(0x19, text=0x110)  # numeric where string required
        asm.set_fac_single(0x1414, -1)
        asm.call_c4(0x42)
        asm.mov_word_mem(0x154E, 0)
        asm.call_c4(0x1A, text=0x120)
        uc, out = run_handler(asm, [(0x16000, bytes(blob))])
        self.assertEqual(
            bytes(out),
            b"0/\nType mismatch\nIllegal function call\nSyntax error\n",
        )

    def test_radix_unsigned_format_and_crt_output(self):
        asm = C4Asm()
        asm.set_fac_int(0x1414, 255)
        asm.call_c4(0x32, bx=0x1F80)
        asm.set_fac_int(0x1414, 255)
        asm.call_c4(0x33, bx=0x1F90)
        asm.set_fac_single(0x1414, 42)
        asm.call_c4(0x21, bx=0x1FA0)
        asm.set_fac_single(0x1414, 42)
        asm.call_c4(0x24, bx=0x1FB0)
        s_unsigned = asm.call_c4(0x34, ax=12345, bx=0x1FC0)
        asm.set_fac_single(0x1414, 65535)
        s_toint = asm.call_c4(0x42)
        asm.set_fac_int(0x1414, 65535)
        s_tofloat = asm.call_c4(0x45)
        # 0x3B/0x3C read the 0060:0202 buffer; 0x25 reads 0060:1842.
        asm.mov_byte_mem(0x0202, ord("A"))
        asm.mov_byte_mem(0x0203, ord("B"))
        asm.call_c4(0x3B, cx=2)
        asm.call_c4(0x3C, cx=2)
        asm.call_c4(0x3D, ax=ord("Z"))
        asm.call_c4(0x3F)
        asm.call_c4(0x40)
        asm.mov_word_mem(0x1842, 0x1FD0)
        asm.mov_byte_mem(0x1FD0, ord("H"))
        asm.mov_byte_mem(0x1FD1, ord("I"))
        asm.call_c4(0x25, cx=2)
        asm.call_c4(0x46, ax=123)
        uc, out = run_handler(asm)
        self.assertEqual(
            bytes(out),
            b"ABABZ\r\n\r\nHI in 123",
        )
        self.assertEqual(bytes(uc.mem_read(SEG * 16 + 0x1F80, 3)), b"377")
        self.assertEqual(bytes(uc.mem_read(SEG * 16 + 0x1F90, 2)), b"FF")
        fmt21 = bytes(uc.mem_read(SEG * 16 + 0x1FA0, 8)).split(b"\x00")[0]
        fmt24 = bytes(uc.mem_read(SEG * 16 + 0x1FB0, 8)).split(b"\x00")[0]
        self.assertEqual(fmt21.strip(), b"42", fmt21)
        self.assertEqual(fmt24.strip(), b"42", fmt24)
        r = slot_record(uc, s_unsigned)
        self.assertEqual(r["cx"], 5)
        self.assertEqual(bytes(uc.mem_read(SEG * 16 + 0x1FC0, 5)), b"12345")
        r = slot_record(uc, s_toint)
        self.assertEqual(r["fac_type"], 2)
        self.assertEqual(r["fac_int"], 65535)
        r = slot_record(uc, s_tofloat)
        self.assertEqual(r["fac_type"], 4)
        self.assertEqual(r["fac_value"], _mbf32(65535))

    def test_val_lineref_keyword_and_scan_helpers(self):
        program = TOK.tokenize("5 END\n10 END")
        line10_off = struct.unpack_from("<H", program, 0)[0]
        end_tok = TOK.tokenize_line("END")[0]
        # The program image lives at 1600:0000 (linear 16000h); the text
        # fragments begin at 1600:0800 (linear 16800h).
        blob = bytearray(0x200)
        blob[0x100:0x106] = b"123.5\x00"
        blob[0x110] = 0x2C
        blob[0x120:0x125] = b'"ABC"X'
        stmt = TOK.tokenize_line("PRINT 1:")
        blob[0x130:0x130 + len(stmt) + 2] = stmt + b"\x99\x00"
        blob[0x140] = 0x00
        blob[0x000:0x004] = b"\x0E\x0A\x00\x00"
        asm = C4Asm()
        s_val = asm.call_c4(0x1D, text=0x900)
        s_comma = asm.call_c4(0x1A, text=0x910)
        s_strskip = asm.call_c4(0x49, text=0x920)
        s_stmt = asm.call_c4(0x47, text=0x930)
        s_lineref = asm.call_c4(0x37, text=0x800)
        s_lineref2 = asm.call_c4(0x38, text=0x800)
        s_find10 = asm.call_c4(0x39, ax=10)
        s_find99 = asm.call_c4(0x39, ax=99)
        s_expr_no = asm.call_c4(0x3A, text=0x940)
        s_expr_yes = asm.call_c4(0x3A, text=0x900)
        s_kw = asm.call_c4(0x51, ax=end_tok, text=0)
        asm.mov_word_mem(0x06D6, 1)
        asm.call_c4(0x35)
        s_alloc = asm.call_c4(0x50)
        s_switch = asm.call_c4(0x4E, ax=0)
        uc, out = run_handler(
            asm,
            [(0x16000, program), (0x16800, bytes(blob))],
        )
        self.assertEqual(out, b"")
        r = slot_record(uc, s_val)
        self.assertEqual(r["fac_type"], 4)
        self.assertEqual(r["fac_value"], _mbf32(Fraction("123.5")))
        self.assertEqual(slot_record(uc, s_comma)["6ea"], 0x911)
        self.assertEqual(slot_record(uc, s_strskip)["6ea"], 0x925)
        self.assertEqual(slot_record(uc, s_stmt)["6ea"], 0x930 + len(stmt))
        self.assertEqual(slot_record(uc, s_lineref)["bx"], line10_off)
        self.assertEqual(slot_record(uc, s_lineref2)["bx"], line10_off)
        r = slot_record(uc, s_find10)
        self.assertEqual(r["bx"], line10_off)
        self.assertEqual(r["flags"] & 1, 0)
        r = slot_record(uc, s_find99)
        self.assertEqual(r["bx"], 0)
        self.assertEqual(r["flags"] & 1, 1)
        self.assertEqual(slot_record(uc, s_expr_no)["flags"] & 1, 1)
        self.assertEqual(slot_record(uc, s_expr_yes)["flags"] & 1, 0)
        # Search END from the program start: first body token is at offset 4.
        r = slot_record(uc, s_kw)
        self.assertEqual(r["6ea"], 4)
        self.assertEqual(work_bytes(uc, 0x06D6, 1), b"\x00")
        self.assertEqual(slot_record(uc, s_alloc)["6b4"], 0x1600)
        self.assertEqual(slot_record(uc, s_switch)["ax"] & 0xFF, 0xFF)

    def test_variable_load_store_reset_and_line_input(self):
        t_a = _line_bytes("A")
        blob = bytearray(0x140)
        blob[0x100:0x100 + len(t_a)] = t_a
        asm = C4Asm()
        s_addr = asm.call_c4(0x16, text=0x100)
        asm.set_fac_single(0x1414, 42)
        s_store = asm.call_c4(0x18)
        s_load = asm.call_c4(0x17, text=0x100)
        asm.call_c4(0x1F)
        s_after_reset = asm.call_c4(0x17, text=0x100)
        asm.call_c4(0x52)
        uc, out = run_handler(asm, [(0x16000, bytes(blob))], keys="HELLO\r")
        self.assertEqual(out, b"HELLO\r\n")
        addr_off = state_word(uc, 0x154E)
        addr_seg = state_word(uc, 0x1550)
        self.assertNotEqual(addr_off | addr_seg, 0)
        r = slot_record(uc, s_addr)
        self.assertEqual(r["fac_type"], 0)  # 0x16 itself does not change FAC
        r = slot_record(uc, s_load)
        self.assertEqual(r["fac_type"], 4)
        self.assertEqual(r["fac_value"], _mbf32(42))
        r = slot_record(uc, s_after_reset)
        self.assertEqual(r["fac_type"], 4)
        self.assertEqual(r["fac_value"], _mbf32(0))
        self.assertEqual(bytes(uc.mem_read(SEG * 16 + 0x0202, 7)),
                         b"HELLO\r\n")


if __name__ == "__main__":
    unittest.main()
