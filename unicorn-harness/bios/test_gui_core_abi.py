#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for the GUI Back Console & Debugger C core ABI (#43)."""

import ctypes
import os
import struct
import sys
import tempfile
import unittest

import unicorn  # noqa: F401 - loads libunicorn.so symbols before libunicorn_pc98.so

HERE = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.join(os.path.dirname(HERE), "core")
LIB_PATH = os.path.join(CORE_DIR, "libunicorn_pc98.so")


class Pc98Regs(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint16) for n in (
        "ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
        "cs", "ds", "es", "ss", "ip", "flags",
    )]


class Pc98StopInfo(ctypes.Structure):
    _fields_ = [
        ("reason", ctypes.c_uint32),
        ("phys_addr", ctypes.c_uint32),
        ("port", ctypes.c_uint16),
        ("value", ctypes.c_uint16),
        ("is_out", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


class Pc98AccessCounters(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in (
        "fdd1", "fdd2", "hdd", "cmt", "com_tx", "com_rx", "fm_opna", "kbd",
        "fixups", "irq0", "irq1", "clear_excp",
    )]


class Pc98SerialEvent(ctypes.Structure):
    _fields_ = [
        ("ticks", ctypes.c_uint64),
        ("byte", ctypes.c_uint8),
        ("is_tx", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 6),
    ]


class Pc98WpHit(ctypes.Structure):
    _fields_ = [
        ("phys_addr", ctypes.c_uint32),
        ("value", ctypes.c_uint32),
        ("cs", ctypes.c_uint16),
        ("ip", ctypes.c_uint16),
        ("size", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


class Pc98TraceEntry(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint16) for n in (
        "cs", "ip", "ax", "bx", "cx", "dx", "ss", "sp",
    )]


class Pc98IntLogEntry(ctypes.Structure):
    _fields_ = [
        ("ticks", ctypes.c_uint64),
        ("cs", ctypes.c_uint16),
        ("ip", ctypes.c_uint16),
        ("ax", ctypes.c_uint16),
        ("bx", ctypes.c_uint16),
        ("cx", ctypes.c_uint16),
        ("dx", ctypes.c_uint16),
        ("intno", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
        ("cr2", ctypes.c_uint32),
    ]


class Pc98Mode(ctypes.Structure):
    _fields_ = [
        ("cr0", ctypes.c_uint32),
        ("cr3", ctypes.c_uint32),
        ("eflags", ctypes.c_uint32),
        ("cr2", ctypes.c_uint32),
        ("cs", ctypes.c_uint16),
        ("ip", ctypes.c_uint16),
        ("is_v86", ctypes.c_uint8),
        ("is_pm", ctypes.c_uint8),
        ("paging", ctypes.c_uint8),
        ("pad", ctypes.c_uint8),
    ]


def _load_lib():
    import glob
    uc_lib_dir = os.path.join(os.path.dirname(unicorn.__file__), "lib")
    for so in glob.glob(os.path.join(uc_lib_dir, "libunicorn.so*")):
        ctypes.CDLL(so, mode=ctypes.RTLD_GLOBAL)
        break
    lib = ctypes.CDLL(LIB_PATH)
    lib.pc98_create_standalone.argtypes = [ctypes.c_void_p]
    lib.pc98_create_standalone.restype = ctypes.c_void_p
    lib.pc98_destroy.argtypes = [ctypes.c_void_p]
    lib.pc98_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_mem_write.restype = ctypes.c_int
    lib.pc98_mem_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_mem_read.restype = ctypes.c_int
    lib.pc98_swap_media.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    lib.pc98_swap_media.restype = ctypes.c_int
    lib.pc98_fdc_set_write_protect.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_fdc_get_write_protect.argtypes = [ctypes.c_void_p]
    lib.pc98_fdc_get_write_protect.restype = ctypes.c_int
    lib.pc98_fdc_is_dirty.argtypes = [ctypes.c_void_p]
    lib.pc98_fdc_is_dirty.restype = ctypes.c_int
    lib.pc98_fdc_save_file.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.pc98_fdc_save_file.restype = ctypes.c_int
    lib.pc98_reg_write.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
    lib.pc98_reg_read.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint32)]
    lib.pc98_run.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
    lib.pc98_run_continue.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.pc98_step_into.argtypes = [ctypes.c_void_p]
    lib.pc98_step_into.restype = ctypes.c_int
    lib.pc98_step_over.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64]
    lib.pc98_step_over.restype = ctypes.c_int
    lib.pc98_reset_cpu.argtypes = [ctypes.c_void_p]
    lib.pc98_get_regs.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98Regs)]
    lib.pc98_get_regs.restype = ctypes.c_int
    lib.pc98_get_mode.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98Mode)]
    lib.pc98_mem_read_linear.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_mem_read_linear.restype = ctypes.c_int
    lib.pc98_bp_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_bp_add.restype = ctypes.c_int
    lib.pc98_bp_remove.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_bp_remove.restype = ctypes.c_int
    lib.pc98_io_bp_add.argtypes = [
        ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16,
        ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16,
    ]
    lib.pc98_io_bp_add.restype = ctypes.c_int
    lib.pc98_io_bp_remove.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_wp_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    lib.pc98_wp_add.restype = ctypes.c_int
    lib.pc98_wp_remove.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_wp_remove.restype = ctypes.c_int
    lib.pc98_wp_clear.argtypes = [ctypes.c_void_p]
    lib.pc98_wp_last_hit.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98WpHit)]
    lib.pc98_trace_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_trace_clear.argtypes = [ctypes.c_void_p]
    lib.pc98_trace_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98TraceEntry), ctypes.c_uint32]
    lib.pc98_trace_read.restype = ctypes.c_uint32
    lib.pc98_int_log_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98IntLogEntry), ctypes.c_uint32]
    lib.pc98_int_log_read.restype = ctypes.c_uint32
    lib.pc98_last_stop_reason.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98StopInfo)]
    lib.pc98_get_access_counters.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98AccessCounters)]
    lib.pc98_serial_dump_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_serial_dump_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98SerialEvent), ctypes.c_uint32]
    lib.pc98_serial_dump_read.restype = ctypes.c_uint32
    lib.pc98_heatmap_diff.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.pc98_heatmap_diff.restype = ctypes.c_uint32
    lib.pc98_render_frame_rgb24.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
    lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
    lib.pc98_load_font.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_inject_key.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_int]
    lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
    lib.pc98_port_in.restype = ctypes.c_uint32
    lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
    lib.pc98_kbd_get_state.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
    ]
    return lib


class GuiCoreAbiTests(unittest.TestCase):
    def setUp(self):
        self.lib = _load_lib()
        self.m = self.lib.pc98_create_standalone(None)
        self.assertTrue(self.m)

    def tearDown(self):
        self.lib.pc98_destroy(self.m)

    def _write_code(self, phys, code):
        buf = (ctypes.c_uint8 * len(code))(*code)
        self.lib.pc98_mem_write(self.m, phys, buf, len(code))

    def test_debug_history(self):
        self.lib.pc98_debug_config.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        self.lib.pc98_debug_read.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
        self.assertEqual(self.lib.pc98_debug_config(self.m, 1, 1), 0)
        self._write_code(0x10000, bytes.fromhex("b0 05 e6 5f e4 33 a2 00 04 0f 0b"))
        self.lib.pc98_run(self.m, 0x1000, 0, 30)
        events = ((ctypes.c_uint32 * 16) * 16)()
        n = self.lib.pc98_debug_read(self.m, events, 16)
        rows = [tuple(row[4:7]) for row in events[:n]]
        self.assertIn((3, 0x5f, 5), rows)
        self.assertIn((2, 0x33, 0xf8), rows)
        self.assertIn((5, 0x400, 0xf8), rows)
        self.assertEqual(rows[-1][0], 6)
        self.assertEqual(self.lib.pc98_debug_config(self.m, 0, 1), 0)
        self.assertEqual(self.lib.pc98_debug_read(self.m, events, 16), 0)

    def test_debug_disk(self):
        self.lib.pc98_debug_trap.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_debug_trap(self.m, 1)
        self.lib.pc98_port_out(self.m, 0xbe, 1, 1)
        for val in [0x46, 0, 1, 0, 2, 3, 8, 0x1b, 0xff]:
            self.lib.pc98_port_out(self.m, 0x92, val, 1)
        stop = Pc98StopInfo()
        self.lib.pc98_last_stop_reason(self.m, ctypes.byref(stop))
        self.assertEqual(stop.reason, 8)

    def test_debug_checkpoint(self):
        self.lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
        slot = self.lib.pc98_debug_slot
        self.assertLess(slot(self.m, 0, 0), 0)
        self._write_code(0x10000, bytes.fromhex("90 b8 34 12 40 f4"))
        self.lib.pc98_run(self.m, 0x1000, 0, 1)
        self.assertEqual(slot(self.m, 0, 1), 0)
        self.lib.pc98_step_into(self.m)
        self.assertEqual(slot(self.m, 1, 1), 0)
        self._write_code(0x10001, bytes.fromhex("90 90 90"))
        self.assertEqual(slot(self.m, 0, 0), 0)
        self.lib.pc98_step_into(self.m)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual((regs.ip, regs.ax), (4, 0x1234))
        self.lib.pc98_step_into(self.m)
        self.assertEqual(slot(self.m, 1, 0), 0)
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual((regs.ip, regs.ax), (4, 0x1234))
        self.assertLess(slot(self.m, 9, 1), 0)

    def test_debug_audio(self):
        self.lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_get_opna_adpcm_debug.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)
        self.lib.pc98_port_out(self.m, 0x18c, 9, 1)
        self.lib.pc98_port_out(self.m, 0x18e, 0xba, 1)
        self.assertEqual(self.lib.pc98_debug_slot(self.m, 0, 1), 0)
        self.lib.pc98_port_out(self.m, 0x18e, 0x12, 1)
        self.assertEqual(self.lib.pc98_debug_slot(self.m, 0, 0), 0)
        out = (ctypes.c_uint8 * 8)()
        self.lib.pc98_get_opna_adpcm_debug(self.m, out)
        self.assertEqual(out[2], 0xba)

    def test_debug_sasi_replay(self):
        lib, m = self.lib, self.m
        lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
        lib.pc98_sasi_load_file.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "debug.raw")
            with open(path, "wb") as disk:
                disk.write(bytes(range(256)) * 8)
            self.assertEqual(lib.pc98_sasi_load_file(m, path.encode()), 0)

            def command(op):
                lib.pc98_port_out(m, 0x80, 1, 1)
                lib.pc98_port_out(m, 0x82, 0x20, 1)
                for value in (op, 0, 0, 0, 1, 0):
                    lib.pc98_port_out(m, 0x80, value, 1)

            command(8)
            self.assertEqual(lib.pc98_port_in(m, 0x80, 1), 0)
            self.assertEqual(lib.pc98_debug_slot(m, 0, 1), 0)
            for _ in range(2):
                self.assertEqual([lib.pc98_port_in(m, 0x80, 1) for _ in range(16)], list(range(1, 17)))
                self.assertEqual(lib.pc98_debug_slot(m, 0, 0), 0)
            lib.pc98_port_out(m, 0x82, 8, 1)
            command(10)
            for _ in range(512):
                lib.pc98_port_out(m, 0x80, 0x77, 1)
            self.assertEqual(lib.pc98_debug_slot(m, 0, 0), -3)
            self.assertEqual(lib.pc98_swap_media(m, 3, None), 0)

    def test_debug_media_identity(self):
        lib, m = self.lib, self.m
        lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
        lib.pc98_fdc_clear_media.argtypes = [ctypes.c_void_p]
        lib.pc98_fdc_set_sector.argtypes = [ctypes.c_void_p] + [ctypes.c_uint8]*3 + [
            ctypes.c_void_p, ctypes.c_uint32]
        self.assertEqual(lib.pc98_fdc_set_sector(m, 0, 0, 1, bytes(128), 128), 0)
        self.assertEqual(lib.pc98_debug_slot(m, 0, 1), 0)
        lib.pc98_fdc_clear_media(m)
        self.assertEqual(lib.pc98_fdc_set_sector(m, 0, 0, 2, bytes(128), 128), 0)
        self.assertEqual(lib.pc98_debug_slot(m, 0, 0), -3)

    def test_debug_devices(self):
        lib, m = self.lib, self.m
        lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
        for name in ("pc98_com_push", "pc98_cmt_set_stream", "pc98_prt_get_data", "pc98_cmt_get_tx"):
            getattr(lib, name).argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
        lib.pc98_mouseif_move.argtypes = [ctypes.c_void_p] + [ctypes.c_int]*3
        lib.pc98_port_out(m, 0x7fdf, 0x93, 1)
        lib.pc98_mouseif_move(m, 5, 2, 0)
        lib.pc98_com_push(m, b"COM", 3)
        lib.pc98_cmt_set_stream(m, b"TAPE", 4)
        self.assertEqual(lib.pc98_debug_slot(m, 0, 1), 0)

        def observe():
            return [lib.pc98_port_in(m, p, 1) for p in (0x30, 0x91, 0x7fd9, 0x35)]

        expected = observe()
        self.assertEqual(expected[:2], [67, 84])
        for _ in range(2):
            lib.pc98_mouseif_move(m, 4, 0, 0)
            lib.pc98_port_out(m, 0x40, 42, 1)
            lib.pc98_port_out(m, 0x91, 65, 1)
            lib.pc98_port_out(m, 0x35, 5, 1)
            lib.pc98_cmt_set_stream(m, b"NEW", 3)
            self.assertEqual(lib.pc98_debug_slot(m, 0, 0), 0)
            self.assertEqual(observe(), expected)
            self.assertEqual(lib.pc98_prt_get_data(m, None, 0), 0)
            self.assertEqual(lib.pc98_cmt_get_tx(m, None, 0), 0)

    def test_debug_fdc_inflight(self):
        lib, m = self.lib, self.m
        lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
        lib.pc98_fdc_set_sector.argtypes = [ctypes.c_void_p] + [ctypes.c_uint8]*3 + [
            ctypes.c_void_p, ctypes.c_uint32]
        self.assertEqual(lib.pc98_fdc_set_sector(m, 0, 0, 1, bytes(range(128)), 128), 0)
        lib.pc98_port_out(m, 0xbe, 1, 1)
        for v in [3, 0, 1, 0x46, 0, 0, 0, 1, 0, 1, 0x1b, 128]:
            lib.pc98_port_out(m, 0x92, v, 1)
        self.assertEqual([lib.pc98_port_in(m, 0x92, 1) for _ in range(2)], [0, 1])
        self.assertEqual(lib.pc98_debug_slot(m, 0, 1), 0)
        for _ in range(2):
            self.assertEqual([lib.pc98_port_in(m, 0x92, 1) for _ in range(126)], list(range(2, 128)))
            self.assertEqual(lib.pc98_debug_slot(m, 0, 0), 0)

    def test_debug_invalid_instruction(self):
        self._write_code(0x10000, bytes.fromhex("90 0f 0b"))
        self.lib.pc98_run(self.m, 0x1000, 0, 5)
        stop = Pc98StopInfo()
        self.lib.pc98_last_stop_reason(self.m, ctypes.byref(stop))
        self.assertEqual(stop.reason, 7)
        self.assertEqual(stop.value, unicorn.UC_ERR_INSN_INVALID)
        self.assertEqual(self.lib.pc98_step_into(self.m), 7)

    def test_step_into_and_step_over(self):
        # 1000:0000: NOP; MOV AX, 0x1234; CALL +2; HLT; MOV BX, 0x5678; RET
        code = bytes([
            0x90,                   # 0000: NOP
            0xB8, 0x34, 0x12,       # 0001: MOV AX, 0x1234
            0xE8, 0x01, 0x00,       # 0004: CALL 0008
            0xF4,                   # 0007: HLT
            0xBB, 0x78, 0x56,       # 0008: MOV BX, 0x5678
            0xC3,                   # 000B: RET
        ])
        self._write_code(0x10000, code)
        self.lib.pc98_reset_cpu(self.m)
        # UC_X86_REG_CS = 11? Use pc98_run(cs, ip, 0) or reg_write via step_into after run(1)
        # Set SS:SP and CS:IP via pc98_run with budget=1 on NOP
        self.lib.pc98_run(self.m, 0x1000, 0x0000, 1)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.cs, 0x1000)
        self.assertEqual(regs.ip, 0x0001)

        # Step into MOV AX, 0x1234
        reason = self.lib.pc98_step_into(self.m)
        self.assertEqual(reason, 1)  # PC98_STOP_STEP
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.ax, 0x1234)
        self.assertEqual(regs.ip, 0x0004)

        # Step over CALL 0008 -> stops at 1000:0007 (0x10007)
        reason = self.lib.pc98_step_over(self.m, 0x10007, 100)
        self.assertEqual(reason, 2)  # PC98_STOP_EXEC_BP
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.bx, 0x5678)
        self.assertEqual(regs.ip, 0x0007)

    def test_exec_bp_and_io_bp_and_serial_dump(self):
        # 1000:0000: MOV AL, 'A'; OUT 0x30, AL; MOV AL, 0x55; OUT 0x92, AL; HLT
        code = bytes([
            0xB0, 0x41,             # 0000: MOV AL, 'A'
            0xE6, 0x30,             # 0002: OUT 0x30, AL
            0xB0, 0x55,             # 0004: MOV AL, 0x55
            0xE6, 0x92,             # 0006: OUT 0x92, AL
            0xF4,                   # 0008: HLT
        ])
        self._write_code(0x10000, code)
        self.lib.pc98_serial_dump_enable(self.m, 1)
        self.assertEqual(self.lib.pc98_bp_add(self.m, 0x10004), 0)
        io_id = self.lib.pc98_io_bp_add(self.m, 0x92, 0x92, 2, 0x55, 0xFF)
        self.assertGreater(io_id, 0)

        self.lib.pc98_run(self.m, 0x1000, 0x0000, 100)
        stop = Pc98StopInfo()
        self.lib.pc98_last_stop_reason(self.m, ctypes.byref(stop))
        self.assertEqual(stop.reason, 2)  # PC98_STOP_EXEC_BP
        self.assertEqual(stop.phys_addr, 0x10004)

        # Serial dump should have recorded 'A' (0x41) TX on port 0x30
        ev = (Pc98SerialEvent * 8)()
        n = self.lib.pc98_serial_dump_read(self.m, ev, 8)
        self.assertEqual(n, 1)
        self.assertEqual(ev[0].byte, 0x41)
        self.assertEqual(ev[0].is_tx, 1)

        # Remove exec BP and continue -> should hit IO BP on OUT 0x92 with value 0x55
        self.assertEqual(self.lib.pc98_bp_remove(self.m, 0x10004), 0)
        self.lib.pc98_run_continue(self.m, 100)
        self.lib.pc98_last_stop_reason(self.m, ctypes.byref(stop))
        self.assertEqual(stop.reason, 3)  # PC98_STOP_IO_BP
        self.assertEqual(stop.port, 0x92)
        self.assertEqual(stop.value, 0x55)
        self.assertEqual(stop.is_out, 1)

        cnt = Pc98AccessCounters()
        self.lib.pc98_get_access_counters(self.m, ctypes.byref(cnt))
        self.assertEqual(cnt.com_tx, 1)
        self.assertGreaterEqual(cnt.fdd1, 1)

    def test_heatmap_diff_and_render_rgb24(self):
        shadow = (ctypes.c_uint8 * 0x100000)()
        dirty = (ctypes.c_uint8 * 256)()
        # Initial diff syncs shadow
        self.lib.pc98_heatmap_diff(self.m, shadow, dirty)
        # Write 1 byte to TVRAM cell (0,0) = 0xA0000 (page 0xA0) and attr 0xE1 at 0xA2000 (page 0xA2)
        font = bytearray(0x2000)
        # Glyph 'A' (0x41) at 0x800 + 0x41*16: all 0xFF
        for r in range(16):
            font[0x800 + 0x41 * 16 + r] = 0xFF
        fbuf = (ctypes.c_uint8 * len(font))(*font)
        self.lib.pc98_load_font(self.m, fbuf, len(font))

        self._write_code(0xA0000, b"\x41\x00")
        self._write_code(0xA2000, b"\xE1\x00")
        n_dirty = self.lib.pc98_heatmap_diff(self.m, shadow, dirty)
        self.assertEqual(n_dirty, 2)
        self.assertEqual(dirty[0xA0], 1)
        self.assertEqual(dirty[0xA2], 1)

        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        written = self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 1)
        self.assertEqual(written, 640 * 400 * 3)
        # Pixel (0,0) should be white (255,255,255)
        self.assertEqual((rgb[0], rgb[1], rgb[2]), (255, 255, 255))
        # GVRAM-only mode (2) should NOT show TVRAM text
        written2 = self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 2)
        self.assertEqual(written2, 640 * 400 * 3)
        self.assertEqual((rgb[0], rgb[1], rgb[2]), (0, 0, 0))

    def test_inject_special_key(self):
        self.lib.pc98_inject_key(self.m, 0x60, 0)  # STOP make
        self.lib.pc98_inject_key(self.m, 0x60, 1)  # STOP break (0xE0)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0x60)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0xE0)
        cnt = Pc98AccessCounters()
        self.lib.pc98_get_access_counters(self.m, ctypes.byref(cnt))
        self.assertEqual(cnt.kbd, 2)

    def test_kbd_controller_repeat_and_led_cmds(self):
        # 0x9C (repeat cfg) + param 0x25 -> ACK (0xFA) after each byte
        self.lib.pc98_port_out(self.m, 0x41, 0x9C, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0xFA)
        self.lib.pc98_port_out(self.m, 0x41, 0x25, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0xFA)
        # 0x9D (LEDs) + param 0x0C -> ACK (0xFA)
        self.lib.pc98_port_out(self.m, 0x41, 0x9D, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0xFA)
        self.lib.pc98_port_out(self.m, 0x41, 0x0C, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0xFA)

        rep = ctypes.c_uint8()
        leds = ctypes.c_uint8()
        self.lib.pc98_kbd_get_state(self.m, ctypes.byref(rep), ctypes.byref(leds))
        self.assertEqual(rep.value, 0x25)
        self.assertEqual(leds.value, 0x0C)

        # 0x96 (reset) -> clears state and returns 0xFA
        self.lib.pc98_port_out(self.m, 0x41, 0x96, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x41, 1), 0xFA)
        self.lib.pc98_kbd_get_state(self.m, ctypes.byref(rep), ctypes.byref(leds))
        self.assertEqual((rep.value, leds.value), (0, 0))

    def test_watchpoint_and_trace_ring_buffers(self):
        # IVT INT 70h -> 1000:0020 (IRET)
        self._write_code(0x01C0, b"\x20\x00\x00\x10")
        self._write_code(0x10020, b"\xCF")
        code = bytes([
            0xB8, 0x34, 0x12,               # 0000: MOV AX, 0x1234
            0xCD, 0x70,                     # 0003: INT 0x70
            0x8C, 0xC8,                     # 0005: MOV AX, CS
            0x8E, 0xD8,                     # 0007: MOV DS, AX
            0xC7, 0x06, 0x00, 0x01,         # 0009: MOV WORD PTR [0x0100], 0xBEEF
            0xEF, 0xBE,
            0xF4,                           # 000F: HLT
        ])
        self._write_code(0x10000, code)
        self.lib.pc98_trace_enable(self.m, 1)
        wp_id = self.lib.pc98_wp_add(self.m, 0x10100, 0x10101)
        self.assertGreater(wp_id, 0)

        self.lib.pc98_run(self.m, 0x1000, 0x0000, 100)
        stop = Pc98StopInfo()
        self.lib.pc98_last_stop_reason(self.m, ctypes.byref(stop))
        self.assertEqual(stop.reason, 6)  # PC98_STOP_MEM_WP
        self.assertEqual(stop.phys_addr, 0x10100)

        hit = Pc98WpHit()
        self.lib.pc98_wp_last_hit(self.m, ctypes.byref(hit))
        self.assertEqual(hit.phys_addr, 0x10100)
        self.assertEqual(hit.value, 0xBEEF)
        self.assertEqual(hit.size, 2)
        self.assertEqual(hit.cs, 0x1000)

        tbuf = (Pc98TraceEntry * 16)()
        nt = self.lib.pc98_trace_read(self.m, tbuf, 16)
        self.assertGreaterEqual(nt, 4)
        self.assertEqual(tbuf[0].cs, 0x1000)
        self.assertEqual(tbuf[0].ip, 0x0000)

        ibuf = (Pc98IntLogEntry * 8)()
        ni = self.lib.pc98_int_log_read(self.m, ibuf, 8)
        self.assertEqual(ni, 1)
        self.assertEqual(ibuf[0].intno, 0x70)
        self.assertEqual(ibuf[0].ax, 0x1234)
        self.assertEqual((ibuf[0].cs, ibuf[0].ip), (0x1000, 0x0005))

        self.assertEqual(self.lib.pc98_wp_remove(self.m, wp_id), 0)
        self.lib.pc98_trace_clear(self.m)
        self.assertEqual(self.lib.pc98_trace_read(self.m, tbuf, 16), 0)
        self.lib.pc98_trace_enable(self.m, 0)

    def test_pm_and_paging_interrupt_delivery(self):
        # Set up GDT at 0x1000: 0x08 = 32-bit code, 0x10 = 32-bit data
        gdt = bytearray(24)
        gdt[8:16] = bytes.fromhex("ffff0000009acf00")
        gdt[16:24] = bytes.fromhex("ffff00000092cf00")
        self._write_code(0x1000, bytes(gdt))
        # Page directory at 0x2000, page table at 0x3000 (identity map first 256 KiB)
        pd = bytearray(4096)
        pd[0:4] = (0x3000 | 7).to_bytes(4, "little")
        self._write_code(0x2000, bytes(pd))
        pt = bytearray(4096)
        for i in range(64):
            pt[i * 4:(i + 1) * 4] = ((i * 0x1000) | 7).to_bytes(4, "little")
        self._write_code(0x3000, bytes(pt))
        # IDT at 0x4000: gate 0x30 -> 0x08:0x00005000 (32-bit interrupt gate)
        idt = bytearray(0x40 * 8)
        off = 0x30 * 8
        idt[off:off + 8] = bytes.fromhex("00500800008e0000")
        self._write_code(0x4000, bytes(idt))
        # PM INT 30h handler at 0x5000: mov eax, 0x12345678; iretd
        self._write_code(0x5000, bytes.fromhex("b878563412cf"))
        # Real-mode entry at 1000:0000 (0x10000): load GDTR/IDTR/CR3, enable PE+PG, ljmp 0x08:0x10030
        gdtr_ptr = (23).to_bytes(2, "little") + (0x1000).to_bytes(4, "little")
        idtr_ptr = (0x1FF).to_bytes(2, "little") + (0x4000).to_bytes(4, "little")
        self._write_code(0x10100, gdtr_ptr)
        self._write_code(0x10110, idtr_ptr)
        rm_code = bytes.fromhex(
            "8cc88ed8"                          # mov ax, cs; mov ds, ax
            "0f01160001"                        # lgdt [0x0100]
            "0f011e1001"                        # lidt [0x0110]
            "66b8002000000f22d8"                # mov eax, 0x2000; mov cr3, eax
            "66b8010000800f22c0"                # mov eax, 0x80000001; mov cr0, eax
            "66ea300001000800"                  # ljmp 0x08:0x00010030
        )
        self._write_code(0x10000, rm_code)
        # 32-bit PM code at 0x10030: mov ax, 0x10; mov ss, ax; mov esp, 0x9000; int 0x30; hlt
        pm_code = bytes.fromhex("66b810008ed0bc00900000cd30f4")
        self._write_code(0x10030, pm_code)

        self.lib.pc98_run(self.m, 0x1000, 0x0000, 200)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.ax, 0x5678)
        self.assertEqual(regs.cs, 0x0008)

    def test_mode_and_paged_linear_read(self):
        # GDT at 0x1000, page directory at 0x2000, identity page table at 0x3000
        gdt = bytearray(24)
        gdt[8:16] = bytes.fromhex("ffff0000009acf00")
        self._write_code(0x1000, bytes(gdt))
        pd = bytearray(4096)
        pd[0:4] = (0x3000 | 7).to_bytes(4, "little")
        self._write_code(0x2000, bytes(pd))
        pt = bytearray(4096)
        for i in range(64):
            pt[i * 4:(i + 1) * 4] = ((i * 0x1000) | 7).to_bytes(4, "little")
        self._write_code(0x3000, bytes(pt))
        gdtr_ptr = (23).to_bytes(2, "little") + (0x1000).to_bytes(4, "little")
        self._write_code(0x10100, gdtr_ptr)
        rm_code = bytes.fromhex(
            "8cc88ed8"                          # mov ax, cs; mov ds, ax
            "0f01160001"                        # lgdt [0x0100]
            "66b8002000000f22d8"                # mov eax, 0x2000; mov cr3, eax
            "66b8010000800f22c0"                # mov eax, 0x80000001; mov cr0, eax
            "66ea300001000800"                  # ljmp 0x08:0x00010030
        )
        self._write_code(0x10000, rm_code)
        self._write_code(0x10030, bytes.fromhex("f4"))  # hlt
        self.lib.pc98_run(self.m, 0x1000, 0x0000, 100)

        mode = Pc98Mode()
        self.lib.pc98_get_mode(self.m, ctypes.byref(mode))
        self.assertTrue(mode.is_pm)
        self.assertTrue(mode.paging)
        self.assertFalse(mode.is_v86)
        self.assertEqual(mode.cr3, 0x2000)

        # Remap linear 0x10000 to physical 0x1F000 and check paged reads
        pte_index = 0x10000 >> 12
        self.lib.pc98_mem_write(self.m, 0x3000 + pte_index * 4,
                                (0x1F000 | 7).to_bytes(4, "little"), 4)
        self.lib.pc98_mem_write(self.m, 0x1F000, b"LINEAR-PAGE", 11)
        self.lib.pc98_mem_write(self.m, 0x10000, b"PHYS-PAGE!!", 11)
        buf = (ctypes.c_uint8 * 11)()
        self.assertEqual(self.lib.pc98_mem_read_linear(self.m, 0x10000, buf, 11), 0)
        self.assertEqual(bytes(buf), b"LINEAR-PAGE")
        phys = (ctypes.c_uint8 * 11)()
        self.lib.pc98_mem_read(self.m, 0x10000, phys, 11)
        self.assertEqual(bytes(phys), b"PHYS-PAGE!!")
        self.assertEqual(self.lib.pc98_mem_read_linear(self.m, 0x800000, buf, 4), -1)

    def test_ide_primary_slave_slot_and_unit_selection(self):
        master = bytes(((i * 3 + 1) & 0xFF) for i in range(1024))
        slave = bytes(((i * 5 + 0x40) & 0xFF) for i in range(1024))
        paths = []
        for data in (master, slave):
            f = tempfile.NamedTemporaryFile(suffix=".raw", delete=False)
            f.write(data)
            f.close()
            paths.append(f.name)
        try:
            self.assertEqual(self.lib.pc98_swap_media(self.m, 3, paths[0].encode()), 0)
            self.assertEqual(self.lib.pc98_swap_media(self.m, 4, paths[1].encode()), 0)

            def read_lba(device, lba):
                self.lib.pc98_port_out(self.m, 0x64C, device | ((lba >> 24) & 0x0F), 1)
                self.lib.pc98_port_out(self.m, 0x644, 1, 1)
                self.lib.pc98_port_out(self.m, 0x646, lba & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x648, (lba >> 8) & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x64A, (lba >> 16) & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x64E, 0x20, 1)
                self.assertEqual(self.lib.pc98_port_in(self.m, 0x64E, 1) & 0x08, 0x08)
                words = [self.lib.pc98_port_in(self.m, 0x640, 2) for _ in range(256)]
                return b"".join(w.to_bytes(2, "little") for w in words)

            self.assertEqual(read_lba(0xE0, 1), master[512:])
            self.assertEqual(read_lba(0xF0, 0), slave[:512])
            self.assertEqual(read_lba(0xE0, 0), master[:512])

            self.assertEqual(self.lib.pc98_swap_media(self.m, 4, None), 0)
            self.lib.pc98_port_out(self.m, 0x64C, 0xF0, 1)
            self.assertEqual(self.lib.pc98_port_in(self.m, 0x64E, 1) & 0xFF, 0xFF)
            self.assertEqual(read_lba(0xE0, 0), master[:512])
        finally:
            self.lib.pc98_swap_media(self.m, 4, None)
            self.lib.pc98_swap_media(self.m, 3, None)
            for path in paths:
                os.unlink(path)

    def test_ide_bmdma_64k_boundary(self):
        # 4 sectors = 2048 bytes of deterministic pattern
        disk_data = bytes(((i * 37 + (i >> 9) * 13) & 0xFF) for i in range(2048))
        with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as f:
            f.write(disk_data)
            img_path = f.name
        try:
            self.assertEqual(self.lib.pc98_swap_media(self.m, 3, img_path.encode()), 0)

            def write_prd(entries):
                prd = bytearray()
                for idx, (phys, length) in enumerate(entries):
                    eot = 0x80000000 if idx == len(entries) - 1 else 0
                    prd += phys.to_bytes(4, "little") + ((length & 0xFFFF) | eot).to_bytes(4, "little")
                self._write_code(0x1000, bytes(prd))

            def run_bmdma(lba, count, is_write, expected=0x04):
                self.lib.pc98_port_out(self.m, 0x432, 0x00, 1)
                self.lib.pc98_port_out(self.m, 0x64C, 0xE0 | ((lba >> 24) & 0x0F), 1)
                self.lib.pc98_port_out(self.m, 0x644, count & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x646, lba & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x648, (lba >> 8) & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x64A, (lba >> 16) & 0xFF, 1)
                for i in range(4):
                    self.lib.pc98_port_out(self.m, 0x754 + i, (0x1000 >> (i * 8)) & 0xFF, 1)
                self.lib.pc98_port_out(self.m, 0x752, 0x06, 1)
                self.lib.pc98_port_out(self.m, 0x750, 0x01 if is_write else 0x09, 1)
                self.lib.pc98_port_out(self.m, 0x64E, 0xCA if is_write else 0xC8, 1)
                self.assertEqual(self.lib.pc98_port_in(self.m, 0x752, 1) & 0x06, expected)

            # Read 2 sectors across 64 KiB boundary: 0x1FE40..0x1FFFF (0x1C0) + 0x20000..0x2023F (0x240)
            write_prd([(0x1FE40, 0x01C0), (0x20000, 0x0240)])
            run_bmdma(0, 2, is_write=False)
            self.lib.pc98_debug_read.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            events = ((ctypes.c_uint32 * 16) * 4)()
            self.assertEqual(self.lib.pc98_debug_read(self.m, events, 4), 4)
            self.assertEqual([(e[4], e[5], e[7], e[8]) for e in events[:3]],
                             [(8, 0x1fe40, 448, 0), (8, 0x20000, 64, 0), (8, 0x20040, 512, 1)])
            self.lib.pc98_debug_slot.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int]
            self.assertEqual(self.lib.pc98_debug_slot(self.m, 0, 1), 0)
            out_buf = (ctypes.c_uint8 * 1024)()
            self.lib.pc98_mem_read(self.m, 0x1FE40, out_buf, 1024)
            self.assertEqual(bytes(out_buf), disk_data[:1024])

            self._write_code(0x22000, disk_data[1024:1536])
            write_prd([(0x22000, 512)])
            run_bmdma(2, 1, is_write=True)
            self.assertEqual(self.lib.pc98_debug_slot(self.m, 0, 0), -3)
            with open(img_path, "rb") as image:
                self.assertEqual(image.read(), disk_data)

            # Write 2 sectors across 64 KiB boundary to LBA 2..3 and read back linearly
            w_pattern = bytes(((i ^ 0xA5) & 0xFF) for i in range(1024))
            self._write_code(0x1FE40, w_pattern)
            write_prd([(0x1FE40, 0x01C0), (0x20000, 0x0240)])
            run_bmdma(2, 2, is_write=True)

            write_prd([(0x22000, 1024)])
            run_bmdma(2, 2, is_write=False)
            self.lib.pc98_mem_read(self.m, 0x22000, out_buf, 1024)
            self.assertEqual(bytes(out_buf), w_pattern)
            with open(img_path, "rb") as image:
                self.assertEqual(image.read(), disk_data[:1024] + w_pattern)
        finally:
            os.unlink(img_path)

    def test_pm_resume_nonzero_cs_base(self):
        # GDT at 0x1000: 0x08=16-bit code(base 0x080000, limit FFFF)
        gdt = bytearray(16)
        gdt[8:16] = bytes.fromhex("ffff0000089b0000")
        self._write_code(0x1000, bytes(gdt))
        self._write_code(0x2000, (15).to_bytes(2, "little") + (0x1000).to_bytes(4, "little"))
        # RM at 0000:3000 -> lgdt; cr0 PE=1; jmp 0x08:0x1000
        self._write_code(0x3000, bytes.fromhex("31c08ed80f011600200f20c00c010f22c0ea00100800"))
        # PM at 0x081000 (0008:1000): 10x NOP; HLT
        self._write_code(0x081000, b"\x90" * 10 + b"\xf4")

        self.lib.pc98_run(self.m, 0x0000, 0x3000, 8)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.cs, 0x0008)
        ip_mid = regs.ip
        self.lib.pc98_run_continue(self.m, 2)
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.cs, 0x0008)
        self.assertEqual(regs.ip, ip_mid + 2)

    def test_v86_int_roundtrip_nonzero_cs_base(self):
        # GDT at 0x1000: 0x08=16-bit code(base 0x080000), 0x10=16-bit data(base 0), 0x18=386 TSS(base 0x9000)
        gdt = bytearray(32)
        gdt[8:16] = bytes.fromhex("ffff0000089b0000")
        gdt[16:24] = bytes.fromhex("ffff000000920000")
        gdt[24:32] = bytes.fromhex("ffff009000890000")
        self._write_code(0x1000, bytes(gdt))
        tss = bytearray(104)
        tss[4:8] = (0x8000).to_bytes(4, "little")
        tss[8:10] = (0x10).to_bytes(2, "little")
        self._write_code(0x9000, bytes(tss))
        # IDT at 0x4000: gate 0x30 -> 0x08:0x5000 (32-bit int gate, DPL=3: 0xEE)
        idt = bytearray(0x40 * 8)
        off = 0x30 * 8
        idt[off:off + 8] = bytes.fromhex("0050080000ee0000")
        # Leave INT 2Fh's gate empty and let the monitor handle #GP.
        off = 13 * 8
        idt[off:off + 8] = bytes.fromhex("20500800008e0000")
        self._write_code(0x4000, bytes(idt))
        # PM handler at 0x085000 (0008:5000): push eax; pop eax; iretd (tests apply_pm_ss_fixup + continue)
        self._write_code(0x085000, bytes.fromhex("6650665866cf"))
        # #GP must report the INT 2Fh IDT error code and the faulting IP (2).
        # Mark success in BX only if both fields match.
        self._write_code(0x085020, bytes.fromhex(
            "6658 3d7a01 750b 89e5 837e0002 7503 bbefbe f4"
        ))
        # V86 code: int 0x30; int 0x2f; mov ax, 0x4321; hlt
        self._write_code(0x10000, bytes.fromhex("cd30cd2fb82143f4"))
        # Initial IRETD frame at 0x7000 to enter V86 at 1000:0000
        frame = bytearray()
        for val in (0x0000, 0x1000, 0x00023002, 0x0200, 0x2000, 0x0000, 0x0000, 0x0000, 0x0000):
            frame += val.to_bytes(4, "little")
        self._write_code(0x7000, bytes(frame))
        self._write_code(0x2000, (31).to_bytes(2, "little") + (0x1000).to_bytes(4, "little"))
        self._write_code(0x2010, (0x1FF).to_bytes(2, "little") + (0x4000).to_bytes(4, "little"))
        # RM at 0000:3000 -> lgdt; lidt; mov cr0, PE=1; jmp 0x08:0x3020
        self._write_code(0x3000, bytes.fromhex("31c08ed80f011600200f011e10200f20c00c010f22c0ea20300800"))
        # PM at 0x083020 (0008:3020): ltr 0x18; ss=0x10; sp=0x7000; iretd
        self._write_code(0x083020, bytes.fromhex("b818000f00d8b810008ed0bc007066cf"))

        self.lib.pc98_run(self.m, 0x0000, 0x3000, 2000)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.cs, 0x0008)
        self.assertEqual(regs.bx, 0xBEEF)

    def test_consecutive_contributory_exceptions(self):
        """Regression: Unicorn's UC_HOOK_INTR leaves env->old_exception set,
        which would escalate a second contributory exception (#DE/#GP) to #DF (0x08).
        Verify five consecutive #DE exceptions all route to IVT[0], never IVT[8]."""
        # IVT[0] (#DE) -> 0000:2000: inc bx; push bp; mov bp, sp; add word ptr [bp+2], 2; pop bp; iret
        self._write_code(0x0000, (0x2000).to_bytes(2, "little") + (0x0000).to_bytes(2, "little"))
        self._write_code(0x2000, bytes.fromhex("435589e5834602025dcf"))
        # IVT[8] (#DF) -> 0000:2020: mov cx, 0xBAD0; hlt
        self._write_code(0x0020, (0x2020).to_bytes(2, "little") + (0x0000).to_bytes(2, "little"))
        self._write_code(0x2020, bytes.fromhex("b9d0baf4"))
        # Code at 0000:1000: xor ax,ax; xor bx,bx; xor cx,cx; mov sp,0x4000; 5x (div ax); hlt
        self._write_code(0x1000, bytes.fromhex("31c031db31c9bc0040" + "f7f0" * 5 + "f4"))
        self.lib.pc98_run(self.m, 0x0000, 0x1000, 5000)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.bx, 5)
        self.assertEqual(regs.cx, 0)

    def test_dma_write_invalidates_tb_cache(self):
        """Regression: FDD DMA (uc_mem_write) must invalidate QEMU's JIT TB
        cache so overwritten code pages do not execute stale translated blocks."""
        # 1. Execute 2000:0000 containing `mov ax, 0x5678; hlt` to populate TB cache.
        self._write_code(0x20000, bytes.fromhex("b87856f4"))
        self.lib.pc98_run(self.m, 0x2000, 0x0000, 100)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.ax, 0x5678)

        # 2. Build a minimal 1-sector D88 whose C=0,H=0,R=1 payload is `mov ax, 0x1234; hlt`.
        payload = bytes.fromhex("b83412f4") + bytes(512 - 4)
        sec_hdr = struct.pack("<BBBBHBB6sH", 0, 0, 1, 2, 1, 0, 0, b"\x00" * 6, 512)
        hdr = bytearray(0x2B0)
        struct.pack_into("<I", hdr, 0x1C, 0x2B0 + len(sec_hdr) + len(payload))
        struct.pack_into("<I", hdr, 0x20, 0x2B0)
        with tempfile.TemporaryDirectory() as tmp:
            d88_path = os.path.join(tmp, "dma_tb.d88")
            with open(d88_path, "wb") as f:
                f.write(hdr)
                f.write(sec_hdr)
                f.write(payload)
            self.assertEqual(self.lib.pc98_swap_media(self.m, 1, d88_path.encode()), 0)

            # 3. Program DMAC ch2 for 512-byte write-to-memory at phys 0x20000.
            for port, val in (
                (0x19, 0x00),  # clear flip-flop
                (0x09, 0x00),  # ch2 addr low
                (0x09, 0x00),  # ch2 addr high
                (0x23, 0x02),  # ch2 page 0x02 -> 0x20000
                (0x0B, 0xFF),  # ch2 count low (511)
                (0x0B, 0x01),  # ch2 count high
                (0x17, 0x46),  # single mode, write-to-mem (0x04), ch2
                (0x15, 0x02),  # unmask ch2
            ):
                self.lib.pc98_port_out(self.m, port, val, 1)

            # 4. Enable FDC 1MB mode (0xBE=1), motor/ready (0x94=0x98), and issue READ DATA.
            self.lib.pc98_port_out(self.m, 0xBE, 0x01, 1)
            self.lib.pc98_port_out(self.m, 0x94, 0x98, 1)
            for val in (0x46, 0x00, 0x00, 0x00, 0x01, 0x02, 0x01, 0x1B, 0xFF):
                self.lib.pc98_port_out(self.m, 0x92, val, 1)

            self.lib.pc98_debug_read.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            row = (ctypes.c_uint32 * 16)()
            self.assertEqual(self.lib.pc98_debug_read(self.m, row, 1), 1)
            self.assertEqual(row[4:9], [7, 0x20000, 6, 512, 0x02010000])
            got = (ctypes.c_uint8 * 4)()
            self.lib.pc98_mem_read(self.m, 0x20000, got, 4)
            self.assertEqual(bytes(got), bytes.fromhex("b83412f4"))

        # 5. Re-execute 2000:0000 and verify it runs the DMA-loaded code, not stale TB.
        self.lib.pc98_run(self.m, 0x2000, 0x0000, 100)
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.ax, 0x1234)

    def test_tvram_fullwidth_consecutive_pair_renders_right_half(self):
        """Regression: Apps writing fullwidth kanji directly to TVRAM (e.g. MAOIX)
        often write identical 16-bit codes in both cells without setting bit 7.
        Verify cell 2 of a pair renders the right half, and a 2nd consecutive
        copy starts a fresh left/right pair."""
        foff = 0x1800 + (0x24 - 0x21) * 0xC00 + (0x4E - 0x20) * 32
        font = bytearray(foff + 32)
        font[foff:foff + 16] = b"\xFF" * 16
        font[foff + 16:foff + 32] = b"\xAA" * 16
        fbuf = (ctypes.c_uint8 * len(font))(*font)
        self.lib.pc98_load_font(self.m, fbuf, len(font))

        # Write two consecutive copies of 4E04h (no bit 7) at cols 1..4 on row 0.
        self._write_code(0xA0000, b"\x20\x00" + b"\x04\x4E" * 4)
        self._write_code(0xA2000, b"\xE1\x00" * 5)

        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 1)

        def col_byte(col):
            b = 0
            for px in range(8):
                idx = (col * 8 + px) * 3
                if rgb[idx] or rgb[idx + 1] or rgb[idx + 2]:
                    b |= 0x80 >> px
            return b

        self.assertEqual([col_byte(1), col_byte(2), col_byte(3), col_byte(4)],
                         [0xFF, 0xAA, 0xFF, 0xAA])

        # Sumire-style: fullwidth left cell followed by 0x0020 space in right cell.
        self._write_code(0xA0000 + 80 * 2, b"\x04\x4E\x20\x00\x20\x00")
        self._write_code(0xA2000 + 80 * 2, b"\xE1\x00" * 3)
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 1)

        def row1_col_byte(col):
            b = 0
            for px in range(8):
                idx = ((16 * 640) + col * 8 + px) * 3
                if rgb[idx] or rgb[idx + 1] or rgb[idx + 2]:
                    b |= 0x80 >> px
            return b

        self.assertEqual([row1_col_byte(0), row1_col_byte(1), row1_col_byte(2)],
                         [0xFF, 0xAA, 0x00])

    def test_swap_media_japanese_and_space_path(self):
        """UTF-8 paths with Japanese text and spaces must mount on Windows too."""
        sec_hdr = struct.pack("<BBBBHBB6sH", 0, 0, 1, 2, 1, 0, 0, b"\x00" * 6, 512)
        payload = b"\x5A" * 512
        hdr = bytearray(0x2B0)
        struct.pack_into("<I", hdr, 0x1C, 0x2B0 + len(sec_hdr) + len(payload))
        struct.pack_into("<I", hdr, 0x20, 0x2B0)
        with tempfile.TemporaryDirectory() as tmp:
            sub = os.path.join(tmp, "【PC98】テスト ディスク")
            os.mkdir(sub)
            d88_path = os.path.join(sub, "ゼビウス 体験版.D88")
            with open(d88_path, "wb") as f:
                f.write(hdr)
                f.write(sec_hdr)
                f.write(payload)
            self.assertEqual(
                self.lib.pc98_swap_media(self.m, 1, d88_path.encode("utf-8")), 0)
            self.assertEqual(self.lib.pc98_fdc_get_write_protect(self.m), 1)
            self.assertEqual(self.lib.pc98_swap_media(self.m, 1, None), 0)

    def test_raw_hdm_without_bpb_falls_back_by_size(self):
        """Standard-sized raw .HDM images (e.g. 2HD 1,261,568B) with a
        non-DOS/proprietary IPL header must still load via size fallback."""
        self.lib.pc98_fdc_load_raw.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint16), ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint16),
        ]
        self.lib.pc98_fdc_load_raw.restype = ctypes.c_int
        self.lib.pc98_fdc_get_sector.argtypes = [
            ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
            ctypes.c_char_p, ctypes.c_uint32,
        ]
        self.lib.pc98_fdc_get_sector.restype = ctypes.c_int

        bps, spt, heads, cyls = 1024, 8, 2, 77
        total = cyls * heads * spt
        img = bytearray(total * bps)
        for idx in range(total):
            struct.pack_into("<I", img, idx * bps, idx + 0x2000)
        # Non-DOS proprietary IPL header (like ARTDINK 2HD) with invalid BPB
        img[0:20] = b"\xEB\x4E\x90ARTDINK 2HD\x00\x00\x80\x00\x0A\x04"

        out_bps = ctypes.c_uint16()
        out_spt = ctypes.c_uint8()
        out_heads = ctypes.c_uint8()
        out_cyls = ctypes.c_uint16()
        rc = self.lib.pc98_fdc_load_raw(
            self.m, bytes(img), len(img),
            ctypes.byref(out_bps), ctypes.byref(out_spt),
            ctypes.byref(out_heads), ctypes.byref(out_cyls),
        )
        self.assertEqual(rc, 0)
        self.assertEqual((out_bps.value, out_spt.value, out_heads.value, out_cyls.value),
                         (1024, 8, 2, 77))

        sec = ctypes.create_string_buffer(1024)
        self.assertEqual(self.lib.pc98_fdc_get_sector(self.m, 0, 0, 1, sec, 1024), 1024)
        self.assertEqual(sec.raw[:14], b"\xEB\x4E\x90ARTDINK 2HD")
        self.assertEqual(self.lib.pc98_fdc_get_sector(self.m, 76, 1, 8, sec, 1024), 1024)
        self.assertEqual(struct.unpack("<I", sec.raw[:4])[0], total - 1 + 0x2000)

        with tempfile.TemporaryDirectory() as tmp:
            hdm_path = os.path.join(tmp, "custom_ipl.HDM")
            with open(hdm_path, "wb") as f:
                f.write(img)
            self.assertEqual(
                self.lib.pc98_swap_media(self.m, 1, hdm_path.encode("utf-8")), 0)
            self.assertEqual(self.lib.pc98_swap_media(self.m, 1, None), 0)

        # Unknown size with invalid BPB must still be rejected.
        bad = bytearray(12345)
        struct.pack_into("<H", bad, 0x0B, 999)
        self.assertEqual(
            self.lib.pc98_fdc_load_raw(self.m, bytes(bad), len(bad), None, None, None, None),
            -1)

    def test_fdd_eject_keeps_drive_attached(self):
        """Ejecting media must not clear the attached-drive map (DISK_EQUIP)."""
        self.lib.pc98_fdc_get_drives_mask.argtypes = [ctypes.c_void_p]
        self.lib.pc98_fdc_get_drives_mask.restype = ctypes.c_uint32
        self.lib.pc98_fdc_set_drives_mask.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.lib.pc98_fdc_set_drives_mask(self.m, 0x3)
        sec_hdr = struct.pack("<BBBBHBB6sH", 0, 0, 1, 2, 1, 0, 0, b"\x00" * 6, 512)
        payload = b"\x5A" * 512
        hdr = bytearray(0x2B0)
        struct.pack_into("<I", hdr, 0x1C, 0x2B0 + len(sec_hdr) + len(payload))
        struct.pack_into("<I", hdr, 0x20, 0x2B0)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "fdd.d88")
            with open(path, "wb") as f:
                f.write(hdr)
                f.write(sec_hdr)
                f.write(payload)
            for drv in (1, 2):
                self.assertEqual(self.lib.pc98_swap_media(self.m, drv, path.encode()), 0)
                self.assertEqual(self.lib.pc98_fdc_get_drives_mask(self.m), 0x3)
                self.assertEqual(self.lib.pc98_swap_media(self.m, drv, None), 0)
                self.assertEqual(self.lib.pc98_fdc_get_drives_mask(self.m), 0x3)

    def test_fdd_write_protect_and_deferred_save(self):
        """#73: Mounted FDD images default to write-protected; disabling WP
        buffers writes in memory (dirty=1) until pc98_fdc_save_file() flushes."""
        orig_payload = b"\xAA" * 512
        new_payload = b"MODIFIED" + b"\x55" * (512 - 8)
        sec_hdr = struct.pack("<BBBBHBB6sH", 0, 0, 1, 2, 1, 0, 0, b"\x00" * 6, 512)
        hdr = bytearray(0x2B0)
        struct.pack_into("<I", hdr, 0x1C, 0x2B0 + len(sec_hdr) + len(orig_payload))
        struct.pack_into("<I", hdr, 0x20, 0x2B0)
        with tempfile.TemporaryDirectory() as tmp:
            d88_path = os.path.join(tmp, "wp_test.d88")
            with open(d88_path, "wb") as f:
                f.write(hdr)
                f.write(sec_hdr)
                f.write(orig_payload)

            self.assertEqual(self.lib.pc98_swap_media(self.m, 1, d88_path.encode()), 0)
            self.assertEqual(self.lib.pc98_fdc_get_write_protect(self.m), 1)
            self.assertEqual(self.lib.pc98_fdc_is_dirty(self.m), 0)

            self._write_code(0x20000, new_payload)
            self.lib.pc98_port_out(self.m, 0xBE, 0x01, 1)
            self.lib.pc98_port_out(self.m, 0x94, 0x98, 1)

            def run_fdc_write():
                for port, val in (
                    (0x19, 0x00), (0x09, 0x00), (0x09, 0x00), (0x23, 0x02),
                    (0x0B, 0xFF), (0x0B, 0x01), (0x17, 0x4A), (0x15, 0x02),
                ):
                    self.lib.pc98_port_out(self.m, port, val, 1)
                for val in (0x45, 0x00, 0x00, 0x00, 0x01, 0x02, 0x01, 0x1B, 0xFF):
                    self.lib.pc98_port_out(self.m, 0x92, val, 1)
                return [self.lib.pc98_port_in(self.m, 0x92, 1) for _ in range(7)]

            # 1. With WP ON (default): WRITE DATA returns ST0=0x40, ST1=0x02 and leaves clean.
            res_wp = run_fdc_write()
            self.assertEqual(res_wp[0] & 0xC0, 0x40)
            self.assertEqual(res_wp[1] & 0x02, 0x02)
            self.assertEqual(self.lib.pc98_fdc_is_dirty(self.m), 0)

            # 2. With WP OFF: WRITE DATA succeeds in memory (dirty=1), file still unchanged.
            self.lib.pc98_fdc_set_write_protect(self.m, 0)
            self.assertEqual(self.lib.pc98_fdc_get_write_protect(self.m), 0)
            res_ok = run_fdc_write()
            self.assertEqual(res_ok[0] & 0xC0, 0x00)
            self.assertEqual(self.lib.pc98_fdc_is_dirty(self.m), 1)
            with open(d88_path, "rb") as f:
                self.assertEqual(f.read()[0x2B0 + 16:], orig_payload)

            # 3. pc98_fdc_save_file() persists dirty sectors and clears dirty flag.
            self.assertEqual(self.lib.pc98_fdc_save_file(self.m, None), 0)
            self.assertEqual(self.lib.pc98_fdc_is_dirty(self.m), 0)
            with open(d88_path, "rb") as f:
                self.assertEqual(f.read()[0x2B0 + 16:], new_payload)

    def test_realtime_pit_irq0_paces_240hz_by_wall_clock(self):
        import time

        class Pc98Config(ctypes.Structure):
            _fields_ = [
                ("ext_mib", ctypes.c_uint32),
                ("a20_enabled", ctypes.c_int),
                ("gdc_vsync", ctypes.c_int),
                ("gdc_vsync_period", ctypes.c_int),
                ("timer_irq", ctypes.c_int),
                ("timer_cpu_hz", ctypes.c_uint32),
                ("ide_present", ctypes.c_int),
                ("pp1284_present", ctypes.c_int),
                ("prt_ready", ctypes.c_int),
                ("gfx_enabled", ctypes.c_int),
                ("log_ports", ctypes.c_int),
                ("fd_drives_mask", ctypes.c_uint32),
                ("machine_model", ctypes.c_int),
            ]

        self.lib.pc98_config_default.argtypes = [ctypes.c_void_p]
        cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 2
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            # INT 08h handler at 0000:1000: inc word [0300h]; mov al, 20h; out 0, al; iret
            handler = bytes([
                0x50,
                0x2E, 0xFF, 0x06, 0x00, 0x03,
                0xB0, 0x20, 0xE6, 0x00,
                0x58, 0xCF,
            ])
            self.lib.pc98_mem_write(m, 0x1000, handler, len(handler))
            self.lib.pc98_mem_write(m, 0x0020, struct.pack("<HH", 0x1000, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x0300, b"\x00\x00", 2)
            # Loop at 0000:2000: sti; jmp $
            self.lib.pc98_mem_write(m, 0x2000, bytes([0xFB, 0xEB, 0xFE]), 3)
            # Program PIT ch.0 divisor 0x2800 (240 Hz -> ~4.17 ms) and unmask IRQ0
            self.lib.pc98_port_out(m, 0x77, 0x36, 1)
            self.lib.pc98_port_out(m, 0x71, 0x00, 1)
            self.lib.pc98_port_out(m, 0x71, 0x28, 1)
            self.lib.pc98_port_out(m, 0x02, 0xFE, 1)

            self.lib.pc98_run(m, 0x0000, 0x2000, 10000)
            deadline = time.monotonic() + 0.030
            while time.monotonic() < deadline:
                self.lib.pc98_run_continue(m, 50000)
                time.sleep(0.001)

            buf = (ctypes.c_uint8 * 2)()
            self.lib.pc98_mem_read(m, 0x0300, buf, 2)
            ticks = int.from_bytes(bytes(buf), "little")
            # ~30 ms at 240 Hz should be ~7 ticks (allow 3..15)
            self.assertGreaterEqual(ticks, 3)
            self.assertLessEqual(ticks, 15)
        finally:
            self.lib.pc98_destroy(m)

    def test_opna_mix_api_accepts_fm_and_ssg_percent(self):
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_set_opna_mix.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        self.lib.pc98_set_opna_mix.restype = None
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)
        self.lib.pc98_set_opna_mix(self.m, 200, 50)
        self.lib.pc98_set_opna_mix(self.m, -10, 5000)

    def test_gvram_200line_scanlines_blank_odd_rows(self):
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        # Enable 200-line mode (port 0x68 command 0x09) and digital palette 0xFF
        self.lib.pc98_port_out(self.m, 0x68, 0x09, 1)
        self.lib.pc98_port_out(self.m, 0x6A, 0x00, 1)
        self.lib.pc98_port_out(self.m, 0xA8, 0x77, 1)
        self.lib.pc98_port_out(self.m, 0xAA, 0x77, 1)
        self.lib.pc98_port_out(self.m, 0xAC, 0x77, 1)
        self.lib.pc98_port_out(self.m, 0xAE, 0x77, 1)
        # Set first 8 pixels of row 0 in plane 0 (0xA8000)
        self.lib.pc98_mem_write(self.m, 0xA8000, b"\xFF", 1)

        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 2),
            640 * 400 * 3,
        )
        self.assertNotEqual(bytes(buf[0:3]), b"\x00\x00\x00")
        self.assertEqual(bytes(buf[640 * 3:640 * 3 + 3]), bytes(buf[0:3]))

        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 2 | 0x200),
            640 * 400 * 3,
        )
        self.assertNotEqual(bytes(buf[0:3]), b"\x00\x00\x00")
        self.assertEqual(bytes(buf[640 * 3:640 * 3 + 3]), b"\x00\x00\x00")

    def test_pic_ocw3_irr_isr_readback(self):
        class Pc98Config(ctypes.Structure):
            _fields_ = [
                ("ext_mib", ctypes.c_uint32),
                ("a20_enabled", ctypes.c_int),
                ("gdc_vsync", ctypes.c_int),
                ("gdc_vsync_period", ctypes.c_int),
                ("timer_irq", ctypes.c_int),
                ("timer_cpu_hz", ctypes.c_uint32),
                ("ide_present", ctypes.c_int),
                ("pp1284_present", ctypes.c_int),
                ("prt_ready", ctypes.c_int),
                ("gfx_enabled", ctypes.c_int),
                ("log_ports", ctypes.c_int),
                ("fd_drives_mask", ctypes.c_uint32),
                ("machine_model", ctypes.c_int),
            ]

        self.lib.pc98_config_default.argtypes = [ctypes.c_void_p]
        cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 1
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            # Default after reset: reading 00h/08h returns IRR (0x00, not 0xFF).
            self.assertEqual(self.lib.pc98_port_in(m, 0x00, 1), 0x00)
            self.assertEqual(self.lib.pc98_port_in(m, 0x08, 1), 0x00)

            # OCW3 0Bh selects ISR; 0Ah selects IRR.
            self.lib.pc98_port_out(m, 0x00, 0x0B, 1)
            self.lib.pc98_port_out(m, 0x08, 0x0B, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x00, 1), 0x00)
            self.assertEqual(self.lib.pc98_port_in(m, 0x08, 1), 0x00)

            # Trigger IRQ13 (slave IR5 -> INT 15h) with a stub that skips EOI (just IRET).
            self.lib.pc98_mem_write(m, 0x1000, bytes([0xCF]), 1)
            self.lib.pc98_mem_write(m, 0x15 * 4, struct.pack("<HH", 0x1000, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x2000, bytes([0xFB, 0xEB, 0xFE]), 3)
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)  # unmask IR7 cascade
            self.lib.pc98_port_out(m, 0x0A, 0xDF, 1)  # unmask slave IR5
            self.lib.pc98_port_out(m, 0x7FDF, 0x93, 1)  # mouse IRQ gate open

            # Run long enough for 120Hz mouse tick (at 8MHz -> ~66,667 instructions)
            self.lib.pc98_run(m, 0x0000, 0x2000, 120000)

            # Slave ISR should have bit 5 (0x20), Master ISR should have cascade bit 7 (0x80)
            self.lib.pc98_port_out(m, 0x08, 0x0B, 1)
            self.lib.pc98_port_out(m, 0x00, 0x0B, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x08, 1) & 0x20, 0x20)
            self.assertEqual(self.lib.pc98_port_in(m, 0x00, 1) & 0x80, 0x80)

            # Slave EOI clears slave IR5 in-service; OCW3 0Ah reads IRR == 0x00
            self.lib.pc98_port_out(m, 0x08, 0x20, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x08, 1) & 0x20, 0x00)
            self.lib.pc98_port_out(m, 0x00, 0x0A, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x00, 1), 0x00)
        finally:
            self.lib.pc98_destroy(m)

    def test_opna_irq12_resets_and_refires_across_io_within_chunk(self):
        import time

        class Pc98Config(ctypes.Structure):
            _fields_ = [
                ("ext_mib", ctypes.c_uint32),
                ("a20_enabled", ctypes.c_int),
                ("gdc_vsync", ctypes.c_int),
                ("gdc_vsync_period", ctypes.c_int),
                ("timer_irq", ctypes.c_int),
                ("timer_cpu_hz", ctypes.c_uint32),
                ("ide_present", ctypes.c_int),
                ("pp1284_present", ctypes.c_int),
                ("prt_ready", ctypes.c_int),
                ("gfx_enabled", ctypes.c_int),
                ("log_ports", ctypes.c_int),
                ("fd_drives_mask", ctypes.c_uint32),
                ("machine_model", ctypes.c_int),
            ]

        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_config_default.argtypes = [ctypes.c_void_p]
        cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 1
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.assertEqual(self.lib.pc98_enable_opna(m), 0)
            # Install a minimal INT 14h stub (just IRET) and loop (STI; JMP $)
            self.lib.pc98_mem_write(m, 0x1000, bytes([0xCF]), 1)
            self.lib.pc98_mem_write(m, 0x14 * 4, struct.pack("<HH", 0x1000, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x2000, bytes([0xFB, 0xEB, 0xFE]), 3)
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)  # unmask IR7 cascade
            self.lib.pc98_port_out(m, 0x0A, 0xEF, 1)  # unmask slave IR4 (OPNA)

            # Fast Timer A (~18 us) enabled + IRQ enabled
            for reg, val in ((0x24, 0xFF), (0x25, 0x03), (0x27, 0x3F)):
                self.lib.pc98_port_out(m, 0x188, reg, 1)
                self.lib.pc98_port_out(m, 0x18A, val, 1)

            time.sleep(0.002)
            # First run delivers INT 14h; m->opna_irq_level becomes 1
            self.lib.pc98_run(m, 0x0000, 0x2000, 10)

            # Simulate INT 14h resetting Timer A (27h=3Fh -> irq 1->0), then another OPNA
            # write after Timer A expires again (0->1) before the next opna_advance_machine
            self.lib.pc98_port_out(m, 0x188, 0x27, 1)
            self.lib.pc98_port_out(m, 0x18A, 0x3F, 1)
            time.sleep(0.002)
            self.lib.pc98_port_out(m, 0x188, 0x28, 1)
            self.lib.pc98_port_out(m, 0x18A, 0x00, 1)

            # Slave IRR (08h with OCW3 0Ah) must have bit 4 (0x10) pending
            self.lib.pc98_port_out(m, 0x08, 0x0A, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x08, 1) & 0x10, 0x10)
        finally:
            self.lib.pc98_destroy(m)

    def test_opna_irq12_does_not_refire_after_early_eoi_while_level_high(self):
        import time

        class Pc98Config(ctypes.Structure):
            _fields_ = [
                ("ext_mib", ctypes.c_uint32),
                ("a20_enabled", ctypes.c_int),
                ("gdc_vsync", ctypes.c_int),
                ("gdc_vsync_period", ctypes.c_int),
                ("timer_irq", ctypes.c_int),
                ("timer_cpu_hz", ctypes.c_uint32),
                ("ide_present", ctypes.c_int),
                ("pp1284_present", ctypes.c_int),
                ("prt_ready", ctypes.c_int),
                ("gfx_enabled", ctypes.c_int),
                ("log_ports", ctypes.c_int),
                ("fd_drives_mask", ctypes.c_uint32),
                ("machine_model", ctypes.c_int),
            ]

        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_config_default.argtypes = [ctypes.c_void_p]
        cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 1
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.assertEqual(self.lib.pc98_enable_opna(m), 0)
            # INT 14h stub that counts entries in [0x3000], sends early EOI, and does NOT reset Timer A.
            # inc word [0x3000]; mov al, 0x20; out 0x08, al; out 0x00, al; iret
            stub = bytes([0xFF, 0x06, 0x00, 0x30, 0xB0, 0x20, 0xE6, 0x08, 0xE6, 0x00, 0xCF])
            self.lib.pc98_mem_write(m, 0x1000, stub, len(stub))
            self.lib.pc98_mem_write(m, 0x14 * 4, struct.pack("<HH", 0x1000, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x3000, bytes([0, 0]), 2)
            self.lib.pc98_mem_write(m, 0x2000, bytes([0xFB, 0xEB, 0xFE]), 3)
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)  # unmask IR7 cascade
            self.lib.pc98_port_out(m, 0x0A, 0xEF, 1)  # unmask slave IR4 (OPNA)

            for reg, val in ((0x24, 0xFF), (0x25, 0x03), (0x27, 0x3F)):
                self.lib.pc98_port_out(m, 0x188, reg, 1)
                self.lib.pc98_port_out(m, 0x18A, val, 1)

            time.sleep(0.002)
            self.lib.pc98_run(m, 0x0000, 0x2000, 5000)

            cnt = (ctypes.c_uint8 * 2)()
            self.lib.pc98_mem_read(m, 0x3000, cnt, 2)
            entries = cnt[0] | (cnt[1] << 8)
            self.assertEqual(entries, 1, f"INT 14h re-fired {entries} times while OPNA IRQ stayed high")
        finally:
            self.lib.pc98_destroy(m)

    def test_soft_reset_port_f0_exits_protected_mode(self):
        m = self._make_vsync_machine()
        try:
            # Build a minimal GDT at 0x0500: null, 16-bit code base 0 limit 64K, data base 0 limit 64K
            gdt = (
                struct.pack("<HHHH", 0, 0, 0, 0)
                + struct.pack("<HHHH", 0xFFFF, 0x0000, 0x9A00, 0x0000)
                + struct.pack("<HHHH", 0xFFFF, 0x0000, 0x9200, 0x0000)
            )
            gdtr = struct.pack("<HI", len(gdt) - 1, 0x0500)
            self.lib.pc98_mem_write(m, 0x0500, gdt, len(gdt))
            self.lib.pc98_mem_write(m, 0x0520, gdtr, len(gdtr))

            # Code at 0x0000:1000:
            #   cli
            #   lgdt [0x0520]
            #   smsw ax; or ax, 1; lmsw ax
            #   out 0xF0, al   ; CPU reset while CR0.PE=1
            #   hlt
            code = bytes([
                0xFA,                               # cli
                0x0F, 0x01, 0x16, 0x20, 0x05,       # lgdt [0x0520]
                0x0F, 0x01, 0xE0,                   # smsw ax
                0x0D, 0x01, 0x00,                   # or ax, 1
                0x0F, 0x01, 0xF0,                   # lmsw ax
                0xE6, 0xF0,                         # out 0xF0, al
                0xF4,                               # hlt
            ])
            self.lib.pc98_mem_write(m, 0x1000, code, len(code))
            # Put a harmless HLT at FFFF:0000 (0xFFFF0) or check regs right after soft reset
            self.lib.pc98_run(m, 0x0000, 0x1000, 20)

            mode = Pc98Mode()
            self.lib.pc98_get_mode(m, ctypes.byref(mode))
            self.assertFalse(mode.is_pm, f"CR0.PE should be cleared after out 0xF0, got CR0={mode.cr0:#x}")
            regs = Pc98Regs()
            self.lib.pc98_get_regs(m, ctypes.byref(regs))
            self.assertEqual((regs.cs, regs.ip), (0xFFFF, 0x0000))
        finally:
            self.lib.pc98_destroy(m)

    def test_port_33_bit3_reports_400_line_crt_on_analog_models(self):
        v = self.lib.pc98_port_in(self.m, 0x33, 1)
        self.assertTrue(
            v & 0x08,
            f"port 0x33 bit 3 should be set for 400-line CRT model, got {v:#x}",
        )

    def test_gdc_figd_routes_planes_from_ead_high_bits(self):
        # PC-98 graphics GDC EAD bits 15:14 select B/R/G/I plane:
        # 0x4000->B(A8000), 0x8000->R(B0000), 0xC000->G(B8000), 0x0000->I(E0000)
        bases = (0xA8000, 0xB0000, 0xB8000, 0xE0000)
        for ead, target in (
            (0x4000, 0xA8000),
            (0x8000, 0xB0000),
            (0xC000, 0xB8000),
            (0x0000, 0xE0000),
        ):
            zero = bytes(1)
            for b in bases:
                self.lib.pc98_mem_write(self.m, b, zero, 1)
            # PRAM[8..9] = 0xFFFF (solid pattern)
            self.lib.pc98_port_out(self.m, 0xA2, 0x78, 1)
            self.lib.pc98_port_out(self.m, 0xA0, 0xFF, 1)
            self.lib.pc98_port_out(self.m, 0xA0, 0xFF, 1)
            # WDAT mod=3 (SET)
            self.lib.pc98_port_out(self.m, 0xA2, 0x23, 1)
            # CSRW = ead, dad = 0
            self.lib.pc98_port_out(self.m, 0xA2, 0x49, 1)
            self.lib.pc98_port_out(self.m, 0xA0, ead & 0xFF, 1)
            self.lib.pc98_port_out(self.m, 0xA0, (ead >> 8) & 0xFF, 1)
            self.lib.pc98_port_out(self.m, 0xA0, 0x00, 1)
            # FIGS (single dot) + FIGD
            self.lib.pc98_port_out(self.m, 0xA2, 0x4C, 1)
            self.lib.pc98_port_out(self.m, 0xA0, 0x00, 1)
            self.lib.pc98_port_out(self.m, 0xA2, 0x6C, 1)
            for b in bases:
                buf = (ctypes.c_uint8 * 1)()
                self.lib.pc98_mem_read(self.m, b, buf, 1)
                expected = 0x80 if b == target else 0x00
                self.assertEqual(
                    buf[0],
                    expected,
                    f"EAD={ead:#06x}: plane {b:#x} got {buf[0]:#x}, expected {expected:#x}",
                )

    def test_gdc_figd_masks_dc_to_14_bits(self):
        # Clear first row of B plane (y=0, x=0..15)
        self.lib.pc98_mem_write(self.m, 0xA8000, bytes(2), 2)
        # PRAM[8..9] = 0xFFFF (solid pattern)
        self.lib.pc98_port_out(self.m, 0xA2, 0x78, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0xFF, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0xFF, 1)
        # WDAT mod=3 (SET)
        self.lib.pc98_port_out(self.m, 0xA2, 0x23, 1)
        # CSRW = 0x4000 (B plane, x=0, y=0)
        self.lib.pc98_port_out(self.m, 0xA2, 0x49, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0x00, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0x40, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0x00, 1)
        # FIGS: line (0x08), DIR=1 (right), DC=0x4004 (bit 14 set, low 14 bits = 4 -> 5 px)
        self.lib.pc98_port_out(self.m, 0xA2, 0x4C, 1)
        for p in (0x09, 0x04, 0x40, 0xFC, 0xFF, 0xF8, 0xFF, 0x00, 0x00):
            self.lib.pc98_port_out(self.m, 0xA0, p, 1)
        self.lib.pc98_port_out(self.m, 0xA2, 0x6C, 1)
        buf = (ctypes.c_uint8 * 2)()
        self.lib.pc98_mem_read(self.m, 0xA8000, buf, 2)
        self.assertEqual(
            (buf[0], buf[1]),
            (0xF8, 0x00),
            f"expected 5 pixels (0xF8, 0x00), got ({buf[0]:#x}, {buf[1]:#x})",
        )

    def _egc_registers(self, values):
        self.lib.pc98_port_out(self.m, 0x6A, 0x07, 1)
        self.lib.pc98_port_out(self.m, 0x6A, 0x05, 1)
        self.lib.pc98_port_out(self.m, 0x7C, 0x80, 1)
        for port, value in zip(range(0x4A0, 0x4B0, 2), values, strict=True):
            self.lib.pc98_port_out(self.m, port, value, 2)

    def _egc_guest(self, body, segment=0x1000):
        # DS=A800h; execute real guest VRAM accesses so Unicorn invokes its hooks.
        self._write_code(segment << 4, b"\xb8\x00\xa8\x8e\xd8" + body + b"\xf4")
        self.lib.pc98_run(self.m, segment, 0, 100)

    def _read_video_word(self, address):
        word = (ctypes.c_uint8 * 2)()
        self.lib.pc98_mem_read(self.m, address, word, 2)
        return int.from_bytes(word, "little")

    def test_egc_foreground_mask_and_length(self):
        self._egc_registers((0xFFF2, 0x4000, 0x1000, 0x0F, 0xFFFF, 0, 0, 2))
        self._egc_guest(bytes.fromhex("c7 06 00 00 00 00"))
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        for address, expected in ((0xA8000, 0xE0), (0xB0000, 0),
                                  (0xB8000, 0xE0), (0xE0000, 0xE0)):
            self.assertEqual(self._read_video_word(address), expected)

    def test_egc_vram_source_carries_across_words(self):
        for address, word in ((0xA8000, 0x0180), (0xB0000, 0x0001),
                              (0xB8000, 0x8000), (0xE0000, 0xaaaa)):
            self._write_code(address, word.to_bytes(2, "little"))
        self._egc_registers((0xFFF0, 0, 0x08F0, 0, 0xFFFF, 0, 0x10, 15))
        # Two read/write pairs. A one-dot destination offset spills into word 2.
        self._egc_guest(bytes.fromhex("a1 00 00 a3 10 00 a1 02 00 a3 12 00"))
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        for address, head, tail in ((0xA8000, 0x0040, 0x80), (0xB0000, 0x8000, 0),
                                    (0xB8000, 0x4000, 0), (0xE0000, 0x5555, 0)):
            with self.subTest(plane=address):
                self.assertEqual(self._read_video_word(address + 0x10), head)
                self.assertEqual(self._read_video_word(address + 0x12), tail)

    def test_egc_vram_source_survives_cpu_bank_switch_between_read_and_write(self):
        planes = (0xA8000, 0xB0000, 0xB8000, 0xE0000)
        source_words = (0x0180, 0x0001, 0x8000, 0xAAAA)
        self.lib.pc98_port_out(self.m, 0xA6, 1, 1)
        for address, word in zip(planes, source_words, strict=True):
            self._write_code(address + 0x7D00, word.to_bytes(2, "little"))
        self.lib.pc98_port_out(self.m, 0xA6, 0, 1)
        self._egc_registers((0xFFF0, 0x00FF, 0x29F0, 0, 0xFFFF, 0, 0, 15))
        # Bank 1, read offscreen word into DX, bank 0, write DX to a visible word.
        self._egc_guest(bytes.fromhex("b0 01 e6 a6 8b 16 00 7d b0 00 e6 a6 89 16 10 00"))
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        for address, word in zip(planes, source_words, strict=True):
            self.assertEqual(self._read_video_word(address + 0x10), word)
            self.assertEqual(self._read_video_word(address + 0x7D00), 0)
        self.lib.pc98_port_out(self.m, 0xA6, 1, 1)
        for address, word in zip(planes, source_words, strict=True):
            self.assertEqual(self._read_video_word(address + 0x7D00), word)

    def test_egc_background_and_cpu_rop_in_reverse(self):
        self._egc_registers((0xFFF0, 0x2000, 0x1000, 0, 0x0F00, 5, 0x1000, 3))
        # Guest writes the background register with OUT DX, AX. The odd
        # VRAM byte contains the four rightmost dots of the reversed word.
        self._egc_guest(bytes.fromhex("ba aa 04 b8 0a 00 ef c6 06 01 00 00"))
        self.lib.pc98_port_out(self.m, 0x6A, 0x04, 1)
        for address, expected in ((0xA8000, 0), (0xB0000, 0x0F00),
                                  (0xB8000, 0), (0xE0000, 0x0F00)):
            self.assertEqual(self._read_video_word(address), expected)

        self._egc_registers((0xFFF0, 0, 0x0C3C, 0, 0xFFFF, 0, 0x1010, 15))
        # ROP 3Ch XORs shifted CPU data with destination. CPU bit 0 in
        # the high byte moves one dot to its left in reverse mode.
        self._egc_guest(bytes.fromhex("c7 06 00 00 00 01 c7 06 00 00 00 00"), segment=0x1010)
        self.lib.pc98_port_out(self.m, 0x6A, 0x06, 1)
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        self.assertEqual(self._read_video_word(0xA8000), 0x0200)
        self.assertEqual(self._read_video_word(0xB0000), 0x0D00)

    def test_egc_compare_read_and_pattern_latches(self):
        self._write_code(0xB0000, bytes.fromhex("a0 01"))
        self._egc_registers((0xFFF0, 0x4200, 0x2000, 2, 0xFFFF, 0, 0, 15))
        # Compare is returned in AX. The raw debugger memory API bypasses
        # the EGC, so save the guest result to ordinary RAM via CS.
        self._egc_guest(bytes.fromhex("a1 00 00 2e a3 00 02"))
        self.assertEqual(self._read_video_word(0x10200), 0x01A0)

        self._egc_registers((0xFFF0, 0x0100, 0x1100, 0, 0xFFFF, 0, 0, 15))
        self._egc_guest(bytes.fromhex("a1 00 00 2e a3 00 02 c7 06 10 00 00 00"), segment=0x1010)
        self.assertEqual(self._read_video_word(0x10300), 0x01A0)
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        self.assertEqual(self._read_video_word(0xB0010), 0x01A0)
        self.assertEqual(self._read_video_word(0xA8010), 0)

    def test_egc_all_rop_truth_tables(self):
        # For dot n, the three input bit values form truth-table index n.
        # Registers and transfers use the normal machine I/O path.
        for table in range(256):
            with self.subTest(table=table):
                self._write_code(0xA8000, b"\xaa\x00")  # Pattern.
                self._write_code(0xA8010, b"\xcc\x00")  # Destination.
                self._egc_registers((0xFFFE, 0, 0x0D00 | table, 0, 0xFFFF, 0, 0, 15))
                # Latch the pattern from VRAM, then write CPU source F0h.
                self._egc_guest(bytes.fromhex("a1 00 00 c7 06 10 00 f0 00"))
                self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
                self.assertEqual(self._read_video_word(0xA8010) & 0xFF, table)

    def test_egc_source_offset_primes_shift_before_writing(self):
        self._write_code(0xA8000, bytes.fromhex("80 03 80 00"))
        self._write_code(0xA8010, bytes.fromhex("aa aa 00 00"))
        self._egc_registers((0xFFFE, 0, 0x08F0, 0, 0xFFFF, 0, 2, 15))
        self._egc_guest(bytes.fromhex("a1 00 00 a3 10 00 a1 02 00 a3 12 00"))
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        self.assertEqual(self._read_video_word(0xA8010), 0xAAAA)
        self.assertEqual(self._read_video_word(0xA8012), 0x0E00)

    def test_egc_mode_lock_preserves_pattern_copy(self):
        self._write_code(0xB0000, b"\xa5\x5a")
        for port, value in ((0x7C, 0), (0x6A, 7), (0x6A, 5),
                            (0x7C, 0x80), (0x6A, 6), (0x6A, 4)):
            self.lib.pc98_port_out(self.m, port, value, 1)
        # 06h locks the mode flip-flop (so 04h is ignored). The game
        # programs and uses the EGC data registers with the lock engaged.
        for port, value in ((0x4A0, 0xFFF0), (0x4A2, 0x00FF),
                            (0x4A4, 0x3100), (0x4A8, 0xFFFF),
                            (0x4AC, 0), (0x4AE, 15)):
            self.lib.pc98_port_out(self.m, port, value, 2)
        self._egc_guest(bytes.fromhex("a1 00 00 a3 10 00"))
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        self.assertEqual(self._read_video_word(0xB0010), 0x5AA5)
        self.assertEqual(self._read_video_word(0xA8010), 0)

    def test_egc_register_width_alignment_and_cpu_bank(self):
        self.lib.pc98_port_out(self.m, 0xA6, 1, 1)
        self._egc_registers((0xFFF0, 0x4000, 0x1000, 1, 0xFFFF, 0, 0, 15))
        self.lib.pc98_port_out(self.m, 0x4A6, 0xFF, 1)
        self.lib.pc98_port_out(self.m, 0x4A7, 0x0F, 2)
        self._egc_guest(bytes.fromhex("c7 06 00 00 00 00"))
        self.lib.pc98_port_out(self.m, 0x7C, 0, 1)
        self.assertEqual(self._read_video_word(0xA8000), 0xFFFF)
        self.assertEqual(self._read_video_word(0xB0000), 0)
        self.lib.pc98_port_out(self.m, 0xA6, 0, 1)
        self.assertEqual(self._read_video_word(0xA8000), 0)

    def test_graphic_gdc_partitions_pitch_and_display_enable(self):
        def command(cmd, *params):
            self.lib.pc98_port_out(self.m, 0xA2, cmd, 1)
            for param in params:
                self.lib.pc98_port_out(self.m, 0xA0, param, 1)

        self.lib.pc98_port_out(self.m, 0xAA, 0x10, 1)  # Blue plane, palette index 1.
        command(0x47, 48)
        command(0x70, 0, 0, 0x20, 0)  # Two rows from word address zero.
        command(0x74, 0, 1, 0x10, 0)  # One row from word address 0x100.
        self._write_code(0xA8000 + 96, b"\x80")
        self._write_code(0xA8000 + 512, b"\x40")
        command(0x78, 0, 2, 0x10, 0)
        command(0x7C, 0, 3, 0x10, 0)
        self._write_code(0xA8000 + 1024, b"\x20")
        self._write_code(0xA8000 + 1536, b"\x10")
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()

        def pixel(x, y):
            offset = (y * 640 + x) * 3
            return tuple(rgb[offset:offset + 3])

        command(0x6B)
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 0)
        self.assertEqual(pixel(0, 1), (0, 0, 255))
        self.assertEqual(pixel(1, 2), (0, 0, 255))
        self.assertEqual(pixel(0, 2), (0, 0, 0))
        self.assertEqual(pixel(2, 3), (0, 0, 255))
        self.assertEqual(pixel(3, 4), (0, 0, 255))
        self.lib.pc98_port_out(self.m, 0x6A, 0x83, 1)
        self.lib.pc98_port_out(self.m, 0x6A, 0x85, 1)
        command(0x47, 96)  # Equivalent byte stride at 5 MHz.
        command(0x70, 0, 0, 0x20, 0x40)  # Byte pitch for this display area.
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 0)
        self.assertEqual(pixel(0, 1), (0, 0, 255))
        command(0x0C)
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 0)
        self.assertEqual(pixel(0, 1), (0, 0, 0))
        command(0x0D)  # BCTRL display enable resumes graphics display.
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 0)
        self.assertEqual(pixel(0, 1), (0, 0, 255))
        command(0x0C)
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 0)
        self.assertEqual(pixel(0, 1), (0, 0, 0))
        command(0x6B)
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 0)
        self.assertEqual(pixel(0, 1), (0, 0, 255))

    def test_graphic_gdc_pitch_unit_uses_each_display_area(self):
        def command(cmd, *params):
            self.lib.pc98_port_out(self.m, 0xA2, cmd, 1)
            for param in params:
                self.lib.pc98_port_out(self.m, 0xA0, param, 1)

        self.lib.pc98_port_out(self.m, 0xAA, 0x10, 1)
        self.lib.pc98_port_out(self.m, 0x6A, 0x83, 1)
        self.lib.pc98_port_out(self.m, 0x6A, 0x85, 1)
        command(0x47, 40)
        command(0x70, 0, 0, 0x20, 0x00)  # Two lines, word pitch (IM clear).
        command(0x74, 0, 1, 0x20, 0x40)  # Two lines, byte pitch (IM set).
        self._write_code(0xA8000 + 80, b"\x80")
        self._write_code(0xA8000 + 512 + 40, b"\x40")
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 2)

        def pixel(x, y):
            offset = (y * 640 + x) * 3
            return tuple(rgb[offset:offset + 3])

        self.assertEqual(pixel(0, 1), (0, 0, 255))
        self.assertEqual(pixel(1, 3), (0, 0, 255))

    def test_graphic_gdc_two_200_line_partitions_are_not_doubled(self):
        self.lib.pc98_port_out(self.m, 0xAA, 0x10, 1)
        for cmd, start in ((0x70, 0), (0x74, 0x800)):
            self.lib.pc98_port_out(self.m, 0xA2, cmd, 1)
            for param in (0, start >> 8, 0x80, 0x0C):
                self.lib.pc98_port_out(self.m, 0xA0, param, 1)
        self._write_code(0xA8000 + 0x1000, b"\x80")
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.lib.pc98_render_frame_rgb24(self.m, rgb, len(rgb), 2)
        self.assertEqual(tuple(rgb[200 * 640 * 3:200 * 640 * 3 + 3]), (0, 0, 255))

    def test_gvram_page_flip_preserves_bank_contents(self):
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        # 400-line Analog16 mode, palette index 1 = white (15,15,15)
        self.lib.pc98_port_out(self.m, 0x68, 0x08, 1)
        self.lib.pc98_port_out(self.m, 0x6A, 0x01, 1)
        self.lib.pc98_port_out(self.m, 0xA8, 0x01, 1)
        self.lib.pc98_port_out(self.m, 0xAA, 0x0F, 1)
        self.lib.pc98_port_out(self.m, 0xAC, 0x0F, 1)
        self.lib.pc98_port_out(self.m, 0xAE, 0x0F, 1)

        # Draw to bank 0 while GRCG is off (direct VRAM write), then flip draw=1, disp=0
        self.lib.pc98_port_out(self.m, 0xA6, 0x00, 1)
        self.lib.pc98_mem_write(self.m, 0xA8000, b"\xFF", 1)
        self.lib.pc98_port_out(self.m, 0xA6, 0x01, 1)
        self.lib.pc98_port_out(self.m, 0xA4, 0x00, 1)

        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 2),
            640 * 400 * 3,
        )
        self.assertEqual(bytes(buf[0:3]), b"\xFF\xFF\xFF")

        # Switching draw_bank back to 0 must still preserve bank 0's pixel data
        self.lib.pc98_port_out(self.m, 0xA6, 0x00, 1)
        read_back = (ctypes.c_uint8 * 1)()
        self.lib.pc98_mem_read(self.m, 0xA8000, read_back, 1)
        self.assertEqual(bytes(read_back), b"\xFF")

    def test_gaiji_renders_from_cg_ram(self):
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        # Define gaiji 7621h (hi=0x21, lo=0x56) left-half (0x20) & right-half (0x00) line 0 = 0xFF
        self.lib.pc98_port_out(self.m, 0xA1, 0x21, 1)
        self.lib.pc98_port_out(self.m, 0xA3, 0x56, 1)
        self.lib.pc98_port_out(self.m, 0xA5, 0x20, 1)  # left half, line 0
        self.lib.pc98_port_out(self.m, 0xA9, 0xFF, 1)
        self.lib.pc98_port_out(self.m, 0xA5, 0x00, 1)  # right half, line 0
        self.lib.pc98_port_out(self.m, 0xA9, 0xFF, 1)
        # Put gaiji 7621h in TVRAM cell 0 with visible white attribute (0xE1)
        self.lib.pc98_mem_write(self.m, 0xA0000, b"\x56\x21\x56\x21", 4)
        self.lib.pc98_mem_write(self.m, 0xA2000, b"\xE1\x00\xE1\x00", 4)

        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 1),
            640 * 400 * 3,
        )
        self.assertEqual(bytes(buf[0:3]), b"\xFF\xFF\xFF")
        self.assertEqual(bytes(buf[8 * 3:8 * 3 + 3]), b"\xFF\xFF\xFF")

    def test_gaiji_out_of_range_hi_does_not_fall_back_to_ank(self):
        self.lib.pc98_load_font.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ]
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        # Fill ANK 'V' (0x56) and 'W' (0x57) glyphs with solid pixels.
        font = bytearray(0x2000)
        for code in (0x56, 0x57):
            off = 0x800 + code * 16
            font[off:off + 16] = b"\xFF" * 16
        fbuf = (ctypes.c_uint8 * len(font)).from_buffer_copy(font)
        self.lib.pc98_load_font(self.m, fbuf, len(font))
        # Put gaiji 56 02 / 56 82 (used as blank spacer in Touhou PC-98 HUD).
        self.lib.pc98_mem_write(self.m, 0xA0000, b"\x56\x02\x56\x82", 4)
        self.lib.pc98_mem_write(self.m, 0xA2000, b"\xE1\x00\xE1\x00", 4)
        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 1),
            640 * 400 * 3,
        )
        self.assertEqual(bytes(buf[0:16 * 3]), b"\x00" * (16 * 3))

    def test_gvram_csrform_lr1_doubles_scanlines(self):
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        self.lib.pc98_port_out(self.m, 0x68, 0x08, 1)  # 400-line mode bit off
        self.lib.pc98_port_out(self.m, 0x6A, 0x01, 1)  # Analog16
        self.lib.pc98_port_out(self.m, 0xA8, 0x01, 1)
        self.lib.pc98_port_out(self.m, 0xAA, 0x0F, 1)
        self.lib.pc98_port_out(self.m, 0xAC, 0x0F, 1)
        self.lib.pc98_port_out(self.m, 0xAE, 0x0F, 1)
        self.lib.pc98_mem_write(self.m, 0xA8000, b"\xFF", 1)

        # Graphic GDC CSRFORM (4Bh) with LR=1 (2 scanlines per row)
        self.lib.pc98_port_out(self.m, 0xA2, 0x4B, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0x01, 1)
        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 2),
            640 * 400 * 3,
        )
        self.assertEqual(bytes(buf[0:3]), b"\xFF\xFF\xFF")
        self.assertEqual(bytes(buf[640 * 3:640 * 3 + 3]), b"\xFF\xFF\xFF")

        # Switching back to LR=0 restores 1x scanlines (row 1 is black)
        self.lib.pc98_port_out(self.m, 0xA2, 0x4B, 1)
        self.lib.pc98_port_out(self.m, 0xA0, 0x00, 1)
        self.assertEqual(
            self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 2),
            640 * 400 * 3,
        )
        self.assertEqual(bytes(buf[0:3]), b"\xFF\xFF\xFF")
        self.assertEqual(bytes(buf[640 * 3:640 * 3 + 3]), b"\x00\x00\x00")

    def test_opna_adpcm_debug_tracks_bank1_registers(self):
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_get_opna_adpcm_debug.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.lib.pc98_get_opna_adpcm_debug.restype = None
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)
        for reg, val in ((0x00, 0x90), (0x01, 0xC0), (0x09, 0xBA), (0x0A, 0x49), (0x0B, 0x80)):
            self.lib.pc98_port_out(self.m, 0x18C, reg, 1)
            self.lib.pc98_port_out(self.m, 0x18E, val, 1)
        out = (ctypes.c_uint8 * 8)()
        self.lib.pc98_get_opna_adpcm_debug(self.m, out)
        self.assertEqual(list(out[:5]), [0x90, 0xC0, 0xBA, 0x49, 0x80])

    def test_opna_rhythm_rom_fallback_silent_and_adpcm_b_ram(self):
        import time
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_load_opna_rhythm_rom.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        self.lib.pc98_load_opna_rhythm_rom.restype = ctypes.c_int
        self.lib.pc98_read_opna_pcm.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        self.lib.pc98_read_opna_pcm.restype = ctypes.c_size_t
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)

        # Trigger YM2608 Rhythm BD with no ROM loaded: must stay silent (no DC sawtooth pop)
        for reg, val in ((0x11, 0x3F), (0x18, 0xDF), (0x10, 0x01)):
            self.lib.pc98_port_out(self.m, 0x188, reg, 1)
            self.lib.pc98_port_out(self.m, 0x18A, val, 1)
        time.sleep(0.025)
        pcm = (ctypes.c_int16 * 1024)()
        frames = self.lib.pc98_read_opna_pcm(self.m, pcm, 512)
        self.assertGreater(frames, 0)
        peak_silent = max(abs(pcm[i]) for i in range(frames * 2))
        self.assertLessEqual(peak_silent, 16)
        while self.lib.pc98_read_opna_pcm(self.m, pcm, 512) > 0:
            pass

        # Load synthetic rhythm ROM (0x77 = max positive delta nibbles) and trigger SD (bit 1)
        rom = (ctypes.c_uint8 * 8192)(*([0x77] * 8192))
        self.assertEqual(self.lib.pc98_load_opna_rhythm_rom(self.m, rom, 8192), 0)
        for reg, val in ((0x19, 0xDF), (0x10, 0x02)):
            self.lib.pc98_port_out(self.m, 0x188, reg, 1)
            self.lib.pc98_port_out(self.m, 0x18A, val, 1)
        time.sleep(0.025)
        frames2 = self.lib.pc98_read_opna_pcm(self.m, pcm, 512)
        self.assertGreater(frames2, 0)
        peak_rom = max(abs(pcm[i]) for i in range(frames2 * 2))
        self.assertGreater(peak_rom, 100)

    def test_opna_rhythm_debug_latches_struck_drums(self):
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_get_opna_rhythm_debug.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.lib.pc98_get_opna_rhythm_debug.restype = None
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)
        for reg, val in ((0x11, 0x3F), (0x10, 0x09)):
            self.lib.pc98_port_out(self.m, 0x188, reg, 1)
            self.lib.pc98_port_out(self.m, 0x18A, val, 1)
        out = (ctypes.c_uint8 * 8)()
        self.lib.pc98_get_opna_rhythm_debug(self.m, out)
        self.assertEqual(out[0] & 0x3F, 0x09)  # BD + HH
        self.assertEqual(out[1] & 0x3F, 0x3F)  # Total Level 63
        self.lib.pc98_get_opna_rhythm_debug(self.m, out)
        self.assertEqual(out[0] & 0x3F, 0x00)  # cleared after read

    def test_opna_adpcm_b_cpu_playback_sets_brdy(self):
        import time
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)
        for reg, val in (
            (0x00, 0x01),
            (0x00, 0x00),
            (0x10, 0x80),
            (0x10, 0x00),
            (0x01, 0xC0),
            (0x09, 0xFF),
            (0x0A, 0xFF),
            (0x0B, 0xFF),
            (0x00, 0x80),
            (0x08, 0x55),
        ):
            self.lib.pc98_port_out(self.m, 0x18C, reg, 1)
            self.lib.pc98_port_out(self.m, 0x18E, val, 1)
        time.sleep(0.005)
        status_after = self.lib.pc98_port_in(self.m, 0x18C, 1)
        self.assertNotEqual(status_after & 0x08, 0)
        # Second write after buffer underrun must still re-assert BRDY
        self.lib.pc98_port_out(self.m, 0x18C, 0x08, 1)
        self.lib.pc98_port_out(self.m, 0x18E, 0xAA, 1)
        time.sleep(0.005)
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0x18C, 1) & 0x08, 0)

    def test_worker_thread_runs_independently_and_renders_frame(self):
        import time
        self.lib.pc98_worker_set_running.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64
        ]
        self.lib.pc98_worker_take_stop.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.lib.pc98_worker_take_stop.restype = ctypes.c_int
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        self.lib.pc98_emu_lock.argtypes = [ctypes.c_void_p]
        self.lib.pc98_emu_unlock.argtypes = [ctypes.c_void_p]
        # Place a simple tight counter loop at 0000:1000: INC AX; JMP 1000h
        code = bytes([0x40, 0xEB, 0xFD])
        self.lib.pc98_mem_write(self.m, 0x1000, code, len(code))
        self.lib.pc98_run(self.m, 0x0000, 0x1000, 1)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        ax0 = regs.ax
        self.lib.pc98_worker_set_running(self.m, 1, 0)
        try:
            time.sleep(0.015)
            buf = (ctypes.c_uint8 * (640 * 400 * 3))()
            self.assertEqual(
                self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0),
                640 * 400 * 3,
            )
            self.lib.pc98_emu_lock(self.m)
            try:
                self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
            finally:
                self.lib.pc98_emu_unlock(self.m)
            self.assertNotEqual(regs.ax, ax0)
        finally:
            self.lib.pc98_worker_set_running(self.m, 0, 0)

    def test_text_gdc_stop_command_hides_tvram_in_composite(self):
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        font = bytearray(0x2000)
        font[0x800 + ord("A") * 16 : 0x800 + ord("A") * 16 + 16] = b"\xFF" * 16
        self.lib.pc98_load_font(self.m, (ctypes.c_uint8 * len(font))(*font), len(font))
        self.lib.pc98_mem_write(self.m, 0xA0000, bytes([ord("A"), 0x00]), 2)
        self.lib.pc98_mem_write(self.m, 0xA2000, bytes([0xE1, 0x00]), 2)
        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0), 640 * 400 * 3)
        self.assertGreater(max(buf[:640 * 16 * 3]), 0)
        # Text GDC STOP (0Ch) hides TVRAM in Composite (0), but TVRAM debug view (1) still shows it.
        self.lib.pc98_port_out(self.m, 0x62, 0x0C, 1)
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0), 640 * 400 * 3)
        self.assertEqual(max(buf[:640 * 16 * 3]), 0)
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 1), 640 * 400 * 3)
        self.assertGreater(max(buf[:640 * 16 * 3]), 0)
        # VSYNC_MASTER (0Dh) must NOT re-enable TVRAM display when stopped.
        self.lib.pc98_port_out(self.m, 0x62, 0x0D, 1)
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0), 640 * 400 * 3)
        self.assertEqual(max(buf[:640 * 16 * 3]), 0)
        # Text GDC START (6Bh) restores TVRAM in Composite (0).
        self.lib.pc98_port_out(self.m, 0x62, 0x6B, 1)
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0), 640 * 400 * 3)
        self.assertGreater(max(buf[:640 * 16 * 3]), 0)

    def test_text_gdc_csrw_moves_cursor_offscreen(self):
        self.lib.pc98_render_frame_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int
        ]
        self.lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
        self.lib.pc98_mem_write(self.m, 0x053E, bytes([0x01, 0x00]), 2)
        self.lib.pc98_mem_write(self.m, 0x054A, bytes([0x00, 0x00]), 2)
        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0), 640 * 400 * 3)
        self.assertGreater(max(buf[:8 * 3]), 0)
        # CSRW (49h) to 0FFFh moves the hardware cursor offscreen.
        self.lib.pc98_port_out(self.m, 0x62, 0x49, 1)
        self.lib.pc98_port_out(self.m, 0x60, 0xFF, 1)
        self.lib.pc98_port_out(self.m, 0x60, 0x0F, 1)
        self.assertEqual(self.lib.pc98_render_frame_rgb24(self.m, buf, ctypes.sizeof(buf), 0), 640 * 400 * 3)
        self.assertEqual(max(buf[:8 * 3]), 0)

    def test_pcm86_fifo_playback_renders_nonzero_48khz_audio(self):
        import time
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_read_opna_pcm.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t
        ]
        self.lib.pc98_read_opna_pcm.restype = ctypes.c_size_t
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)

        self.assertEqual(self.lib.pc98_port_in(self.m, 0xA460, 1) & 0xF0, 0x40)
        self.lib.pc98_port_out(self.m, 0xA460, 0x01, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xA460, 1), 0x41)
        self.lib.pc98_port_out(self.m, 0xA460, 0x00, 1)

        # Reset FIFO and verify empty status (bit 6).
        self.lib.pc98_port_out(self.m, 0xA468, 0x08, 1)
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0xA466, 1) & 0x40, 0)

        # 16-bit signed big-endian stereo, push constant +16384 (0x4000).
        self.lib.pc98_port_out(self.m, 0xA46A, 0x30, 1)
        for _ in range(256):
            for byte in (0x40, 0x00, 0x40, 0x00):
                self.lib.pc98_port_out(self.m, 0xA46C, byte, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xA466, 1) & 0x40, 0)

        # Start playback at 44.1 kHz.
        self.lib.pc98_port_out(self.m, 0xA468, 0x80, 1)
        time.sleep(0.01)
        pcm = (ctypes.c_int16 * 1024)()
        frames = self.lib.pc98_read_opna_pcm(self.m, pcm, 512)
        self.assertGreater(frames, 0)
        self.assertGreater(max(abs(pcm[i]) for i in range(frames * 2)), 1000)

        # FIFO reset clears remaining bytes.
        self.lib.pc98_port_out(self.m, 0xA468, 0x08, 1)
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0xA466, 1) & 0x40, 0)

    def test_pcm86_clock_phase_toggles_without_playback(self):
        import time
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)

        # Keep the PCM stopped and FIFO empty: bit 0 of A466h must still
        # reflect the free-running sample clock so AVSDRV can detect the
        # 86 board and calibrate the sample rate.
        self.lib.pc98_port_out(self.m, 0xA468, 0x08, 1)
        seen = set()
        deadline = time.monotonic() + 0.02
        while time.monotonic() < deadline:
            val = self.lib.pc98_port_in(self.m, 0xA466, 1)
            self.assertNotEqual(val & 0x40, 0)
            seen.add(val & 1)
            time.sleep(0.0002)
        self.assertEqual(seen, {0, 1})

    def test_pcm86_fifo_irq12_triggers_and_clears_via_a468(self):
        import time
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)

        self.lib.pc98_port_out(self.m, 0xA468, 0x08, 1)
        self.lib.pc98_port_out(self.m, 0xA46A, 0x30, 1)
        for _ in range(128):  # 512 bytes total
            for byte in (0x20, 0x00, 0x20, 0x00):
                self.lib.pc98_port_out(self.m, 0xA46C, byte, 1)

        # Enable play + FIFO IRQ (bit 7 | bit 5) and set threshold to 256 bytes (val=1 -> 2*128).
        self.lib.pc98_port_out(self.m, 0xA468, 0xA0, 1)
        self.lib.pc98_port_out(self.m, 0xA46A, 0x01, 1)
        time.sleep(0.01)

        # A468h bit 4 should report pending FIFO IRQ and slave PIC IRR bit 4 (IRQ12) should be set.
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0xA468, 1) & 0x10, 0)
        self.lib.pc98_port_out(self.m, 0x08, 0x0A, 1)
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0x08, 1) & 0x10, 0)

        # Writing bit 4 = 0 while keeping play + IRQ enabled (0xA0) must clear
        # the FIFO IRQ flag without immediately re-asserting it while empty.
        self.lib.pc98_port_out(self.m, 0xA468, 0xA0, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xA468, 1) & 0x10, 0)
        time.sleep(0.005)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xA468, 1) & 0x10, 0)

        # Writing bit 4 = 0 with IRQ disabled (0x80) also keeps it clear.
        self.lib.pc98_port_out(self.m, 0xA468, 0x80, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xA468, 1) & 0x10, 0)

    def test_pcm86_8bit_mono_left_pan_isolates_left_channel(self):
        import time
        self.lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
        self.lib.pc98_enable_opna.restype = ctypes.c_int
        self.lib.pc98_read_opna_pcm.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t
        ]
        self.lib.pc98_read_opna_pcm.restype = ctypes.c_size_t
        self.assertEqual(self.lib.pc98_enable_opna(self.m), 0)

        self.lib.pc98_port_out(self.m, 0xA468, 0x08, 1)
        # 8-bit signed (bit 6 = 1), left-only pan (bits 5:4 = 2) -> 0x60.
        self.lib.pc98_port_out(self.m, 0xA46A, 0x60, 1)
        for _ in range(512):
            self.lib.pc98_port_out(self.m, 0xA46C, 0x40, 1)
        self.lib.pc98_port_out(self.m, 0xA468, 0x80, 1)
        time.sleep(0.01)

        pcm = (ctypes.c_int16 * 1024)()
        frames = self.lib.pc98_read_opna_pcm(self.m, pcm, 512)
        self.assertGreater(frames, 0)
        max_l = max(abs(pcm[i * 2]) for i in range(frames))
        max_r = max(abs(pcm[i * 2 + 1]) for i in range(frames))
        self.assertGreater(max_l, 1000)
        self.assertEqual(max_r, 0)

    def test_gdc_status_hsync_bit6_toggles_when_gdc_vsync_enabled(self):
        import time

        class Pc98Config(ctypes.Structure):
            _fields_ = [
                ("ext_mib", ctypes.c_uint32),
                ("a20_enabled", ctypes.c_int),
                ("gdc_vsync", ctypes.c_int),
                ("gdc_vsync_period", ctypes.c_int),
                ("timer_irq", ctypes.c_int),
                ("timer_cpu_hz", ctypes.c_uint32),
                ("ide_present", ctypes.c_int),
                ("pp1284_present", ctypes.c_int),
                ("prt_ready", ctypes.c_int),
                ("gfx_enabled", ctypes.c_int),
                ("log_ports", ctypes.c_int),
                ("fd_drives_mask", ctypes.c_uint32),
                ("machine_model", ctypes.c_int),
            ]

        self.lib.pc98_config_default.argtypes = [ctypes.c_void_p]
        cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.gdc_vsync = 1
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            seen_zero = False
            seen_one = False
            deadline = time.monotonic() + 0.01
            while time.monotonic() < deadline and not (seen_zero and seen_one):
                st = self.lib.pc98_port_in(m, 0x60, 1)
                if st & 0x40:
                    seen_one = True
                else:
                    seen_zero = True
            self.assertTrue(seen_zero, "GDC 60h bit 6 (HSYNC) never went low")
            self.assertTrue(seen_one, "GDC 60h bit 6 (HSYNC) never went high")
        finally:
            self.lib.pc98_destroy(m)

    def _make_vsync_machine(self):
        class Pc98Config(ctypes.Structure):
            _fields_ = [
                ("ext_mib", ctypes.c_uint32),
                ("a20_enabled", ctypes.c_int),
                ("gdc_vsync", ctypes.c_int),
                ("gdc_vsync_period", ctypes.c_int),
                ("timer_irq", ctypes.c_int),
                ("timer_cpu_hz", ctypes.c_uint32),
                ("ide_present", ctypes.c_int),
                ("pp1284_present", ctypes.c_int),
                ("prt_ready", ctypes.c_int),
                ("gfx_enabled", ctypes.c_int),
                ("log_ports", ctypes.c_int),
                ("fd_drives_mask", ctypes.c_uint32),
                ("machine_model", ctypes.c_int),
            ]

        self.lib.pc98_config_default.argtypes = [ctypes.c_void_p]
        cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.gdc_vsync = 1
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        return m

    def _wait_vsync_high(self, m):
        import time

        # Execute a tiny jmp $ loop so vsync_advance() opens a fresh pulse.
        buf = (ctypes.c_uint8 * 2)(0xEB, 0xFE)
        self.lib.pc98_mem_write(m, 0x1000, buf, 2)
        self.lib.pc98_run(m, 0x0000, 0x1000, 1)
        deadline = time.monotonic() + 0.05
        while time.monotonic() < deadline:
            st = self.lib.pc98_port_in(m, 0xA0, 1)
            if st & 0x20:
                return st
            self.lib.pc98_run_continue(m, 16)
        self.fail("GDC A0h bit 5 (VSYNC) never went high within 50 ms")

    def test_gdc_pram_70_closes_active_vsync_pulse(self):
        m = self._make_vsync_machine()
        try:
            self._wait_vsync_high(m)
            self.lib.pc98_port_out(m, 0xA2, 0x70, 1)
            self.lib.pc98_port_out(m, 0xA0, 0x00, 1)  # SAD1 low
            st_mid = self.lib.pc98_port_in(m, 0xA0, 1)
            self.assertTrue(st_mid & 0x20, f"VSYNC should stay high after SAD1 low, got {st_mid:#x}")
            self.lib.pc98_port_out(m, 0xA0, 0x20, 1)  # SAD1 high completes flip
            st_after = self.lib.pc98_port_in(m, 0xA0, 1)
            self.assertFalse(st_after & 0x20, f"VSYNC should close after PRAM 70h high byte, got {st_after:#x}")
        finally:
            self.lib.pc98_destroy(m)

    def test_gdc_pram_71_closes_active_vsync_pulse(self):
        m = self._make_vsync_machine()
        try:
            self._wait_vsync_high(m)
            self.lib.pc98_port_out(m, 0xA2, 0x71, 1)
            self.lib.pc98_port_out(m, 0xA0, 0x20, 1)  # SAD1 high
            st_after = self.lib.pc98_port_in(m, 0xA0, 1)
            self.assertFalse(st_after & 0x20, f"VSYNC should close after PRAM 71h high byte, got {st_after:#x}")
        finally:
            self.lib.pc98_destroy(m)

    def test_gdc_vsync_pulse_closes_after_slice_once_observed(self):
        m = self._make_vsync_machine()
        try:
            self._wait_vsync_high(m)
            # Re-reading immediately within the same slice still sees VSYNC=1.
            st_repeat = self.lib.pc98_port_in(m, 0xA0, 1)
            self.assertTrue(st_repeat & 0x20, f"VSYNC should remain high on back-to-back read, got {st_repeat:#x}")
            # Advancing one CPU slice after observing VSYNC=1 closes the pulse
            # even if the guest never writes PRAM 70h/71h (e.g. YS2 TIT013 loop).
            self.lib.pc98_run_continue(m, 64)
            st_after = self.lib.pc98_port_in(m, 0xA0, 1)
            self.assertFalse(st_after & 0x20, f"VSYNC should close on next slice after being seen, got {st_after:#x}")
        finally:
            self.lib.pc98_destroy(m)

    def test_fdd_latency_toggle_and_nonblocking_msr(self):
        import time

        self.lib.pc98_set_fdd_latency.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_fdd_latency.restype = None
        self.lib.pc98_get_fdd_latency.argtypes = [ctypes.c_void_p]
        self.lib.pc98_get_fdd_latency.restype = ctypes.c_int

        self.assertEqual(self.lib.pc98_get_fdd_latency(self.m), 0)
        self.lib.pc98_set_fdd_latency(self.m, 1)
        self.assertEqual(self.lib.pc98_get_fdd_latency(self.m), 1)

        # Enable 2HD FDC mode and issue SEEK to track 5 (55 ms latency).
        # MSR reports BUSY (0x10) while the worker loop stays free to deliver IRQs.
        self.lib.pc98_port_out(self.m, 0xBE, 0x01, 1)
        self.lib.pc98_port_out(self.m, 0x92, 0x0F, 1)  # SEEK
        self.lib.pc98_port_out(self.m, 0x92, 0x00, 1)  # drive 0, head 0
        self.lib.pc98_port_out(self.m, 0x92, 0x05, 1)  # track 5
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x90, 1), 0x10)

        deadline = time.monotonic() + 0.25
        msr = 0x10
        while time.monotonic() < deadline and msr == 0x10:
            time.sleep(0.002)
            msr = self.lib.pc98_port_in(self.m, 0x90, 1)
        self.assertEqual(msr, 0x80, f"expected RQM=1 after latency elapsed, got {msr:#x}")

        self.lib.pc98_set_fdd_latency(self.m, 0)
        self.assertEqual(self.lib.pc98_get_fdd_latency(self.m), 0)

    def test_fdc_seek_raises_irq11_int13(self):
        # Unmask master cascade (IR7) and slave FDC (IR3).
        self.lib.pc98_port_out(self.m, 0x02, 0x7F, 1)
        self.lib.pc98_port_out(self.m, 0x0A, 0xF7, 1)
        # Install minimal INT 13h (IRQ11) handler at 0000:0500:
        #   push ax
        #   inc byte ptr cs:[0x0580]   ; counter
        #   mov al, 0x20
        #   out 0x08, al               ; slave EOI
        #   out 0x00, al               ; master EOI
        #   pop ax
        #   iret
        handler = bytes([
            0x50,
            0x2E, 0xFE, 0x06, 0x80, 0x05,
            0xB0, 0x20,
            0xE6, 0x08,
            0xE6, 0x00,
            0x58,
            0xCF,
        ])
        self.lib.pc98_mem_write(self.m, 0x0500, handler, len(handler))
        self.lib.pc98_mem_write(self.m, 0x0580, b"\x00", 1)
        self.lib.pc98_mem_write(self.m, 0x13 * 4, bytes([0x00, 0x05, 0x00, 0x00]), 4)
        # Guest code at 0000:2000:
        #   xor ax, ax; mov ds, ax; mov ss, ax; mov sp, 0x0700
        #   sti
        #   mov al, 0x01; out 0xBE, al ; 2HD mode
        #   mov al, 0x0F; out 0x92, al ; SEEK
        #   mov al, 0x00; out 0x92, al ; drive 0, head 0
        #   mov al, 0x03; out 0x92, al ; cylinder 3
        # wait_loop:
        #   cmp byte ptr ds:[0x0580], 0
        #   je wait_loop
        #   hlt
        code = bytes([
            0x31, 0xC0, 0x8E, 0xD8, 0x8E, 0xD0, 0xBC, 0x00, 0x07,
            0xFB,
            0xB0, 0x01, 0xE6, 0xBE,
            0xB0, 0x0F, 0xE6, 0x92,
            0xB0, 0x00, 0xE6, 0x92,
            0xB0, 0x03, 0xE6, 0x92,
            0x80, 0x3E, 0x80, 0x05, 0x00,
            0x74, 0xF9,
            0xF4,
        ])
        self.lib.pc98_mem_write(self.m, 0x2000, code, len(code))
        # First slice issues SEEK and enters the wait loop; subsequent slices
        # deliver IRQ11 (INT 13h) and execute the handler to completion.
        self.lib.pc98_run(self.m, 0x0000, 0x2000, 200)
        for _ in range(4):
            regs = Pc98Regs()
            self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
            self.lib.pc98_run(self.m, regs.cs, regs.ip, 200)

        out = (ctypes.c_uint8 * 1)()
        self.lib.pc98_mem_read(self.m, 0x0580, out, 1)
        self.assertEqual(out[0], 1, "expected INT 13h (IRQ11) handler to run after FDC SEEK")
        # SENSE INTERRUPT STATUS (08h) should report SE (0x20) and cylinder 3.
        self.lib.pc98_port_out(self.m, 0x92, 0x08, 1)
        st0 = self.lib.pc98_port_in(self.m, 0x92, 1)
        pcn = self.lib.pc98_port_in(self.m, 0x92, 1)
        self.assertEqual(st0 & 0xF0, 0x20)
        self.assertEqual(pcn, 0x03)

    def test_pit1_beep_tone_and_ppi_gate(self):
        self.lib.pc98_read_opna_pcm.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t]
        self.lib.pc98_read_opna_pcm.restype = ctypes.c_size_t
        pcm = (ctypes.c_int16 * (480 * 2))()
        self.assertEqual(self.lib.pc98_read_opna_pcm(self.m, pcm, 480), 480)
        self.assertTrue(all(v == 0 for v in pcm))
        # ITF default: PIT ch1 (73h/77h) mode 3 lo/hi, divisor 1229.
        self.lib.pc98_port_out(self.m, 0x77, 0x76, 1)
        self.lib.pc98_port_out(self.m, 0x73, 0xCD, 1)
        self.lib.pc98_port_out(self.m, 0x73, 0x04, 1)
        self.lib.pc98_port_out(self.m, 0x37, 0x06, 1)  # clear PC3: gate open
        self.assertEqual(self.lib.pc98_read_opna_pcm(self.m, pcm, 480), 480)
        samples = list(pcm[0::2])
        self.assertTrue(any(s != 0 for s in samples))
        trans = sum(1 for a, b in zip(samples, samples[1:])
                    if (a < 0) != (b < 0))
        self.assertTrue(36 <= trans <= 44, trans)  # ~2000 Hz over 10 ms
        silent = (ctypes.c_int16 * (480 * 2))()
        self.lib.pc98_port_out(self.m, 0x37, 0x07, 1)  # set PC3: gate closed
        self.assertEqual(self.lib.pc98_read_opna_pcm(self.m, silent, 480), 480)
        self.assertTrue(all(v == 0 for v in silent))

    def test_machine_model_selector_and_pegc_presence(self):
        self.assertEqual(self.lib.pc98_get_machine_model(self.m), 2)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x9A4, 1), 0xA2)
        self.lib.pc98_port_out(self.m, 0x9A0, 0x0A, 1)
        self.assertTrue(self.lib.pc98_port_in(self.m, 0x9A0, 1) & 1)
        for model, sig, pegc in ((0, 0xA0, 0), (1, 0xA1, 0), (2, 0xA2, 1)):
            self.lib.pc98_set_machine_model(self.m, model)
            self.assertEqual(self.lib.pc98_get_machine_model(self.m), model)
            self.assertEqual(self.lib.pc98_port_in(self.m, 0x9A4, 1), sig)
            self.lib.pc98_port_out(self.m, 0x9A0, 0x0A, 1)
            self.assertEqual(self.lib.pc98_port_in(self.m, 0x9A0, 1) & 1, pegc)


    def test_text_gdc_csrr_reads_back_cursor_address(self):
        # Before CSRR, DATA READY (bit 0) must stay clear.
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x60, 1) & 0x01, 0)
        # Program Text GDC cursor address via CSRW (0x49) to 0x1234.
        self.lib.pc98_port_out(self.m, 0x62, 0x49, 1)
        self.lib.pc98_port_out(self.m, 0x60, 0x34, 1)
        self.lib.pc98_port_out(self.m, 0x60, 0x12, 1)
        self.lib.pc98_port_out(self.m, 0x60, 0x00, 1)
        # Issue CSRR (0xE0) and read 5 response bytes from port 0x62.
        self.lib.pc98_port_out(self.m, 0x62, 0xE0, 1)
        got = []
        for _ in range(5):
            self.assertEqual(self.lib.pc98_port_in(self.m, 0x60, 1) & 0x01, 1)
            got.append(self.lib.pc98_port_in(self.m, 0x62, 1))
        self.assertEqual(got, [0x34, 0x12, 0x00, 0x00, 0x00])
        # Once drained, DATA READY clears again.
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x60, 1) & 0x01, 0)

    def test_dipsw_ports_and_api(self):
        self.lib.pc98_set_dipsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        self.lib.pc98_set_dipsw.restype = None
        self.lib.pc98_get_dipsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        self.lib.pc98_get_dipsw.restype = None

        out = (ctypes.c_uint8 * 3)()
        self.lib.pc98_get_dipsw(self.m, out)
        self.assertEqual(list(out), [0x3E, 0x73, 0x7B])

        # Port 0x31 exposes SW2 (dipsw[1]); software DIPSW ports expose all three.
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x31, 1), 0x73)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x841E, 1), 0x3E)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x851E, 1), 0x73)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x861E, 1), 0x7B)

        # Writes to software DIPSW ports are gated by port 0x8F1F (0x80 unlocks, 0xC0 locks).
        self.lib.pc98_port_out(self.m, 0x851E, 0x63, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x851E, 1), 0x73)
        self.lib.pc98_port_out(self.m, 0x8F1F, 0x80, 1)
        self.lib.pc98_port_out(self.m, 0x851E, 0x63, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x851E, 1), 0x63)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x31, 1), 0x63)
        self.lib.pc98_port_out(self.m, 0x8F1F, 0xC0, 1)
        self.lib.pc98_port_out(self.m, 0x851E, 0x73, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x851E, 1), 0x63)

        # API setter updates all three banks including 0x7FDD mirror bits.
        vals = (ctypes.c_uint8 * 3)(0x2E, 0x63, 0x5B)
        self.lib.pc98_set_dipsw(self.m, vals)
        self.lib.pc98_get_dipsw(self.m, out)
        self.assertEqual(list(out), [0x2E, 0x63, 0x5B])
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x31, 1), 0x63)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x841E, 1), 0x2E)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x861E, 1), 0x5B)

    def test_memsw_defaults_and_api_roundtrip(self):
        self.lib.pc98_set_memsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        self.lib.pc98_set_memsw.restype = None
        self.lib.pc98_get_memsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        self.lib.pc98_get_memsw.restype = None

        out = (ctypes.c_uint8 * 8)()
        self.lib.pc98_get_memsw(self.m, out)
        self.assertEqual(list(out), [0x48, 0x05, 0x04, 0x00, 0x01, 0x00, 0x00, 0x6E])

        custom = (ctypes.c_uint8 * 8)(0x48, 0x05, 0x04, 0x08, 0x01, 0x10, 0x20, 0x6E)
        self.lib.pc98_set_memsw(self.m, custom)
        self.lib.pc98_get_memsw(self.m, out)
        self.assertEqual(list(out), [0x48, 0x05, 0x04, 0x08, 0x01, 0x10, 0x20, 0x6E])
        for i, expected in enumerate([0x48, 0x05, 0x04, 0x08, 0x01, 0x10, 0x20, 0x6E]):
            buf = (ctypes.c_uint8 * 1)()
            self.lib.pc98_mem_read(self.m, 0xA3FE2 + 4 * i, buf, 1)
            self.assertEqual(buf[0], expected)

    def _setup_irq1_capture_handler(self, handler_seg=0x0200, flag_off=0x0500):
        # Handler at handler_seg:0000:
        #   push ds; push bx; xor bx, bx; mov ds, bx
        #   mov [flag_off+0], ax
        #   mov [flag_off+2], ss
        #   mov [flag_off+4], sp
        #   mov byte ptr [flag_off+6], 1
        #   pop bx; pop ds; iret
        code = (
            b"\x1E\x53\x31\xDB\x8E\xDB"
            + b"\xA3" + struct.pack("<H", flag_off)
            + b"\x8C\x16" + struct.pack("<H", flag_off + 2)
            + b"\x89\x26" + struct.pack("<H", flag_off + 4)
            + b"\xC6\x06" + struct.pack("<H", flag_off + 6) + b"\x01"
            + b"\x5B\x1F\xCF"
        )
        self.lib.pc98_mem_write(self.m, handler_seg << 4, code, len(code))
        ivt = struct.pack("<HH", 0x0000, handler_seg)
        self.lib.pc98_mem_write(self.m, 0x09 * 4, ivt, 4)
        self.lib.pc98_mem_write(self.m, flag_off, b"\x00" * 8, 8)
        self.lib.pc98_port_out(self.m, 0x02, 0x00, 1)  # unmask IRQ1
        self.lib.pc98_kbd_push.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        self.lib.pc98_kbd_push(self.m, b"\x1C", 1)

    def test_wait_for_if_respects_sti_interrupt_shadow(self):
        self._setup_irq1_capture_handler(handler_seg=0x0200, flag_off=0x0500)
        # cli (1); mov ax, 1 (2); sti (3); mov ax, 0x1234 (4); nop (5); jmp $
        guest = b"\xFA\xB8\x01\x00\xFB\xB8\x34\x12\x90\xEB\xFE"
        self.lib.pc98_mem_write(self.m, 0x01000, guest, len(guest))
        self.lib.pc98_run.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
        # Stop right before STI (IF=0) so try_irq1 enters wait_for_if at STI.
        self.lib.pc98_run(self.m, 0x0100, 0x0000, 2)
        self.lib.pc98_run_continue.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        self.lib.pc98_run_continue(self.m, 20)
        buf = (ctypes.c_uint8 * 8)()
        self.lib.pc98_mem_read(self.m, 0x0500, buf, 8)
        ax, ss, sp, hit = struct.unpack("<HHHB", bytes(buf[:7]))
        self.assertEqual(hit, 1, "INT 09h did not fire")
        self.assertEqual(ax, 0x1234, f"INT 09h fired inside STI shadow (AX={ax:#06x})")

    def test_wait_for_if_respects_mov_ss_interrupt_shadow(self):
        self._setup_irq1_capture_handler(handler_seg=0x0200, flag_off=0x0510)
        # cli (1); mov bx, 0x0500 (2); mov cx, 0x0200 (3); mov dx, 0x0300 (4);
        # mov ss, dx (5); mov sp, cx (6); sti (7); mov ss, bx (8); mov sp, cx (9); nop; jmp $
        guest = (
            b"\xFA"              # cli
            b"\xBB\x00\x05"      # mov bx, 0x0500
            b"\xB9\x00\x02"      # mov cx, 0x0200
            b"\xBA\x00\x03"      # mov dx, 0x0300
            b"\x8E\xD2"          # mov ss, dx
            b"\xBC\x00\x04"      # mov sp, 0x0400
            b"\xFB"              # sti
            b"\x8E\xD3"          # mov ss, bx
            b"\x89\xCC"          # mov sp, cx
            b"\x90"              # nop
            b"\xEB\xFE"          # jmp $
        )
        self.lib.pc98_mem_write(self.m, 0x01000, guest, len(guest))
        self.lib.pc98_run.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
        # Stop right before STI (IF=0) so wait_for_if steps STI -> MOV SS, BX -> MOV SP, CX.
        self.lib.pc98_run(self.m, 0x0100, 0x0000, 6)
        self.lib.pc98_run_continue.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        self.lib.pc98_run_continue(self.m, 20)
        buf = (ctypes.c_uint8 * 8)()
        self.lib.pc98_mem_read(self.m, 0x0510, buf, 8)
        ax, ss, sp, hit = struct.unpack("<HHHB", bytes(buf[:7]))
        self.assertEqual(hit, 1, "INT 09h did not fire")
        self.assertEqual(ss, 0x0500, f"INT 09h fired before MOV SS (SS={ss:#06x})")
        # Handler runs after push IP/CS/FLAGS (6 bytes) + push DS + push BX (4 bytes) = 10 bytes.
        self.assertEqual(sp, 0x0200 - 10, f"INT 09h fired inside MOV SS shadow (SP={sp:#06x})")

    def test_trace_enabled_does_not_starve_emu_lock(self):
        import time
        self.lib.pc98_trace_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_emu_lock.argtypes = [ctypes.c_void_p]
        self.lib.pc98_emu_unlock.argtypes = [ctypes.c_void_p]
        self.lib.pc98_worker_set_running.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64]
        self.lib.pc98_run.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
        self.lib.pc98_mem_write(self.m, 0x01000, b"\xEB\xFE", 2)  # jmp $
        self.lib.pc98_run(self.m, 0x0100, 0x0000, 1)
        self.lib.pc98_trace_enable(self.m, 1)
        self.lib.pc98_worker_set_running(self.m, 1, 0)
        try:
            max_wait = 0.0
            for _ in range(10):
                time.sleep(0.005)
                t0 = time.monotonic()
                self.lib.pc98_emu_lock(self.m)
                elapsed = time.monotonic() - t0
                if elapsed > max_wait:
                    max_wait = elapsed
                self.lib.pc98_emu_unlock(self.m)
            self.assertLess(max_wait, 0.25, f"pc98_emu_lock stalled for {max_wait:.3f}s")
        finally:
            self.lib.pc98_worker_set_running(self.m, 0, 0)
            self.lib.pc98_trace_enable(self.m, 0)

    def test_self_overwriting_rep_stosb_completes_loop(self):
        # Issue #360 minimal reproducer + FD98.COM v3.13 pattern:
        #   mov ax, cs; mov ds, ax; mov es, ax; cld
        #   mov ax, 0x1234; push ax
        #   mov di, wipe_start; mov cx, end_rep - wipe_start; xor al, al
        # wipe_start: rep stosb
        # end_rep: pop ax; hlt
        self.lib.pc98_run.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
        self.lib.pc98_set_stop_addrs.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
        code_seg = 0x0100
        code_base = code_seg << 4
        rep_off = 0x0113
        end_rep = rep_off + 2
        hlt_off = end_rep + 1
        for name, actual_wipe, actual_count in [
            ("direct_2b", rep_off, 2),                  # DI starts right on F3 AA
            ("fd98_pattern", 0x0100, end_rep - 0x0100), # wipes earlier bytes through F3 AA
        ]:
            with self.subTest(case=name):
                code = (
                    b"\x8C\xC8"                                # 0100: mov ax, cs
                    b"\x8E\xD8"                                # 0102: mov ds, ax
                    b"\x8E\xC0"                                # 0104: mov es, ax
                    b"\xFC"                                    # 0106: cld
                    b"\xB8\x34\x12"                            # 0107: mov ax, 0x1234
                    b"\x50"                                    # 010A: push ax
                    b"\xBF" + struct.pack("<H", actual_wipe)   # 010B: mov di, wipe_off
                    + b"\xB9" + struct.pack("<H", actual_count)  # 010E: mov cx, count
                    + b"\x32\xC0"                              # 0111: xor al, al
                    + b"\xF3\xAA"                              # 0113: rep stosb
                    + b"\x58"                                  # 0115: pop ax
                    + b"\xF4"                                  # 0116: hlt
                )
                self.lib.pc98_mem_write(self.m, code_base + 0x0100, code, len(code))
                stop = (ctypes.c_uint32 * 1)(code_base + hlt_off)
                self.lib.pc98_set_stop_addrs(self.m, stop, 1)
                try:
                    self.lib.pc98_run(self.m, code_seg, 0x0100, 500)
                finally:
                    self.lib.pc98_set_stop_addrs(self.m, None, 0)
                regs = Pc98Regs()
                self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
                wiped = (ctypes.c_uint8 * actual_count)()
                self.lib.pc98_mem_read(self.m, code_base + actual_wipe, wiped, actual_count)
                self.assertEqual(regs.ip, hlt_off, f"IP={regs.ip:#x} expected {hlt_off:#x}")
                self.assertEqual(regs.ax, 0x1234, f"AX={regs.ax:#x}")
                self.assertEqual(regs.cx, 0, f"CX={regs.cx:#x}")
                self.assertEqual(regs.di, end_rep, f"DI={regs.di:#x}")
                self.assertEqual(bytes(wiped), b"\x00" * actual_count)

    def test_self_overwriting_rep_stosb_reverse_and_stosw(self):
        self.lib.pc98_run.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
        self.lib.pc98_set_stop_addrs.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
        code_seg = 0x0100
        code_base = code_seg << 4
        # Reverse (STD) rep stosb wiping 0114..0112 (inclusive of F3 AA at 0113..0114)
        code = (
            b"\x8C\xC8\x8E\xD8\x8E\xC0"  # 0100..0105: ds=es=cs
            b"\xFD"                      # 0106: std
            b"\xB8\x78\x56"              # 0107: mov ax, 0x5678
            b"\x50"                      # 010A: push ax
            b"\xBF\x14\x01"              # 010B: mov di, 0x0114 (last byte of F3 AA)
            b"\xB9\x03\x00"              # 010E: mov cx, 3
            b"\x32\xC0"                  # 0111: xor al, al
            b"\xF3\xAA"                  # 0113: rep stosb
            b"\xFC"                      # 0115: cld
            b"\x58"                      # 0116: pop ax
            b"\xF4"                      # 0117: hlt
        )
        self.lib.pc98_mem_write(self.m, code_base + 0x0100, code, len(code))
        stop = (ctypes.c_uint32 * 1)(code_base + 0x0117)
        self.lib.pc98_set_stop_addrs(self.m, stop, 1)
        try:
            self.lib.pc98_run(self.m, code_seg, 0x0100, 500)
        finally:
            self.lib.pc98_set_stop_addrs(self.m, None, 0)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        wiped = (ctypes.c_uint8 * 3)()
        self.lib.pc98_mem_read(self.m, code_base + 0x0112, wiped, 3)
        self.assertEqual(regs.ip, 0x0117)
        self.assertEqual(regs.ax, 0x5678)
        self.assertEqual(regs.cx, 0)
        self.assertEqual(regs.di, 0x0111)
        self.assertEqual(bytes(wiped), b"\x00\x00\x00")

        # Forward (CLD) rep stosw wiping 0211..0214 (overlapping F3 AB at 0213..0214)
        code_w = (
            b"\x8C\xC8\x8E\xD8\x8E\xC0"  # 0200..0205
            b"\xFC"                      # 0206: cld
            b"\xB8\xBC\x9A"              # 0207: mov ax, 0x9ABC
            b"\x50"                      # 020A: push ax
            b"\xBF\x11\x02"              # 020B: mov di, 0x0211
            b"\xB9\x02\x00"              # 020E: mov cx, 2 (writes 0211..0214)
            b"\x33\xC0"                  # 0211: xor ax, ax
            b"\xF3\xAB"                  # 0213: rep stosw
            b"\x58"                      # 0215: pop ax
            b"\xF4"                      # 0216: hlt
        )
        self.lib.pc98_mem_write(self.m, code_base + 0x0200, code_w, len(code_w))
        stop = (ctypes.c_uint32 * 1)(code_base + 0x0216)
        self.lib.pc98_set_stop_addrs(self.m, stop, 1)
        try:
            self.lib.pc98_run(self.m, code_seg, 0x0200, 500)
        finally:
            self.lib.pc98_set_stop_addrs(self.m, None, 0)
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        wiped_w = (ctypes.c_uint8 * 4)()
        self.lib.pc98_mem_read(self.m, code_base + 0x0211, wiped_w, 4)
        self.assertEqual(regs.ip, 0x0216)
        self.assertEqual(regs.ax, 0x9ABC)
        self.assertEqual(regs.cx, 0)
        self.assertEqual(regs.di, 0x0215)
        self.assertEqual(bytes(wiped_w), b"\x00\x00\x00\x00")

    def test_mouse_irq13_wall_clock_pacing_in_realtime_mode(self):
        import struct
        import time
        import back_console as bc

        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        cfg.ext_ram_mb = 1
        cfg.timer_irq = 2
        cfg.timer_cpu_hz = 8_000_000
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        try:
            # Install INT 15h ISR at 0900:0000: inc word ptr [0x0900:0x0100]; EOI slave+master; iret
            isr_seg = 0x0900
            isr_off = 0x0000
            isr = (
                b"\x50"                  # push ax
                b"\x2E\xFF\x06\x00\x01"  # inc word ptr cs:[0x0100]
                b"\xB0\x20\xE6\x08"      # out 0x08, 0x20 (slave EOI)
                b"\xB0\x20\xE6\x00"      # out 0x00, 0x20 (master EOI)
                b"\x58"                  # pop ax
                b"\xCF"                  # iret
            )
            self.lib.pc98_mem_write(m, isr_seg * 16 + isr_off, isr, len(isr))
            vec = struct.pack("<HH", isr_off, isr_seg)
            self.lib.pc98_mem_write(m, 0x15 * 4, vec, 4)
            zero2 = b"\x00\x00"
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0100, zero2, 2)

            # Unmask master IR7 and slave IR5, enable bus mouse IRQ13 (120 Hz)
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)
            self.lib.pc98_port_out(m, 0x0A, 0xDF, 1)
            self.lib.pc98_port_out(m, 0x7FDF, 0x90, 1)
            self.lib.pc98_port_out(m, 0x7FDF, 0x08, 1)

            # Tight loop: sti; nop; jmp $-1 at 0800:0000
            loop = b"\xFB\x90\xEB\xFD"
            self.lib.pc98_mem_write(m, 0x08000, loop, len(loop))

            # 200k instructions takes << 8ms on host; instruction-count pacing
            # (8M / 120 = 66.7k) would fire ~3 IRQs here, wall-clock fires 0.
            self.lib.pc98_run(m, 0x0800, 0x0000, 200_000)
            cnt_buf = (ctypes.c_uint8 * 2)()
            self.lib.pc98_mem_read(m, isr_seg * 16 + 0x0100, cnt_buf, 2)
            cnt_fast = struct.unpack("<H", bytes(cnt_buf))[0]
            self.assertLessEqual(cnt_fast, 1, f"INT 15h burst-fired {cnt_fast} times in fast slice")

            # After >30ms wall time, at least 1 INT 15h must fire.
            time.sleep(0.030)
            self.lib.pc98_run_continue(m, 50_000)
            self.lib.pc98_mem_read(m, isr_seg * 16 + 0x0100, cnt_buf, 2)
            cnt_after = struct.unpack("<H", bytes(cnt_buf))[0]
            self.assertGreater(cnt_after, cnt_fast, "INT 15h did not fire after 30ms wall time")
        finally:
            self.lib.pc98_destroy(m)

    def test_mouse_irq13_does_not_reenter_before_eoi(self):
        import struct
        import back_console as bc

        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        cfg.ext_ram_mb = 1
        cfg.timer_irq = 1
        cfg.timer_cpu_hz = 2_457_600
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        try:
            # INT 15h ISR that re-enables IF without sending EOI:
            # inc word ptr cs:[0x0100]; sti; iret
            isr_seg = 0x0900
            isr_off = 0x0000
            isr = (
                b"\x2E\xFF\x06\x00\x01"  # inc word ptr cs:[0x0100]
                b"\xFB"                  # sti
                b"\xCF"                  # iret
            )
            self.lib.pc98_mem_write(m, isr_seg * 16 + isr_off, isr, len(isr))
            self.lib.pc98_mem_write(m, 0x15 * 4, struct.pack("<HH", isr_off, isr_seg), 4)
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0100, b"\x00\x00", 2)

            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)    # unmask master IR7
            self.lib.pc98_port_out(m, 0x0A, 0xDF, 1)    # unmask slave IR5
            self.lib.pc98_port_out(m, 0x7FDF, 0x90, 1)  # port C = 0 (IRQ13 enabled)
            self.lib.pc98_port_out(m, 0x7FDF, 0x08, 1)

            self.lib.pc98_mem_write(m, 0x08000, b"\xFB\x90\xEB\xFD", 4)
            self.lib.pc98_run(m, 0x0800, 0x0000, 500_000)

            cnt_buf = (ctypes.c_uint8 * 2)()
            self.lib.pc98_mem_read(m, isr_seg * 16 + 0x0100, cnt_buf, 2)
            cnt = struct.unpack("<H", bytes(cnt_buf))[0]
            self.assertEqual(cnt, 1, f"INT 15h re-entered before EOI (count={cnt})")
        finally:
            self.lib.pc98_destroy(m)

    def test_mpu401_midi_toggle_and_tx_buffer(self):
        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_set_midi_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_midi_enabled.restype = None
        self.lib.pc98_get_midi_enabled.argtypes = [ctypes.c_void_p]
        self.lib.pc98_get_midi_enabled.restype = ctypes.c_int
        self.lib.pc98_read_midi_tx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
        self.lib.pc98_read_midi_tx.restype = ctypes.c_uint32

        # Disabled by default: ports float at 0xFF
        self.assertEqual(self.lib.pc98_get_midi_enabled(self.m), 0)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D2, 1), 0xFF)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFF)

        # Enable MPU-401: reset (0xFF) and UART mode (0x3F) ACK with 0xFE
        self.lib.pc98_set_midi_enabled(self.m, 1)
        self.assertEqual(self.lib.pc98_get_midi_enabled(self.m), 1)
        self.lib.pc98_port_out(self.m, 0xE0D2, 0xFF, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D2, 1) & 0xC0, 0x00)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D2, 1) & 0xC0, 0x80)

        self.lib.pc98_port_out(self.m, 0xE0D2, 0x3F, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)

        # Data writes go into the MIDI TX ring buffer
        for b in (0x90, 0x3C, 0x7F):
            self.lib.pc98_port_out(self.m, 0xE0D0, b, 1)
        buf = (ctypes.c_uint8 * 16)()
        n = self.lib.pc98_read_midi_tx(self.m, buf, 16)
        self.assertEqual(n, 3)
        self.assertEqual(bytes(buf[:n]), bytes([0x90, 0x3C, 0x7F]))

    def test_mpu401_intelligent_mode_commands_and_wtsd(self):
        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_set_midi_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_midi_enabled.restype = None
        self.lib.pc98_read_midi_tx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
        self.lib.pc98_read_midi_tx.restype = ctypes.c_uint32

        self.lib.pc98_set_midi_enabled(self.m, 1)

        # Reset enters intelligent mode and ACKs with 0xFE
        self.lib.pc98_port_out(self.m, 0xE0D2, 0xFF, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)

        # 0xD0 (Want to Send Data) forwards a complete MIDI message to TX
        self.lib.pc98_port_out(self.m, 0xE0D2, 0xD0, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)
        for b in (0xB0, 0x7C, 0x00):
            self.lib.pc98_port_out(self.m, 0xE0D0, b, 1)

        # 0xC2 (Timebase 48), 0xE0 (Set Tempo) + param, 0x94 (CTH off),
        # 0xE7 (Set CTH interval) + param, 0x95 (CTH on).
        # Parameter bytes (0x78, 0x04) must NOT leak into MIDI TX.
        self.lib.pc98_port_out(self.m, 0xE0D2, 0xC2, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)

        self.lib.pc98_port_out(self.m, 0xE0D2, 0xE0, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)
        self.lib.pc98_port_out(self.m, 0xE0D0, 0x78, 1)

        self.lib.pc98_port_out(self.m, 0xE0D2, 0x94, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)

        self.lib.pc98_port_out(self.m, 0xE0D2, 0xE7, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)
        self.lib.pc98_port_out(self.m, 0xE0D0, 0x04, 1)

        self.lib.pc98_port_out(self.m, 0xE0D2, 0x95, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)

        # Only the WTSD MIDI message should be in the TX buffer
        buf = (ctypes.c_uint8 * 32)()
        n = self.lib.pc98_read_midi_tx(self.m, buf, 32)
        self.assertEqual(bytes(buf[:n]), bytes([0xB0, 0x7C, 0x00]))

        # Stray data writes outside WTSD/UART/command-param must not leak into TX
        self.lib.pc98_port_out(self.m, 0xE0D0, 0x90, 1)
        n = self.lib.pc98_read_midi_tx(self.m, buf, 32)
        self.assertEqual(n, 0)

        # Program Change (2-byte message) via 0xD1 WTSD
        self.lib.pc98_port_out(self.m, 0xE0D2, 0xD1, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)
        self.lib.pc98_port_out(self.m, 0xE0D0, 0xC1, 1)
        self.lib.pc98_port_out(self.m, 0xE0D0, 0x28, 1)
        self.lib.pc98_port_out(self.m, 0xE0D0, 0x55, 1)  # outside WTSD -> ignored
        n = self.lib.pc98_read_midi_tx(self.m, buf, 32)
        self.assertEqual(bytes(buf[:n]), bytes([0xC1, 0x28]))

        # SysEx via 0xDF WTSD
        self.lib.pc98_port_out(self.m, 0xE0D2, 0xDF, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0xE0D0, 1), 0xFE)
        sysex = bytes([0xF0, 0x41, 0x10, 0x42, 0x12, 0xF7])
        for b in sysex:
            self.lib.pc98_port_out(self.m, 0xE0D0, b, 1)
        self.lib.pc98_port_out(self.m, 0xE0D0, 0x77, 1)  # after F7 -> ignored
        n = self.lib.pc98_read_midi_tx(self.m, buf, 32)
        self.assertEqual(bytes(buf[:n]), sysex)

    def test_mpu401_clock_to_host_and_ir6_delivery(self):
        import struct
        import back_console as bc

        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_set_midi_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_midi_enabled.restype = None

        cfg = bc.Pc98Config()
        cfg.ext_ram_mb = 1
        cfg.timer_irq = 1
        cfg.timer_cpu_hz = 100000
        cfg.gdc_vsync = 0
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.lib.pc98_set_midi_enabled(m, 1)

            # Hook IVT vector 0x0E (default PC-98 master IR6 / INT 2)
            # Handler at 0000:0800: IN AL, E0D0h; MOV CS:[0900h], AL; INC byte CS:[0901h];
            # MOV AL, 20h; OUT 00h, AL; IRET
            code = bytes([
                0x50,                    # push ax
                0x52,                    # push dx
                0xBA, 0xD0, 0xE0,        # mov dx, 0xE0D0
                0xEC,                    # in al, dx
                0x2E, 0xA2, 0x00, 0x09,  # mov cs:[0x0900], al
                0x2E, 0xFE, 0x06, 0x01, 0x09,  # inc byte cs:[0x0901]
                0xB0, 0x20,              # mov al, 0x20
                0xE6, 0x00,              # out 0x00, al
                0x5A,                    # pop dx
                0x58,                    # pop ax
                0xCF,                    # iret
            ])
            # Loop at 0000:0700: STI; NOP; JMP $
            loop = bytes([0xFB, 0x90, 0xEB, 0xFD])
            self.lib.pc98_mem_write(m, 0x0800, code, len(code))
            self.lib.pc98_mem_write(m, 0x0700, loop, len(loop))
            self.lib.pc98_mem_write(m, 0x0900, bytes([0, 0]), 2)
            ivt = struct.pack("<HH", 0x0800, 0x0000)
            self.lib.pc98_mem_write(m, 4 * 0x0E, ivt, 4)

            # Unmask only IR6 on master PIC (mask = 0xBF)
            self.lib.pc98_port_out(m, 0x02, 0xBF, 1)

            # Reset, timebase 48, tempo 120, CTH interval 4 (>>2 = 1 -> 96 Hz), enable CTH
            self.lib.pc98_port_out(m, 0xE0D2, 0xFF, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0xE0D0, 1), 0xFE)
            self.lib.pc98_port_out(m, 0xE0D2, 0xC2, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0xE0D0, 1), 0xFE)
            self.lib.pc98_port_out(m, 0xE0D2, 0xE0, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0xE0D0, 1), 0xFE)
            self.lib.pc98_port_out(m, 0xE0D0, 0x78, 1)
            self.lib.pc98_port_out(m, 0xE0D2, 0xE7, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0xE0D0, 1), 0xFE)
            self.lib.pc98_port_out(m, 0xE0D0, 0x04, 1)
            self.lib.pc98_port_out(m, 0xE0D2, 0x95, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0xE0D0, 1), 0xFE)

            # At 100kHz, 0xE7 0x04 (>>2 = 1 -> 96 Hz, ~1041 cyc/tick) fires 7
            # ticks across 20000 cycles in slice chunks, whereas buggy 24 Hz
            # (cth_rate = 4, ~4167 cyc/tick) fires at most 4.
            self.lib.pc98_run(m, 0x0000, 0x0700, 20000)

            out = (ctypes.c_uint8 * 2)()
            self.lib.pc98_mem_read(m, 0x0900, out, 2)
            self.assertGreaterEqual(out[1], 5, f"Expected >=5 IR6 ticks at 96 Hz, got {out[1]}")
            self.assertEqual(out[0], 0xFD, "Expected 0xFD clock-to-host byte on 0xE0D0")
        finally:
            self.lib.pc98_destroy(m)

    def test_slave_pic_mouse_and_opna_do_not_nest_isr(self):
        """Mouse (slave IR5) and OPNA (slave IR4) must not both enter service
        simultaneously; otherwise an ISR that reads slave ISR (OCW3=0Bh) after
        sending slave EOI sees the other bit set and skips master EOI."""
        import struct
        import time
        import back_console as bc

        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 1
        cfg.timer_cpu_hz = 2_457_600
        cfg.gdc_vsync = 0
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.assertEqual(self.lib.pc98_enable_opna(m), 0)
            isr_seg = 0x0900
            # Slave IR4 (INT 14h, OPNA): reset Timer A, send slave EOI,
            # read slave ISR (OCW3=0Bh); skip master EOI if another bit is set.
            opna_isr = (
                b"\x50\x52"                            # push ax, dx
                b"\xBA\x88\x01\xB0\x27\xEE"            # out 188h, 27h
                b"\xBA\x8A\x01\xB0\x3F\xEE"            # out 18Ah, 3Fh (reset Timer A)
                b"\xB0\x20\xE6\x08"                    # mov al, 20h; out 08h, al
                b"\xB0\x0B\xE6\x08"                    # mov al, 0Bh; out 08h, al
                b"\xE4\x08"                            # in al, 08h
                b"\x2E\x08\x06\x00\x01"                # or cs:[0100h], al
                b"\x2E\xFF\x06\x02\x01"                # inc word cs:[0102h]
                b"\x84\xC0\x75\x04"                    # test al, al; jnz skip
                b"\xB0\x20\xE6\x00"                    # mov al, 20h; out 00h, al
                b"\x5A\x58\xCF"                        # pop dx, ax; iret
            )
            # Slave IR5 (INT 15h, Mouse): enable IF briefly so OPNA could nest if buggy,
            # then send slave EOI, check slave ISR, and send master EOI only if 0.
            mouse_isr = (
                b"\x50"                                # push ax
                b"\xFB"                                # sti (allow nesting if core permits)
                b"\x90\x90\x90\x90"                    # nop x4
                b"\xFA"                                # cli
                b"\xB0\x20\xE6\x08"                    # mov al, 20h; out 08h, al
                b"\xB0\x0B\xE6\x08"                    # mov al, 0Bh; out 08h, al
                b"\xE4\x08"                            # in al, 08h
                b"\x2E\x08\x06\x01\x01"                # or cs:[0101h], al
                b"\x2E\xFF\x06\x04\x01"                # inc word cs:[0104h]
                b"\x84\xC0\x75\x04"                    # test al, al; jnz skip
                b"\xB0\x20\xE6\x00"                    # mov al, 20h; out 00h, al
                b"\x58\xCF"                            # pop ax; iret
            )
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0000, opna_isr, len(opna_isr))
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0040, mouse_isr, len(mouse_isr))
            self.lib.pc98_mem_write(m, 0x14 * 4, struct.pack("<HH", 0x0000, isr_seg), 4)
            self.lib.pc98_mem_write(m, 0x15 * 4, struct.pack("<HH", 0x0040, isr_seg), 4)
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0100, b"\x00" * 6, 6)

            # Unmask cascade (IR7) on master, IR4 (OPNA) & IR5 (Mouse) on slave
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)
            self.lib.pc98_port_out(m, 0x0A, 0xCF, 1)
            # Enable mouse interrupts
            self.lib.pc98_port_out(m, 0x7FDF, 0x90, 1)
            self.lib.pc98_port_out(m, 0x7FDF, 0x08, 1)
            # Enable OPNA Timer A (fast overflow) with IRQ
            for reg, val in ((0x24, 0xFF), (0x25, 0x03), (0x27, 0x3F)):
                self.lib.pc98_port_out(m, 0x188, reg, 1)
                self.lib.pc98_port_out(m, 0x18A, val, 1)

            time.sleep(0.002)
            self.lib.pc98_mem_write(m, 0x08000, b"\xFB\x90\xEB\xFD", 4)
            self.lib.pc98_run(m, 0x0800, 0x0000, 400_000)

            buf = (ctypes.c_uint8 * 6)()
            self.lib.pc98_mem_read(m, isr_seg * 16 + 0x0100, buf, 6)
            opna_seen, mouse_seen = buf[0], buf[1]
            opna_cnt, mouse_cnt = struct.unpack("<HH", bytes(buf[2:6]))
            self.assertEqual(opna_seen, 0, f"OPNA ISR saw nested slave ISR bits 0x{opna_seen:02X}")
            self.assertEqual(mouse_seen, 0, f"Mouse ISR saw nested slave ISR bits 0x{mouse_seen:02X}")
            self.assertGreaterEqual(opna_cnt, 1, "Expected OPNA ISR to fire")
            self.assertGreaterEqual(mouse_cnt, 1, "Expected Mouse ISR to fire")
        finally:
            self.lib.pc98_destroy(m)

    def test_bios_default_int13_sends_slave_and_master_eoi(self):
        """POST's default slave PIC vectors (INT 10h-17h, including FDC INT 13h)
        must issue slave+master EOI so chaining to the BIOS vector does not leave
        slave_isr latched and block OPNA/mouse interrupts."""
        import pathlib
        import struct
        import back_console as bc

        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 0
        cfg.gdc_vsync = 0
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            banks_dir = pathlib.Path(__file__).resolve().parents[2] / "dist" / "banks"
            for i in range(8):
                d = (banks_dir / f"pc98bank{i}.bin").read_bytes()
                self.lib.pc98_load_bank(m, i, d, len(d))
            # Run POST far enough to populate IVT 00h..1Fh
            self.lib.pc98_run(m, 0xFFFF, 0x0000, 2_000_000)

            ivt = (ctypes.c_uint8 * 4)()
            self.lib.pc98_mem_read(m, 4 * 0x13, ivt, 4)
            off13, seg13 = struct.unpack("<HH", bytes(ivt))
            self.assertEqual(seg13, 0xF800)

            # Check the stub code at F800:off13 issues OUT 08h, 20h (B0 20 E6 08)
            stub = (ctypes.c_uint8 * 24)()
            self.lib.pc98_mem_read(m, (seg13 << 4) + off13, stub, 24)
            self.assertIn(b"\xb0\x20\xe6\x08", bytes(stub),
                          f"INT 13h default stub at {seg13:04X}:{off13:04X} lacks slave EOI")
            self.assertIn(b"\xb0\x20\xe6\x00", bytes(stub),
                          f"INT 13h default stub at {seg13:04X}:{off13:04X} lacks master EOI")
        finally:
            self.lib.pc98_destroy(m)

    def test_hw_irq_uses_remapped_pic_icw2_base(self):
        """Remapping master/slave PIC via ICW2 (e.g. EMM386 0x50/0x58) must
        deliver hardware IRQs to the remapped vectors instead of hardcoded
        0x08..0x0A / 0x13..0x15."""
        import struct
        import back_console as bc

        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        cfg.ext_ram_mb = 1
        cfg.timer_irq = 1
        cfg.timer_cpu_hz = 2_457_600
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        try:
            isr_seg = 0x0900
            # Remapped slave IR5 (vector 0x58 + 5 = 0x5D) increments [0900:0100]
            isr_ok = (
                b"\x50"
                b"\x2E\xFF\x06\x00\x01"
                b"\xB0\x20\xE6\x08"
                b"\xB0\x20\xE6\x00"
                b"\x58\xCF"
            )
            # Legacy vector 0x15 increments [0900:0102] (must NOT be hit)
            isr_old = (
                b"\x50"
                b"\x2E\xFF\x06\x02\x01"
                b"\xB0\x20\xE6\x08"
                b"\xB0\x20\xE6\x00"
                b"\x58\xCF"
            )
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0000, isr_ok, len(isr_ok))
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0040, isr_old, len(isr_old))
            self.lib.pc98_mem_write(m, 0x5D * 4, struct.pack("<HH", 0x0000, isr_seg), 4)
            self.lib.pc98_mem_write(m, 0x15 * 4, struct.pack("<HH", 0x0040, isr_seg), 4)
            self.lib.pc98_mem_write(m, isr_seg * 16 + 0x0100, b"\x00\x00\x00\x00", 4)

            # Reprogram Master PIC ICW1..ICW4 (base=0x50) and Slave PIC (base=0x58)
            for port, val in (
                (0x00, 0x11), (0x02, 0x50), (0x02, 0x80), (0x02, 0x1D), (0x02, 0x7F),
                (0x08, 0x11), (0x0A, 0x58), (0x0A, 0x07), (0x0A, 0x09), (0x0A, 0xDF),
            ):
                self.lib.pc98_port_out(m, port, val, 1)

            self.lib.pc98_port_out(m, 0x7FDF, 0x90, 1)
            self.lib.pc98_port_out(m, 0x7FDF, 0x08, 1)

            self.lib.pc98_mem_write(m, 0x08000, b"\xFB\x90\xEB\xFD", 4)
            self.lib.pc98_run(m, 0x0800, 0x0000, 300_000)

            buf = (ctypes.c_uint8 * 4)()
            self.lib.pc98_mem_read(m, isr_seg * 16 + 0x0100, buf, 4)
            hit_new, hit_old = struct.unpack("<HH", bytes(buf))
            self.assertGreater(hit_new, 0, "remapped vector 0x5D was not invoked")
            self.assertEqual(hit_old, 0, f"legacy vector 0x15 was wrongly invoked ({hit_old} times)")
        finally:
            self.lib.pc98_destroy(m)

    def test_mouse_concurrent_move_and_latch_preserves_total_delta(self):
        import threading

        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_mouseif_move.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        self.lib.pc98_mouseif_move.restype = None

        self.lib.pc98_port_out(self.m, 0x7FDF, 0x90, 1)
        self.lib.pc98_port_out(self.m, 0x7FDD, 0x80, 1)

        moves = 2000
        done = threading.Event()
        sum_x = 0
        sum_y = 0

        def read_once():
            self.lib.pc98_port_out(self.m, 0x7FDD, 0x10, 1)
            self.lib.pc98_port_out(self.m, 0x7FDD, 0x80, 1)
            self.lib.pc98_port_out(self.m, 0x7FDD, 0x90, 1)
            xl = self.lib.pc98_port_in(self.m, 0x7FD9, 1) & 0xF
            self.lib.pc98_port_out(self.m, 0x7FDD, 0xB0, 1)
            xh = self.lib.pc98_port_in(self.m, 0x7FD9, 1) & 0xF
            x = (xh << 4) | xl
            if x >= 128:
                x -= 256
            self.lib.pc98_port_out(self.m, 0x7FDD, 0xD0, 1)
            yl = self.lib.pc98_port_in(self.m, 0x7FD9, 1) & 0xF
            self.lib.pc98_port_out(self.m, 0x7FDD, 0xF0, 1)
            yh = self.lib.pc98_port_in(self.m, 0x7FD9, 1) & 0xF
            y = (yh << 4) | yl
            if y >= 128:
                y -= 256
            return x, y

        def producer():
            for _ in range(moves):
                self.lib.pc98_mouseif_move(self.m, 1, 2, 0)
            done.set()

        t = threading.Thread(target=producer)
        t.start()
        while not done.is_set():
            dx, dy = read_once()
            sum_x += dx
            sum_y += dy
        t.join()
        # Drain any remaining accumulated delta.
        for _ in range(64):
            dx, dy = read_once()
            sum_x += dx
            sum_y += dy
            if dx == 0 and dy == 0:
                break

        self.assertEqual(sum_x, moves)
        self.assertEqual(sum_y, moves * 2)

    def test_fpu_fninit_cw_sw_and_arithmetic(self):
        # Verify CR0.ET is advertised, FNINIT sets CW=0x037F / SW=0x0000,
        # and x87 arithmetic sqrt((1+1)*(1+1)) == 2.
        code_base = 0x1000
        code = (
            b"\x0F\x01\xE0"          # smsw ax -> AX has CR0[15:0]
            b"\xA3\x00\x20"          # mov [0x2000], ax
            b"\xDB\xE3"              # fninit
            b"\xDD\x3E\x02\x20"      # fnstsw [0x2002]
            b"\xD9\x3E\x04\x20"      # fnstcw [0x2004]
            b"\xD9\xE8"              # fld1
            b"\xD9\xE8"              # fld1
            b"\xDE\xC1"              # faddp st(1), st(0)  -> 2
            b"\xD9\xC0"              # fld st(0)           -> 2, 2
            b"\xDE\xC9"              # fmulp st(1), st(0)  -> 4
            b"\xD9\xFA"              # fsqrt               -> 2
            b"\xDF\x1E\x06\x20"      # fistp word [0x2006]
            b"\xF4"                  # hlt
        )
        self.lib.pc98_mem_write(self.m, code_base, code, len(code))
        stop = (ctypes.c_uint32 * 1)(code_base + len(code) - 1)
        self.lib.pc98_set_stop_addrs(self.m, stop, 1)
        try:
            self.lib.pc98_run(self.m, 0x0000, code_base, 200)
        finally:
            self.lib.pc98_set_stop_addrs(self.m, None, 0)
        buf = (ctypes.c_uint8 * 8)()
        self.lib.pc98_mem_read(self.m, 0x2000, buf, 8)
        cr0_lo, sw, cw, result = struct.unpack("<HHHH", bytes(buf))
        self.assertTrue(cr0_lo & 0x0010, f"CR0.ET not set: {cr0_lo:#06x}")
        self.assertEqual(sw, 0x0000, f"FNSTSW={sw:#06x}")
        self.assertEqual(cw, 0x037F, f"FNSTCW={cw:#06x}")
        self.assertEqual(result, 2, f"x87 result={result}")

    def test_fpu_cr0_em_ts_mp_raise_nm(self):
        # Install INT 07h (#NM) handler at 0x0000:0x1800 that increments [0x2010] and stops.
        ivt7 = struct.pack("<HH", 0x1800, 0x0000)
        self.lib.pc98_mem_write(self.m, 7 * 4, ivt7, 4)
        nm_handler = b"\xFE\x06\x10\x20\xF4"  # inc byte [0x2010]; hlt
        self.lib.pc98_mem_write(self.m, 0x1800, nm_handler, len(nm_handler))

        for name, cr0_bits, insn in [
            ("EM_fld1", 0x0014, b"\xD9\xE8"),      # ET|EM + FLD1
            ("TS_fld1", 0x0018, b"\xD9\xE8"),      # ET|TS + FLD1
            ("MP_TS_wait", 0x001A, b"\x9B"),       # ET|MP|TS + WAIT
        ]:
            with self.subTest(case=name):
                zero = b"\x00"
                self.lib.pc98_mem_write(self.m, 0x2010, zero, 1)
                code = (
                    b"\xB8" + struct.pack("<H", cr0_bits)  # mov ax, cr0_bits
                    + b"\x0F\x01\xF0"                      # lmsw ax
                    + insn
                    + b"\xF4"                              # hlt
                )
                self.lib.pc98_mem_write(self.m, 0x1000, code, len(code))
                stop = (ctypes.c_uint32 * 2)(0x1804, 0x1000 + len(code) - 1)
                self.lib.pc98_set_stop_addrs(self.m, stop, 2)
                try:
                    self.lib.pc98_run(self.m, 0x0000, 0x1000, 1000)
                finally:
                    self.lib.pc98_set_stop_addrs(self.m, None, 0)
                cnt = (ctypes.c_uint8 * 1)()
                self.lib.pc98_mem_read(self.m, 0x2010, cnt, 1)
                self.assertEqual(cnt[0], 1, f"{name}: #NM handler not called")

    def test_fpu_soft_reset_preserves_et(self):
        # Verify out 0xF0 clears CR0.PE while preserving CR0.ET (0x10).
        gdt = (
            struct.pack("<HHHH", 0, 0, 0, 0)
            + struct.pack("<HHHH", 0xFFFF, 0x0000, 0x9A00, 0x0000)
            + struct.pack("<HHHH", 0xFFFF, 0x0000, 0x9200, 0x0000)
        )
        gdtr = struct.pack("<HI", len(gdt) - 1, 0x0500)
        self.lib.pc98_mem_write(self.m, 0x0500, gdt, len(gdt))
        self.lib.pc98_mem_write(self.m, 0x0520, gdtr, len(gdtr))
        code = bytes([
            0xFA,                         # cli
            0x0F, 0x01, 0x16, 0x20, 0x05, # lgdt [0x0520]
            0x0F, 0x01, 0xE0,             # smsw ax
            0x0D, 0x11, 0x00,             # or ax, 0x11 (ET | PE)
            0x0F, 0x01, 0xF0,             # lmsw ax
            0xE6, 0xF0,                   # out 0xF0, al (soft reset)
            0xF4,                         # hlt
        ])
        self.lib.pc98_mem_write(self.m, 0x1000, code, len(code))
        self.lib.pc98_run(self.m, 0x0000, 0x1000, 20)
        # Run smsw ax at FFFF:0000 to read back CR0 after soft reset.
        probe = b"\x0F\x01\xE0\xF4"  # smsw ax; hlt
        self.lib.pc98_mem_write(self.m, 0xFFFF0, probe, len(probe))
        stop = (ctypes.c_uint32 * 1)(0xFFFF3)
        self.lib.pc98_set_stop_addrs(self.m, stop, 1)
        try:
            self.lib.pc98_run(self.m, 0xFFFF, 0x0000, 20)
        finally:
            self.lib.pc98_set_stop_addrs(self.m, None, 0)
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.m, ctypes.byref(regs))
        self.assertEqual(regs.ax & 0x0001, 0, f"PE still set: {regs.ax:#06x}")
        self.assertTrue(regs.ax & 0x0010, f"ET cleared on soft reset: {regs.ax:#06x}")

    def test_sb16_dsp_reset_version_mixer_and_default_disabled(self):
        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_set_sb16_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_sb16_enabled.restype = None
        self.lib.pc98_get_sb16_enabled.argtypes = [ctypes.c_void_p]
        self.lib.pc98_get_sb16_enabled.restype = ctypes.c_int

        # Disabled by default: ports float at 0xFF
        self.assertEqual(self.lib.pc98_get_sb16_enabled(self.m), 0)
        for port in (0x2AD2, 0x2ED2, 0x25D2, 0x80D2, 0x81D2):
            self.assertEqual(self.lib.pc98_port_in(self.m, port, 1), 0xFF)

        # Enable SB16 (CT2720, default base 0xD2)
        self.lib.pc98_set_sb16_enabled(self.m, 1)
        self.assertEqual(self.lib.pc98_get_sb16_enabled(self.m), 1)

        # DSP Reset (0x26D2: write 1 then 0 -> 0xAA on 0x2AD2)
        self.lib.pc98_port_out(self.m, 0x26D2, 1, 1)
        self.lib.pc98_port_out(self.m, 0x26D2, 0, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x2ED2, 1) & 0x80, 0x80)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x2AD2, 1), 0xAA)

        # DSP Version (0xE1 -> 4.13)
        self.lib.pc98_port_out(self.m, 0x2CD2, 0xE1, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x2AD2, 1), 0x04)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x2AD2, 1), 0x0D)

        # DSP Identification (0xE0, x -> ~x) and Test register (0xE4 / 0xE8)
        self.lib.pc98_port_out(self.m, 0x2CD2, 0xE0, 1)
        self.lib.pc98_port_out(self.m, 0x2CD2, 0x5A, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x2AD2, 1), 0xA5)
        self.lib.pc98_port_out(self.m, 0x2CD2, 0xE4, 1)
        self.lib.pc98_port_out(self.m, 0x2CD2, 0x37, 1)
        self.lib.pc98_port_out(self.m, 0x2CD2, 0xE8, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x2AD2, 1), 0x37)

        # CT1745 Mixer (0x24D2 / 0x25D2): default IRQ=INT1 (0x02), DMA=ch0 (0x01)
        self.lib.pc98_port_out(self.m, 0x24D2, 0x80, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x25D2, 1) & 0x0F, 0x02)
        self.lib.pc98_port_out(self.m, 0x24D2, 0x81, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x25D2, 1) & 0x0F, 0x01)
        self.lib.pc98_port_out(self.m, 0x24D2, 0x30, 1)
        self.lib.pc98_port_out(self.m, 0x25D2, 0xD8, 1)
        self.lib.pc98_port_out(self.m, 0x24D2, 0x30, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x25D2, 1), 0xD8)

        # NP21W SB16 port parity: OPL3 0x22D2 / 0xC8D2..0xCBD2 status != 0xFF,
        # and DSP alias 0x66D2 / 0x6AD2 / 0x6CD2 / 0x6ED2.
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0x22D2, 1), 0xFF)
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0xC8D2, 1), 0xFF)
        self.assertNotEqual(self.lib.pc98_port_in(self.m, 0xCAD2, 1), 0xFF)
        self.lib.pc98_port_out(self.m, 0x66D2, 1, 1)
        self.lib.pc98_port_out(self.m, 0x66D2, 0, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x6ED2, 1) & 0x80, 0x80)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x6AD2, 1), 0xAA)

    def test_sb16_mpu401_ports_80d2_81d2_route_to_midi_tx(self):
        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_set_sb16_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_sb16_enabled.restype = None
        self.lib.pc98_read_midi_tx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
        self.lib.pc98_read_midi_tx.restype = ctypes.c_uint32

        self.lib.pc98_set_sb16_enabled(self.m, 1)
        # Reset (0xFF) and UART mode (0x3F) on SB16 MPU-401 (0x81D2/0x80D2)
        self.lib.pc98_port_out(self.m, 0x81D2, 0xFF, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x81D2, 1) & 0xC0, 0x00)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x80D2, 1), 0xFE)
        self.lib.pc98_port_out(self.m, 0x81D2, 0x3F, 1)
        self.assertEqual(self.lib.pc98_port_in(self.m, 0x80D2, 1), 0xFE)

        for b in (0xC0, 0x05, 0x90, 0x3C, 0x64):
            self.lib.pc98_port_out(self.m, 0x80D2, b, 1)
        buf = (ctypes.c_uint8 * 16)()
        n = self.lib.pc98_read_midi_tx(self.m, buf, 16)
        self.assertEqual(bytes(buf[:n]), bytes([0xC0, 0x05, 0x90, 0x3C, 0x64]))

    def test_sb16_opl3_audio_and_dsp_f2_irq5_delivery(self):
        import time
        import back_console as bc

        self.lib.pc98_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_in.restype = ctypes.c_uint32
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None
        self.lib.pc98_set_sb16_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_sb16_enabled.restype = None
        self.lib.pc98_read_opna_pcm.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t]
        self.lib.pc98_read_opna_pcm.restype = ctypes.c_size_t

        cfg = bc.Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 1
        cfg.timer_cpu_hz = 100000
        cfg.gdc_vsync = 0
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.assertEqual(self.lib.pc98_enable_opna(m), 0)
            self.lib.pc98_set_sb16_enabled(m, 1)

            # Program OPL3 channel 0 sine tone via 0x20D2/0x21D2
            def opl_w(reg, val):
                self.lib.pc98_port_out(m, 0x20D2, reg, 1)
                self.lib.pc98_port_out(m, 0x21D2, val, 1)

            opl_w(0x20, 0x01)  # mod mult=1
            opl_w(0x40, 0x3F)  # mod quiet
            opl_w(0x60, 0xF0)  # mod AR=15
            opl_w(0x80, 0x77)
            opl_w(0x23, 0x01)  # car mult=1
            opl_w(0x43, 0x00)  # car max volume
            opl_w(0x63, 0xF0)  # car AR=15
            opl_w(0x83, 0x0F)  # car sustain
            opl_w(0xA0, 0x98)  # fnum lo
            opl_w(0xB0, 0x31)  # key on + block 4

            time.sleep(0.03)
            pcm = (ctypes.c_int16 * 2048)()
            got = self.lib.pc98_read_opna_pcm(m, pcm, 1024)
            self.assertGreater(got, 0)
            peak = max(abs(pcm[i]) for i in range(got * 2))
            self.assertGreater(peak, 100, f"Expected audible OPL3 output, peak={peak}")

            # Hook IVT vector 0x0D (PC-98 master IR5 / INT 1, default SB16 IRQ)
            # Handler at 0000:0800: IN AL, 2ED2h (ack8); INC byte CS:[0900h]; OUT 00h, 20h; IRET
            isr = bytes([
                0x50, 0x52,              # push ax; push dx
                0xBA, 0xD2, 0x2E,        # mov dx, 0x2ED2
                0xEC,                    # in al, dx
                0x2E, 0xFE, 0x06, 0x00, 0x09,  # inc byte cs:[0x0900]
                0xB0, 0x20, 0xE6, 0x00,  # mov al, 0x20; out 0x00, al
                0x5A, 0x58, 0xCF,        # pop dx; pop ax; iret
            ])
            self.lib.pc98_mem_write(m, 0x0800, isr, len(isr))
            self.lib.pc98_mem_write(m, 0x0D * 4, struct.pack("<HH", 0x0800, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x0900, b"\x00", 1)
            # Loop at 0000:0700: STI; NOP; JMP $-1
            self.lib.pc98_mem_write(m, 0x0700, b"\xFB\x90\xEB\xFD", 4)
            # Unmask master IR5 (bit 5 = 0)
            self.lib.pc98_port_out(m, 0x02, 0xDF, 1)
            # DSP 0xF2: trigger 8-bit IRQ
            self.lib.pc98_port_out(m, 0x2CD2, 0xF2, 1)
            self.lib.pc98_port_out(m, 0x24D2, 0x82, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x25D2, 1) & 0x01, 0x01)
            self.lib.pc98_run(m, 0x0000, 0x0700, 2000)
            cnt = (ctypes.c_uint8 * 1)()
            self.lib.pc98_mem_read(m, 0x0900, cnt, 1)
            self.assertEqual(cnt[0], 1, "Expected SB16 DSP 0xF2 to trigger INT 0Dh (IR5)")
            self.lib.pc98_port_out(m, 0x24D2, 0x82, 1)
            self.assertEqual(self.lib.pc98_port_in(m, 0x25D2, 1) & 0x01, 0x00)

            # Verify pc98_get_sb16_debug() reports enabled, mixer, and OPL3 ch0 key-on
            self.lib.pc98_get_sb16_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
            self.lib.pc98_get_sb16_debug.restype = None
            dbg = (ctypes.c_uint8 * 72)()
            self.lib.pc98_get_sb16_debug(m, dbg)
            self.assertEqual(dbg[0], 1)                 # enabled
            self.assertEqual(dbg[16], 1)                # OPL3 bank0 ch0 key_on
            self.assertEqual(dbg[17], 0x98)             # fnum lo
            self.assertEqual(dbg[18] & 0x1F, 0x11)      # block 4 + fnum hi 1
            self.assertEqual(dbg[10] & 0x0F, 0x02)      # IRQ select default INT1/IR5
            self.assertEqual(dbg[11] & 0x0F, 0x01)      # DMA select default ch0
        finally:
            self.lib.pc98_destroy(m)

    def test_opna_irq12_has_priority_over_mouse_irq13(self):
        """On PC-98 slave PIC, OPNA (IR4 / INT 14h) has higher priority than
        Mouse (IR5 / INT 15h); when both are due simultaneously, OPNA must be
        delivered first so mouse activity does not preempt FM timer IRQs."""
        import time
        import back_console as bc

        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 2
        cfg.timer_cpu_hz = 2_457_600
        cfg.gdc_vsync = 0
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.assertEqual(self.lib.pc98_enable_opna(m), 0)
            # Order buffer at 0000:0900 (count at 0900, ids at 0901..):
            # OPNA ISR (INT 14h) records 0x14; Mouse ISR (INT 15h) records 0x15.
            def make_isr(tag, ack_opna=False):
                code = bytearray(b"\x50\x53\x52")  # push ax, bx, dx
                if ack_opna:
                    code += b"\xBA\x88\x01\xB0\x27\xEE\xBA\x8A\x01\xB0\x3F\xEE"
                code += (
                    b"\x2E\x8A\x1E\x00\x09"        # mov bl, cs:[0900h]
                    b"\x30\xFF"                    # xor bh, bh
                    b"\x2E\xC6\x87\x01\x09" + bytes([tag]) +  # mov byte cs:[bx+0901h], tag
                    b"\x2E\xFE\x06\x00\x09"        # inc byte cs:[0900h]
                    b"\xB0\x20\xE6\x08\xE6\x00"    # EOI slave & master
                    b"\x5A\x5B\x58\xCF"            # pop dx, bx, ax; iret
                )
                return bytes(code)

            opna_isr = make_isr(0x14, ack_opna=True)
            mouse_isr = make_isr(0x15, ack_opna=False)
            self.lib.pc98_mem_write(m, 0x0800, opna_isr, len(opna_isr))
            self.lib.pc98_mem_write(m, 0x0880, mouse_isr, len(mouse_isr))
            self.lib.pc98_mem_write(m, 0x14 * 4, struct.pack("<HH", 0x0800, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x15 * 4, struct.pack("<HH", 0x0880, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x0900, b"\x00\x00\x00\x00", 4)
            # Loop: STI; NOP; JMP $-1
            self.lib.pc98_mem_write(m, 0x0700, b"\xFB\x90\xEB\xFD", 4)

            # Unmask master IR7 (cascade) and slave IR4 (OPNA) + IR5 (Mouse)
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)
            self.lib.pc98_port_out(m, 0x0A, 0xCF, 1)
            # Enable Mouse INT (port 0x7FDD bit 4 = 0) and OPNA Timer A (fast)
            self.lib.pc98_port_out(m, 0x7FDD, 0x00, 1)
            self.lib.pc98_port_out(m, 0x188, 0x24, 1)
            self.lib.pc98_port_out(m, 0x18A, 0xFF, 1)
            self.lib.pc98_port_out(m, 0x188, 0x25, 1)
            self.lib.pc98_port_out(m, 0x18A, 0x03, 1)
            self.lib.pc98_port_out(m, 0x188, 0x27, 1)
            self.lib.pc98_port_out(m, 0x18A, 0x35, 1)
            time.sleep(0.02)

            # Run 30000 cycles (both OPNA Timer A and 120Hz Mouse are due on first tick)
            self.lib.pc98_run(m, 0x0000, 0x0700, 30000)
            out = (ctypes.c_uint8 * 4)()
            self.lib.pc98_mem_read(m, 0x0900, out, 4)
            self.assertGreaterEqual(out[0], 1, "Expected at least one slave IRQ")
            self.assertEqual(out[1], 0x14, f"Expected OPNA (0x14) before Mouse (0x15), got {out[1]:#04x}")
        finally:
            self.lib.pc98_destroy(m)

    def test_mouse_irq_rate_cap_limits_int15_delivery(self):
        import back_console as bc

        self.lib.pc98_set_mouse_irq_rate.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.pc98_set_mouse_irq_rate.restype = None
        self.lib.pc98_get_mouse_irq_rate.argtypes = [ctypes.c_void_p]
        self.lib.pc98_get_mouse_irq_rate.restype = ctypes.c_int
        self.lib.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.lib.pc98_port_out.restype = None

        cfg = bc.Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(cfg))
        cfg.timer_irq = 1
        cfg.timer_cpu_hz = 120_000
        cfg.gdc_vsync = 0
        m = self.lib.pc98_create_standalone(ctypes.byref(cfg))
        self.assertTrue(m)
        try:
            self.assertEqual(self.lib.pc98_get_mouse_irq_rate(m), 120)
            self.lib.pc98_set_mouse_irq_rate(m, 30)
            self.assertEqual(self.lib.pc98_get_mouse_irq_rate(m), 30)

            isr = (
                b"\x50"                        # push ax
                b"\x2E\xFE\x06\x00\x09"        # inc byte cs:[0900h]
                b"\xB0\x20\xE6\x08\xE6\x00"    # EOI slave & master
                b"\x58\xCF"                    # pop ax; iret
            )
            self.lib.pc98_mem_write(m, 0x0800, isr, len(isr))
            self.lib.pc98_mem_write(m, 0x15 * 4, struct.pack("<HH", 0x0800, 0x0000), 4)
            self.lib.pc98_mem_write(m, 0x0900, b"\x00", 1)
            self.lib.pc98_mem_write(m, 0x0700, b"\xFB\x90\xEB\xFD", 4)
            self.lib.pc98_port_out(m, 0x02, 0x7F, 1)
            self.lib.pc98_port_out(m, 0x0A, 0xDF, 1)
            self.lib.pc98_port_out(m, 0x7FDD, 0x00, 1)

            # At 120 kHz, 20000 cycles = ~166 ms -> 120 Hz would fire ~20 times,
            # while 30 Hz cap must fire ~5 times (<= 7).
            self.lib.pc98_run(m, 0x0000, 0x0700, 20000)
            out = (ctypes.c_uint8 * 1)()
            self.lib.pc98_mem_read(m, 0x0900, out, 1)
            self.assertGreaterEqual(out[0], 3, f"Expected >=3 IRQs at 30 Hz cap, got {out[0]}")
            self.assertLessEqual(out[0], 7, f"Expected <=7 IRQs at 30 Hz cap, got {out[0]}")
        finally:
            self.lib.pc98_destroy(m)


if __name__ == "__main__":
    unittest.main()
