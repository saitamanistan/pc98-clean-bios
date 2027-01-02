#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stage 1 GUI Back Console for pc98-clean-bios (PySide6 + libunicorn_pc98.so).

Provides:
- Top toolbar: BOOT, RESET, STOP/PAUSE, FDD1/FDD2/HDD1 media swap, and
  activity lamps (FDD1, FDD2, HDD, CMT, COM1 TX/RX, FM OPNA, KBD, MCP).
- Live 640x400 PC-98 Main Screen with Composite (Std) / TVRAM / GVRAM tabs.
"""

import argparse
import array
import collections
import csv
import ctypes
import glob
import math
import os
import shutil
import signal
import struct
import sys
import tempfile
import threading
import time

os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")
os.environ.setdefault("PIPEWIRE_DEBUG", "0")

from PySide6 import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtMultimedia
except (ImportError, OSError):
    QtMultimedia = None
import capstone
import unicorn  # noqa: F401
import tvram_text
import midi_out

HERE = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    # PyInstaller bundle: the spec collects dist/roms and the core
    # library at the bundle root (sys._MEIPASS).
    ROOT = sys._MEIPASS
else:
    ROOT = os.path.dirname(os.path.dirname(HERE))
_BUNDLED_FONT_FAMILY = "Terminus (TTF)"
_BUNDLED_FONTS_LOADED = False


def _load_bundled_fonts():
    """Register bundled SIL OFL fonts (Terminus TTF) with Qt once per process."""
    global _BUNDLED_FONTS_LOADED
    if _BUNDLED_FONTS_LOADED:
        return _BUNDLED_FONT_FAMILY
    base_dir = getattr(sys, "_MEIPASS", HERE)
    font_dirs = [
        os.path.join(base_dir, "fonts"),
        os.path.join(base_dir, "unicorn-harness", "gui", "fonts"),
    ]
    loaded_family = None
    for font_dir in font_dirs:
        if not os.path.isdir(font_dir):
            continue
        for fname in sorted(os.listdir(font_dir)):
            if not fname.lower().endswith(".ttf"):
                continue
            fid = QtGui.QFontDatabase.addApplicationFont(
                os.path.join(font_dir, fname))
            if fid >= 0:
                families = QtGui.QFontDatabase.applicationFontFamilies(fid)
                if families and loaded_family is None:
                    loaded_family = families[0]
        if loaded_family:
            break
    if loaded_family:
        _BUNDLED_FONTS_LOADED = True
        return loaded_family
    return None


def _make_fixed_font(pixel_size=12, bold=False):
    family = _load_bundled_fonts()
    if family:
        font = QtGui.QFont(family)
    else:
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont)
    font.setPixelSize(pixel_size)
    font.setFixedPitch(True)
    font.setBold(bold)
    return font


# Qt on macOS resolves the generic monospace family to the proportional UI font,
# and Windows falls back to an unevenly spaced font unless a bundled font is listed.
_FIXED_STYLE = (
    'font-family: "Terminus (TTF)", Menlo, monospace;'
    if sys.platform == "darwin"
    else 'font-family: "Terminus (TTF)", monospace;'
)

_CORE_LIB_NAME = ("libunicorn_pc98.dll" if sys.platform == "win32"
                  else "libunicorn_pc98.so")
CORE_LIB = os.path.join(ROOT, "unicorn-harness", "core", _CORE_LIB_NAME)
# Project-defined BIOS work-area cell published by the clean-room BASIC
# editor for the INS lamp.  Do not confuse this with 0060:0505h (the genuine
# N88-BASIC SRV-type work area written by disk boot sectors).
INS_MODE_PHYS_ADDR = 0x05E0

PC98_IO_PORT_NAMES = {
    0x00: "PIC Master Cmd / ISR",
    0x01: "DMAC Ch0 Base Addr",
    0x02: "PIC Master Mask / Data",
    0x03: "DMAC Ch0 Word Count",
    0x05: "DMAC Ch1 Base Addr",
    0x07: "DMAC Ch1 Word Count",
    0x08: "PIC Slave Cmd / ISR",
    0x09: "DMAC Ch2 Base Addr",
    0x0A: "PIC Slave Mask / Data",
    0x0B: "DMAC Ch2 Word Count",
    0x0D: "DMAC Ch3 Base Addr",
    0x0F: "DMAC Ch3 Word Count",
    0x11: "DMAC Status / Command",
    0x13: "DMAC Request",
    0x15: "DMAC Single Mask",
    0x17: "DMAC Mode",
    0x19: "DMAC Clear Byte Ptr",
    0x1B: "DMAC Master Clear",
    0x1D: "DMAC Clear Mask",
    0x1F: "DMAC All Mask",
    0x20: "Calendar Clock Out",
    0x21: "DMAC Ch1 Bank",
    0x22: "Calendar Clock Ctrl",
    0x23: "DMAC Ch2 Bank",
    0x25: "DMAC Ch3 Bank",
    0x27: "DMAC Ch0 Bank",
    0x29: "DMAC Addr/Bank Mode",
    0x30: "RS-232C (8251A) Data",
    0x31: "System PPI Port A (DIPSW2)",
    0x32: "RS-232C (8251A) Ctrl/Stat",
    0x33: "System PPI Port B (Status)",
    0x35: "System PPI Port C (Beep/RS)",
    0x37: "System PPI Control",
    0x40: "Printer PPI Port A (Data)",
    0x41: "Keyboard (8251A) Data",
    0x42: "Printer PPI Port B (Stat)",
    0x43: "Keyboard (8251A) Ctrl/Stat",
    0x44: "Printer PPI Port C",
    0x46: "Printer PPI Control",
    0x841E: "Software DIPSW 1",
    0x851E: "Software DIPSW 2",
    0x861E: "Software DIPSW 3",
    0x8F1F: "Software DIPSW Ctrl",
    0x5F: "CPU Wait (0.6us)",
    0x60: "Text GDC (7220) Stat/Param",
    0x62: "Text GDC (7220) Read/Cmd",
    0x64: "CRT VSYNC IRQ Reset",
    0x68: "Mode F/F 1 (Text/CG/Attr)",
    0x6A: "Mode F/F 2 (16col/EGC)",
    0x6C: "Border Color",
    0x71: "PIT (8253) Ch0 SysTick",
    0x73: "PIT (8253) Ch1 Beep",
    0x75: "PIT (8253) Ch2 RS-232C",
    0x77: "PIT (8253) Control",
    0x90: "FDC (1MB) Main Status",
    0x91: "CMT (8251A) Data",
    0x92: "FDC (1MB) Data",
    0x93: "CMT (8251A) Status",
    0x94: "FDC (1MB) Control",
    0x95: "CMT / Misc Ctrl",
    0x97: "CMT Control",
    0xA0: "Gfx GDC (7220) Stat/Param",
    0xA1: "Kanji CG Code High",
    0xA2: "Gfx GDC (7220) Read/Cmd",
    0xA3: "Kanji CG Code Low",
    0xA4: "Gfx Display Page",
    0xA5: "Kanji CG Line / LR",
    0xA6: "Gfx Drawing Page",
    0xA8: "Palette / Analog Index",
    0xA9: "Kanji CG Pattern Data",
    0xAA: "Palette / Analog Green",
    0xAC: "Palette / Analog Red",
    0xAE: "Palette / Analog Blue",
    0xBE: "FDC 2HD/2DD Mode Switch",
    0xC8: "FDC (640K) Main Status",
    0xCA: "FDC (640K) Data",
    0xCC: "FDC (640K) Control",
    0xF0: "CPU Software Reset",
    0xF2: "A20 Gate Control / Stat",
    0xF6: "A20 Gate Control",
}
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import archive_mount  # noqa: E402
import fat_pack  # noqa: E402
import fat_reader  # noqa: E402
import mcp_server  # noqa: E402
import pc98_debug  # noqa: E402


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


class Pc98Regs(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint16) for n in (
        "ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
        "cs", "ds", "es", "ss", "ip", "flags",
    )]


class Pc98AccessCounters(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in (
        "fdd1", "fdd2", "hdd", "cmt", "com_tx", "com_rx", "fm_opna", "kbd",
        "fixups", "irq0", "irq1", "clear_excp",
    )]


_OPNA_COUNTER_INDEX = next(i for i, (name, _) in enumerate(Pc98AccessCounters._fields_)
                           if name == "fm_opna")


class Pc98StopInfo(ctypes.Structure):
    _fields_ = [
        ("reason", ctypes.c_uint32),
        ("phys_addr", ctypes.c_uint32),
        ("port", ctypes.c_uint16),
        ("value", ctypes.c_uint16),
        ("is_out", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


class Pc98CrtInfo(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint8) for n in (
        "mode_68", "mode_6a", "grcg_mode", "disp_bank",
        "draw_bank", "wa_crt_mode", "wa_prxcrt", "wa_prxdupd", "is_200",
    )]


class Pc98SerialEvent(ctypes.Structure):
    _fields_ = [
        ("ticks", ctypes.c_uint64),
        ("byte", ctypes.c_uint8),
        ("is_tx", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 6),
    ]


class Pc98MemChange(ctypes.Structure):
    _fields_ = [
        ("phys_addr", ctypes.c_uint32),
        ("old_val", ctypes.c_uint8),
        ("new_val", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 2),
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


class _LockedCore:
    """Serialize access to the native machine while the C CPU worker is active."""

    _NO_EMU_LOCK = frozenset({
        "pc98_render_frame_rgb24",
        "pc98_read_opna_pcm",
        "pc98_read_midi_tx",
        "pc98_get_midi_enabled",
        "pc98_get_sb16_enabled",
        "pc98_get_sb16_debug",
        "pc98_set_mouse_irq_rate",
        "pc98_get_mouse_irq_rate",
        "pc98_mouseif_move",
        "pc98_worker_set_running",
        "pc98_worker_take_stop",
        "pc98_emu_lock",
        "pc98_emu_unlock",
        "pc98_destroy",
    })

    def __init__(self, lib):
        self._lib = lib
        self.lock = threading.RLock()
        self._machine = None

    def set_machine(self, machine):
        self._machine = machine

    def __getattr__(self, name):
        value = getattr(self._lib, name)
        if not callable(value):
            return value
        if name in ("pc98_render_frame_rgb24", "pc98_read_opna_pcm",
                    "pc98_read_midi_tx", "pc98_get_midi_enabled"):
            return value

        def call(*args):
            with self.lock:
                m = self._machine
                use_emu = bool(m) and name not in self._NO_EMU_LOCK
                if use_emu:
                    self._lib.pc98_emu_lock(m)
                try:
                    return value(*args)
                finally:
                    if use_emu:
                        self._lib.pc98_emu_unlock(m)
        return call


class _FrameWorker(threading.Thread):
    """Synthesize frames off the GUI thread; the GUI consumes the latest one."""

    def __init__(self, window):
        super().__init__(name="pc98-frame-renderer", daemon=True)
        self.window = window
        self.stop_event = threading.Event()
        self.frame_lock = threading.Lock()
        self.snapshot_lock = threading.Lock()
        self.latest_frame = None
        self.latest_snapshot = None
        self.stop_pending = False
        self._frame_buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self._snap_regs = Pc98Regs()
        self._snap_counters = Pc98AccessCounters()
        self._snap_crt = Pc98CrtInfo()
        self._snap_stop = Pc98StopInfo()
        self._snap_rep = ctypes.c_uint8(0)
        self._snap_leds = ctypes.c_uint8(0)
        self._snap_key_flags = (ctypes.c_uint8 * 1)()
        self._snap_ins_state = (ctypes.c_uint8 * 1)()
        self._snap_heat_dirty = (ctypes.c_uint8 * 256)()
        self._snap_io_rw = (ctypes.c_uint8 * 256)()
        self._snap_io_values = (ctypes.c_uint8 * 256)()
        self._snap_gdc = (ctypes.c_uint8 * 72)()
        self._snap_pegc = (ctypes.c_uint8 * 768)()
        self._snap_opna = (ctypes.c_uint8 * 24)()
        self._snap_ssg = (ctypes.c_uint8 * 14)()
        self._snap_adpcm = (ctypes.c_uint8 * 8)()
        self._snap_rhythm = (ctypes.c_uint8 * 8)()
        self._snap_pcm86 = (ctypes.c_uint8 * 8)()

    def _capture_snapshot(self, window, machine):
        regs = self._snap_regs
        counters = self._snap_counters
        crt = self._snap_crt
        stop = self._snap_stop
        rep = self._snap_rep
        leds = self._snap_leds
        key_flags = self._snap_key_flags
        ins_state = self._snap_ins_state
        heat_dirty = self._snap_heat_dirty
        io_rw = self._snap_io_rw
        io_values = self._snap_io_values
        gdc = self._snap_gdc
        pegc = self._snap_pegc
        opna = self._snap_opna
        ssg = self._snap_ssg
        adpcm = self._snap_adpcm
        rhythm = self._snap_rhythm
        pcm86 = self._snap_pcm86
        pegc_on = 0
        raw_lib = getattr(window.lib, "_lib", None)
        use_batch_lock = (
            raw_lib is not None
            and hasattr(raw_lib, "pc98_emu_lock")
            and hasattr(raw_lib, "pc98_emu_unlock")
        )
        core = raw_lib if use_batch_lock else window.lib
        if use_batch_lock:
            core.pc98_emu_lock(machine)
        try:
            core.pc98_get_regs(machine, ctypes.byref(regs))
            core.pc98_get_access_counters(machine, ctypes.byref(counters))
            core.pc98_last_stop_reason(machine, ctypes.byref(stop))
            core.pc98_get_crt_info(machine, ctypes.byref(crt))
            core.pc98_get_gdc_debug(machine, gdc)
            if hasattr(core, "pc98_get_pegc_state"):
                pegc_on = core.pc98_get_pegc_state(machine, pegc)
            core.pc98_get_opna_debug(machine, opna)
            core.pc98_get_opna_ssg_debug(machine, ssg)
            core.pc98_get_opna_adpcm_debug(machine, adpcm)
            core.pc98_get_opna_rhythm_debug(machine, rhythm)
            core.pc98_get_opna_pcm86_debug(machine, pcm86)
            core.pc98_kbd_get_state(machine, ctypes.byref(rep), ctypes.byref(leds))
            core.pc98_mem_read(machine, 0x053A, key_flags, 1)
            core.pc98_mem_read(machine, INS_MODE_PHYS_ADDR, ins_state, 1)
            core.pc98_heatmap_diff(machine, window._heat_shadow, heat_dirty)
            core.pc98_io_map_drain(machine, io_rw, io_values)
        finally:
            if use_batch_lock:
                core.pc98_emu_unlock(machine)
        return {
            "regs": tuple(getattr(regs, name) for name, _ in Pc98Regs._fields_),
            "counters": tuple(getattr(counters, name)
                              for name, _ in Pc98AccessCounters._fields_),
            "crt": tuple(getattr(crt, name) for name, _ in Pc98CrtInfo._fields_),
            "gdc": bytes(gdc),
            "pegc": (int(pegc_on), bytes(pegc)),
            "opna": bytes(opna),
            "ssg": bytes(ssg),
            "adpcm": tuple(adpcm),
            "rhythm": tuple(rhythm),
            "pcm86": tuple(pcm86),
            "stop": (stop.reason, stop.phys_addr, stop.port, stop.value, stop.is_out),
            "rep": rep.value,
            "leds": leds.value,
            "key_flags": key_flags[0],
            "ins_state": ins_state[0],
            "heat_dirty": bytes(heat_dirty),
            "io_rw": bytes(io_rw),
            "io_values": bytes(io_values),
        }

    @staticmethod
    def _frame_budget(ips_limit, interval, elapsed):
        if ips_limit <= 0:
            return 0
        clamped = min(interval, max(0.0, elapsed))
        return min(int(ips_limit * interval), int(ips_limit * clamped))

    def run(self):
        interval = 100.0 / 5642.0  # Match PC-98 24.83 kHz GDC VSYNC (56.42 Hz).
        now0 = time.monotonic()
        # Sample halfway between VSYNC edges so the guest finishes drawing first.
        next_frame = ((now0 // interval) + 0.5) * interval
        if next_frame <= now0:
            next_frame += interval
        next_snapshot = now0
        next_background_frame = now0
        last_worker_state = None
        while not self.stop_event.is_set():
            window = self.window
            machine = window.machine
            if machine:
                with window.lib.lock:
                    # A conditional run owns start/stop and consumes the stop once.
                    managed = getattr(window, "_debug_running", False)
                    state = (machine, bool(window.running), int(window.cpu_ips_limit))
                    if managed:
                        last_worker_state = None
                    elif state != last_worker_state:
                        window.lib.pc98_worker_set_running(
                            machine, 1 if state[1] else 0, state[2])
                        last_worker_state = state
                    if not managed and window.running:
                        stop = Pc98StopInfo()
                        if window.lib.pc98_worker_take_stop(machine, ctypes.byref(stop)):
                            self.stop_pending = True
                now = time.monotonic()
                if now >= next_snapshot:
                    with window.lib.lock:
                        machine = window.machine
                        snapshot = self._capture_snapshot(window, machine) if machine else None
                    if snapshot is not None:
                        with self.snapshot_lock:
                            self.latest_snapshot = snapshot
                    next_snapshot = time.monotonic() + 0.1
                now = time.monotonic()
                if now >= next_frame:
                    if window.screen_active or now >= next_background_frame:
                        machine = window.machine
                        if machine:
                            mode = window.layer_mode
                            if window.running and (int(now * 2.0) & 1) == 1:
                                mode |= 0x100
                            if window.scanlines_200:
                                mode |= 0x200
                            buf = self._frame_buf
                            n = window.lib.pc98_render_frame_rgb24(
                                machine, buf, ctypes.sizeof(buf), mode)
                            if n == 640 * 400 * 3:
                                frame_bytes = ctypes.string_at(buf, n)
                                with self.frame_lock:
                                    notify = self.latest_frame is None
                                    self.latest_frame = frame_bytes
                                if notify:
                                    window.frame_available.emit()
                        if window.screen_active:
                            next_background_frame = now
                        else:
                            next_background_frame = next_frame + 4 * interval
                    # Keep the deadlines anchored to the original cadence.
                    now = time.monotonic()
                    elapsed_intervals = int((now - next_frame) / interval)
                    next_frame += (elapsed_intervals + 1) * interval
            else:
                last_worker_state = None
            delay = min(0.005, max(0.0, next_frame - time.monotonic()))
            self.stop_event.wait(delay)

    def stop(self):
        self.stop_event.set()

    def take_frame(self):
        with self.frame_lock:
            frame, self.latest_frame = self.latest_frame, None
        return frame

    def take_snapshot(self):
        with self.snapshot_lock:
            return self.latest_snapshot


def load_core():
    uc_lib_dir = os.path.join(os.path.dirname(unicorn.__file__), "lib")
    # Preload the Unicorn engine library so the core library can bind
    # its uc_* imports: RTLD_GLOBAL on POSIX; on Windows an already
    # loaded module satisfies the core DLL's import by name.
    if sys.platform == "win32":
        uc_patterns = ("unicorn.dll", "libunicorn.dll")
    else:
        uc_patterns = ("libunicorn.so*", "libunicorn.dylib*")
    uc_candidates = []
    for pattern in uc_patterns:
        uc_candidates.extend(
            sorted(glob.glob(os.path.join(uc_lib_dir, pattern))))
    if uc_candidates:
        ctypes.CDLL(uc_candidates[0],
                    mode=getattr(ctypes, "RTLD_GLOBAL", 0))
    # DrvFS can return stale executable mappings for rebuilt libraries.
    core_path = os.path.realpath(CORE_LIB)
    if sys.platform == "linux" and core_path.startswith("/mnt/"):
        with tempfile.TemporaryDirectory(prefix="pc98-core-") as directory:
            local_core = os.path.join(directory, os.path.basename(core_path))
            shutil.copyfile(core_path, local_core)
            lib = ctypes.CDLL(local_core)
    else:
        lib = ctypes.CDLL(core_path)
    pc98_debug.bind(lib)
    lib.pc98_config_default.argtypes = [ctypes.POINTER(Pc98Config)]
    lib.pc98_create_standalone.argtypes = [ctypes.POINTER(Pc98Config)]
    lib.pc98_create_standalone.restype = ctypes.c_void_p
    lib.pc98_destroy.argtypes = [ctypes.c_void_p]
    lib.pc98_load_bank.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_load_ide_rom.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_load_ide_rom.restype = ctypes.c_int
    lib.pc98_load_sasi_rom.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_load_sasi_rom.restype = ctypes.c_int
    lib.pc98_load_font.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_run_continue.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.pc98_reset_cpu.argtypes = [ctypes.c_void_p]
    lib.pc98_get_regs.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98Regs)]
    lib.pc98_get_access_counters.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98AccessCounters)]
    lib.pc98_render_frame_rgb24.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
    lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32
    lib.pc98_swap_media.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    lib.pc98_swap_media.restype = ctypes.c_int
    lib.pc98_fdc_set_write_protect.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_fdc_get_write_protect.argtypes = [ctypes.c_void_p]
    lib.pc98_fdc_get_write_protect.restype = ctypes.c_int
    lib.pc98_fdc_is_dirty.argtypes = [ctypes.c_void_p]
    lib.pc98_fdc_is_dirty.restype = ctypes.c_int
    lib.pc98_fdc_save_file.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.pc98_fdc_save_file.restype = ctypes.c_int
    lib.pc98_fdc_set_write_protect_drive.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.pc98_fdc_get_write_protect_drive.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_fdc_get_write_protect_drive.restype = ctypes.c_int
    lib.pc98_fdc_is_dirty_drive.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_fdc_is_dirty_drive.restype = ctypes.c_int
    if hasattr(lib, "pc98_set_fdd_latency"):
        lib.pc98_set_fdd_latency.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_set_fdd_latency.restype = None
    if hasattr(lib, "pc98_get_fdd_latency"):
        lib.pc98_get_fdd_latency.argtypes = [ctypes.c_void_p]
        lib.pc98_get_fdd_latency.restype = ctypes.c_int
    lib.pc98_fdc_save_file_drive.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    lib.pc98_fdc_save_file_drive.restype = ctypes.c_int
    lib.pc98_inject_key.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_int]
    lib.pc98_emu_lock.argtypes = [ctypes.c_void_p]
    lib.pc98_emu_lock.restype = None
    lib.pc98_emu_unlock.argtypes = [ctypes.c_void_p]
    lib.pc98_emu_unlock.restype = None
    lib.pc98_worker_set_running.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64]
    lib.pc98_worker_set_running.restype = None
    lib.pc98_worker_take_stop.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98StopInfo)]
    lib.pc98_worker_take_stop.restype = ctypes.c_int
    lib.pc98_mouseif_move.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.pc98_mouseif_move.restype = None
    lib.pc98_mem_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_mem_read.restype = ctypes.c_int
    lib.pc98_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_mem_write.restype = ctypes.c_int
    lib.pc98_mem_read_linear.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_mem_read_linear.restype = ctypes.c_int
    lib.pc98_get_mode.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98Mode)]
    lib.pc98_kbd_len.argtypes = [ctypes.c_void_p]
    lib.pc98_kbd_len.restype = ctypes.c_uint32
    lib.pc98_render_tvram_ascii.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_render_tvram_ascii.restype = ctypes.c_uint32
    lib.pc98_step_into.argtypes = [ctypes.c_void_p]
    lib.pc98_step_into.restype = ctypes.c_int
    lib.pc98_step_over.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64]
    lib.pc98_step_over.restype = ctypes.c_int
    lib.pc98_bp_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_bp_remove.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_bp_clear.argtypes = [ctypes.c_void_p]
    lib.pc98_io_bp_add.argtypes = [
        ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16,
        ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16,
    ]
    lib.pc98_io_bp_add.restype = ctypes.c_int
    lib.pc98_io_bp_clear.argtypes = [ctypes.c_void_p]
    lib.pc98_wp_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    lib.pc98_wp_add.restype = ctypes.c_int
    lib.pc98_wp_remove.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_wp_remove.restype = ctypes.c_int
    lib.pc98_wp_clear.argtypes = [ctypes.c_void_p]
    lib.pc98_wp_last_hit.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98WpHit)]
    lib.pc98_trace_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_trace_stop_cs.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_trace_stop_ip.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_trace_stop_sp.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_trace_clear.argtypes = [ctypes.c_void_p]
    lib.pc98_trace_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98TraceEntry), ctypes.c_uint32]
    lib.pc98_trace_read.restype = ctypes.c_uint32
    lib.pc98_int_log_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98IntLogEntry), ctypes.c_uint32]
    lib.pc98_int_log_read.restype = ctypes.c_uint32
    lib.pc98_last_stop_reason.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98StopInfo)]
    lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
    lib.pc98_enable_opna.restype = ctypes.c_int
    lib.pc98_read_opna_pcm.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t]
    lib.pc98_read_opna_pcm.restype = ctypes.c_size_t
    lib.pc98_set_opna_mix.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.pc98_set_opna_mix.restype = None
    if hasattr(lib, "pc98_set_gdc_clock_override"):
        lib.pc98_set_gdc_clock_override.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_set_gdc_clock_override.restype = None
        lib.pc98_get_gdc_clock_override.argtypes = [ctypes.c_void_p]
        lib.pc98_get_gdc_clock_override.restype = ctypes.c_int
        lib.pc98_get_gdc_clock.argtypes = [ctypes.c_void_p]
        lib.pc98_get_gdc_clock.restype = ctypes.c_int
    if hasattr(lib, "pc98_set_machine_model"):
        lib.pc98_set_machine_model.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_set_machine_model.restype = None
        lib.pc98_get_machine_model.argtypes = [ctypes.c_void_p]
        lib.pc98_get_machine_model.restype = ctypes.c_int
    if hasattr(lib, "pc98_set_dipsw"):
        lib.pc98_set_dipsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        lib.pc98_set_dipsw.restype = None
        lib.pc98_get_dipsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        lib.pc98_get_dipsw.restype = None
    if hasattr(lib, "pc98_set_midi_enabled"):
        lib.pc98_set_midi_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_set_midi_enabled.restype = None
        lib.pc98_get_midi_enabled.argtypes = [ctypes.c_void_p]
        lib.pc98_get_midi_enabled.restype = ctypes.c_int
        lib.pc98_read_midi_tx.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
        lib.pc98_read_midi_tx.restype = ctypes.c_uint32
    if hasattr(lib, "pc98_set_sb16_enabled"):
        lib.pc98_set_sb16_enabled.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_set_sb16_enabled.restype = None
        lib.pc98_get_sb16_enabled.argtypes = [ctypes.c_void_p]
        lib.pc98_get_sb16_enabled.restype = ctypes.c_int
    if hasattr(lib, "pc98_get_sb16_debug"):
        lib.pc98_get_sb16_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        lib.pc98_get_sb16_debug.restype = None
    if hasattr(lib, "pc98_set_mouse_irq_rate"):
        lib.pc98_set_mouse_irq_rate.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_set_mouse_irq_rate.restype = None
        lib.pc98_get_mouse_irq_rate.argtypes = [ctypes.c_void_p]
        lib.pc98_get_mouse_irq_rate.restype = ctypes.c_int
    if hasattr(lib, "pc98_set_memsw"):
        lib.pc98_set_memsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        lib.pc98_set_memsw.restype = None
        lib.pc98_get_memsw.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        lib.pc98_get_memsw.restype = None
    lib.pc98_load_opna_rhythm_rom.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_load_opna_rhythm_rom.restype = ctypes.c_int
    lib.pc98_get_opna_ssg_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_get_opna_ssg_debug.restype = None
    lib.pc98_get_opna_adpcm_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_get_opna_adpcm_debug.restype = None
    lib.pc98_get_opna_rhythm_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_get_opna_rhythm_debug.restype = None
    lib.pc98_get_opna_pcm86_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_get_opna_pcm86_debug.restype = None
    lib.pc98_get_opna_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_get_opna_debug.restype = None
    lib.pc98_get_gdc_debug.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_get_gdc_debug.restype = None
    if hasattr(lib, "pc98_get_pegc_state"):
        lib.pc98_get_pegc_state.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
        lib.pc98_get_pegc_state.restype = ctypes.c_int
    lib.pc98_get_crt_info.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98CrtInfo)]
    lib.pc98_heatmap_diff.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.pc98_heatmap_diff.restype = ctypes.c_uint32
    lib.pc98_heatmap_diff_events.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(Pc98MemChange), ctypes.c_uint32,
    ]
    lib.pc98_heatmap_diff_events.restype = ctypes.c_uint32
    lib.pc98_io_map_drain.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    lib.pc98_io_map_drain.restype = ctypes.c_uint32
    lib.pc98_serial_dump_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_serial_dump_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98SerialEvent), ctypes.c_uint32]
    lib.pc98_serial_dump_read.restype = ctypes.c_uint32
    lib.pc98_kbd_get_state.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.pc98_com_push.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
    return lib


class ActivityLamp(QtWidgets.QWidget):
    """Circular LED indicator with smooth decay."""

    def __init__(self, label, active_color, parent=None):
        super().__init__(parent)
        self._active_color = QtGui.QColor(active_color)
        self._intensity = 0.0
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4 if label else 0, 2 if label else 0, 4 if label else 0, 2 if label else 0)
        layout.setSpacing(2 if label else 0)
        self._led = QtWidgets.QLabel()
        self._led.setFixedSize(12, 12)
        layout.addWidget(self._led, 0, QtCore.Qt.AlignCenter)
        self._lbl = None
        if label:
            self._lbl = QtWidgets.QLabel(label)
            self._lbl.setStyleSheet("color: #8fb8ff; font-size: 10px; font-weight: bold;")
            self._lbl.setAlignment(QtCore.Qt.AlignCenter)
            layout.addWidget(self._lbl, 0, QtCore.Qt.AlignCenter)
        self._update_style()

    def pulse(self):
        self._intensity = 1.0
        self._update_style()

    def decay(self):
        if self._intensity > 0.0:
            self._intensity = max(0.0, self._intensity - 0.18)
            self._update_style()

    def _update_style(self):
        if self._intensity > 0.05:
            c = self._active_color
            bg = f"rgba({c.red()},{c.green()},{c.blue()},{int(90 + 165 * self._intensity)})"
            border = c.name()
        else:
            bg = "#2b3240"
            border = "#3d4657"
        self._led.setStyleSheet(
            f"background-color: {bg}; border: 1px solid {border}; border-radius: 6px;"
        )


class CreateFddDialog(QtWidgets.QDialog):
    """Small dialog for creating a blank formatted D88 floppy image."""

    FORMATS = (
        ("2HD (1.25 MB: 77C / 2H / 8S x 1024B)", "2hd_125"),
        ("2HD (1.44 MB: 80C / 2H / 18S x 512B)", "2hd_144"),
        ("2DD (640 KB: 80C / 2H / 8S x 512B)", "2dd_640"),
    )

    def __init__(self, parent, directory):
        super().__init__(parent)
        self.setWindowTitle("Create FDD Image")
        self.path_edit = QtWidgets.QLineEdit()
        default = os.path.join(
            directory, time.strftime("pc98-fdd-%Y%m%d-%H%M%S.d88"))
        self.path_edit.setText(default)
        browse = QtWidgets.QPushButton("Browse...")
        browse.setFocusPolicy(QtCore.Qt.NoFocus)
        browse.clicked.connect(self._browse)
        path_row = QtWidgets.QWidget()
        path_layout = QtWidgets.QHBoxLayout(path_row)
        path_layout.setContentsMargins(0, 0, 0, 0)
        path_layout.addWidget(self.path_edit, 1)
        path_layout.addWidget(browse)

        self.fmt_combo = QtWidgets.QComboBox()
        for label, key in self.FORMATS:
            self.fmt_combo.addItem(label, key)

        note = QtWidgets.QLabel(
            "Creates a blank FAT12-formatted D88 image ready for DIR/COPY.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #9aa5b4; font-size: 11px;")

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        form = QtWidgets.QFormLayout(self)
        form.addRow("File:", path_row)
        form.addRow("Format:", self.fmt_combo)
        form.addRow(note)
        form.addRow(buttons)
        self.resize(520, 160)

    def _browse(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Create FDD Image", self.path_edit.text(),
            "D88 Image (*.d88);;All Files (*)")
        if path:
            self.path_edit.setText(path)

    def accept(self):
        if not self.path_edit.text().strip():
            QtWidgets.QMessageBox.warning(
                self, "Create FDD Image", "Choose an image file name first.")
            return
        super().accept()

    def values(self):
        path = self.path_edit.text().strip()
        if not path.lower().endswith(".d88"):
            path += ".d88"
        return path, self.fmt_combo.currentData()


class CreateHddDialog(QtWidgets.QDialog):
    """Small dialog for creating a blank Anex86-style HDI image."""

    SIZES_MB = (20, 40, 80, 120, 200)

    def __init__(self, parent, directory):
        super().__init__(parent)
        self.setWindowTitle("Create HDD Image")
        self.path_edit = QtWidgets.QLineEdit()
        default = os.path.join(
            directory, time.strftime("pc98-hdd-%Y%m%d-%H%M%S.hdi"))
        self.path_edit.setText(default)
        browse = QtWidgets.QPushButton("Browse...")
        browse.setFocusPolicy(QtCore.Qt.NoFocus)
        browse.clicked.connect(self._browse)
        path_row = QtWidgets.QWidget()
        path_layout = QtWidgets.QHBoxLayout(path_row)
        path_layout.setContentsMargins(0, 0, 0, 0)
        path_layout.addWidget(self.path_edit, 1)
        path_layout.addWidget(browse)

        self.size_combo = QtWidgets.QComboBox()
        for mb in self.SIZES_MB:
            self.size_combo.addItem(f"{mb} MB", mb)
        self.size_combo.setCurrentIndex(1)  # 40 MB

        note = QtWidgets.QLabel(
            "The image is created blank (no FAT/DOS system files).\n"
            "Geometry: 8 heads, 17 sectors/track, 512 bytes/sector.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #9aa5b4; font-size: 11px;")

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        form = QtWidgets.QFormLayout(self)
        form.addRow("File:", path_row)
        form.addRow("Size:", self.size_combo)
        form.addRow(note)
        form.addRow(buttons)
        self.resize(520, 160)

    def _browse(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Create HDD Image", self.path_edit.text(),
            "HDI Image (*.hdi);;All Files (*)")
        if path:
            self.path_edit.setText(path)

    def accept(self):
        if not self.path_edit.text().strip():
            QtWidgets.QMessageBox.warning(
                self, "Create HDD Image", "Choose an image file name first.")
            return
        super().accept()

    def values(self):
        path = self.path_edit.text().strip()
        if not path.lower().endswith((".hdi", ".nhd", ".hdd", ".img")):
            path += ".hdi"
        return path, int(self.size_combo.currentData())


class Pc98Screen(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 400)
        self.setAttribute(QtCore.Qt.WA_OpaquePaintEvent)
        self.setMouseTracking(True)
        self.pixel_1to1 = True
        self.aspect_4_3 = False
        self.display_filter = "auto"  # "auto" | "sharp" | "smooth" | "soft"
        self.crt_scanlines = False
        self._scanline_pixmap = None
        self._scanline_size = None
        self._frame = None
        self._image = QtGui.QImage()
        self._last_mouse_pos = None
        self._mouse_rem_x = 0.0
        self._mouse_rem_y = 0.0
        self.mouse_sensitivity = 1.0
        self.mouse_y_scale = 1.0
        self.mouse_captured = False
        self._mouse_warping = False
        self.mouse_capture_cb = None
        self.mouse_event_cb = None

    @staticmethod
    def _qt_buttons_mask(buttons):
        mask = 0
        if buttons & QtCore.Qt.LeftButton:
            mask |= 1
        if buttons & QtCore.Qt.RightButton:
            mask |= 2
        if buttons & QtCore.Qt.MiddleButton:
            mask |= 4
        return mask

    def _warp_mouse_to_center(self):
        center = self.rect().center()
        self._mouse_warping = True
        try:
            self._last_mouse_pos = center
            QtGui.QCursor.setPos(self.mapToGlobal(center))
        finally:
            self._mouse_warping = False

    def set_mouse_captured(self, captured):
        captured = bool(captured)
        if captured == self.mouse_captured:
            return
        self.mouse_captured = captured
        self._mouse_rem_x = 0.0
        self._mouse_rem_y = 0.0
        if captured:
            self.setCursor(QtCore.Qt.BlankCursor)
            self.grabMouse()
            if self.isVisible():
                self._warp_mouse_to_center()
        else:
            self.releaseMouse()
            self.unsetCursor()
            self._last_mouse_pos = None
        if self.mouse_capture_cb is not None:
            self.mouse_capture_cb(captured)

    def _scale_mouse_delta(self, raw_dx, raw_dy):
        if self.mouse_captured:
            sx = 1.0
            sy = 1.0
        else:
            rect = self.target_rect()
            if rect.width() <= 0 or rect.height() <= 0:
                sx = 1.0
                sy = 1.0
            else:
                sx = 640.0 / rect.width()
                sy = sx
        sens = float(self.mouse_sensitivity)
        y_scale = float(self.mouse_y_scale)
        fx = raw_dx * sx * sens + self._mouse_rem_x
        fy = raw_dy * sy * sens * y_scale + self._mouse_rem_y
        dx = int(fx)
        dy = int(fy)
        self._mouse_rem_x = fx - dx
        self._mouse_rem_y = fy - dy
        return dx, dy

    def mouseMoveEvent(self, event):
        if self._mouse_warping:
            return
        pos = event.position().toPoint()
        if self._last_mouse_pos is not None and self.mouse_event_cb is not None:
            raw_dx = pos.x() - self._last_mouse_pos.x()
            raw_dy = pos.y() - self._last_mouse_pos.y()
            dx, dy = self._scale_mouse_delta(raw_dx, raw_dy)
            if dx != 0 or dy != 0:
                self.mouse_event_cb(dx, dy, self._qt_buttons_mask(event.buttons()))
        if self.mouse_captured and self.isVisible():
            center = self.rect().center()
            if abs(pos.x() - center.x()) > 1 or abs(pos.y() - center.y()) > 1:
                self._warp_mouse_to_center()
            else:
                self._last_mouse_pos = pos
        else:
            self._last_mouse_pos = pos
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        win = self.window()
        if win is not None:
            win.setFocus(QtCore.Qt.MouseFocusReason)
        self._last_mouse_pos = event.position().toPoint()
        if self.mouse_event_cb is not None:
            self.mouse_event_cb(0, 0, self._qt_buttons_mask(event.buttons()))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._last_mouse_pos = event.position().toPoint()
        if self.mouse_event_cb is not None:
            self.mouse_event_cb(0, 0, self._qt_buttons_mask(event.buttons()))
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if not self.mouse_captured:
            self._last_mouse_pos = None
            self._mouse_rem_x = 0.0
            self._mouse_rem_y = 0.0
        super().leaveEvent(event)

    def set_frame(self, frame):
        # Keep the backing bytes alive for the QImage.
        self._frame = frame
        self._image = QtGui.QImage(
            frame, 640, 400, 640 * 3, QtGui.QImage.Format_RGB888)
        self.update()

    def target_rect(self):
        base = QtCore.QSize(640, 480 if self.aspect_4_3 else 400)
        if not self.pixel_1to1 or base.width() > self.width() or base.height() > self.height():
            base.scale(self.size(), QtCore.Qt.KeepAspectRatio)
        target = QtCore.QRect(QtCore.QPoint(), base)
        target.moveCenter(self.rect().center())
        return target

    def _get_scanline_pixmap(self, target_size):
        size = (target_size.width(), target_size.height())
        if self._scanline_pixmap is not None and self._scanline_size == size:
            return self._scanline_pixmap
        if size[0] <= 0 or size[1] <= 0:
            return None
        pm = QtGui.QPixmap(size[0], size[1])
        pm.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(pm)
        line_color = QtGui.QColor(0, 0, 0, 72)
        for y in range(1, size[1], 2):
            p.fillRect(0, y, size[0], 1, line_color)
        p.end()
        self._scanline_pixmap = pm
        self._scanline_size = size
        return pm

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtCore.Qt.black)
        if not self._image.isNull():
            rect = self.target_rect()
            mode = self.display_filter
            if mode == "auto":
                smooth = self.aspect_4_3
            else:
                smooth = mode in ("smooth", "soft_light", "soft", "bloom")
            painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, smooth)
            if mode == "soft_light":
                soft_img = self._image.scaled(
                    560, 350, QtCore.Qt.IgnoreAspectRatio,
                    QtCore.Qt.SmoothTransformation)
                painter.drawImage(rect, soft_img)
            elif mode == "soft":
                # Lightweight soft-focus blur via small smooth intermediate pass.
                soft_img = self._image.scaled(
                    480, 300, QtCore.Qt.IgnoreAspectRatio,
                    QtCore.Qt.SmoothTransformation)
                painter.drawImage(rect, soft_img)
            elif mode == "bloom":
                painter.drawImage(rect, self._image)
                glow_img = self._image.scaled(
                    320, 200, QtCore.Qt.IgnoreAspectRatio,
                    QtCore.Qt.SmoothTransformation)
                painter.save()
                painter.setOpacity(0.28)
                painter.setCompositionMode(QtGui.QPainter.CompositionMode_Plus)
                painter.drawImage(rect, glow_img)
                painter.restore()
            else:
                painter.drawImage(rect, self._image)
            if self.crt_scanlines:
                pm = self._get_scanline_pixmap(rect.size())
                if pm is not None:
                    painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, False)
                    painter.drawPixmap(rect.topLeft(), pm)


class OpnaAudioOutput(QtCore.QObject):
    """Owns the Qt sound sink and its PCM pump on the output thread."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.sink = None
        self.io = None
        self.pending = b""
        self.gain = 4.0
        self._gain_lut = None
        self._gain_lut_value = None
        self.pcm = (ctypes.c_int16 * 1920)()
        self.timer = QtCore.QTimer(self)
        self.timer.setTimerType(QtCore.Qt.PreciseTimer)
        self.timer.timeout.connect(self.pump)

    @staticmethod
    def buffer_bytes(buffer_ms):
        return max(20, min(500, int(buffer_ms))) * 192  # 48 kHz, stereo int16.

    @QtCore.Slot(object, object, bool, int)
    def configure(self, device, audio_format, muted, buffer_ms=80):
        self.timer.stop()
        self.stop()
        if self.sink is not None:
            self.sink.deleteLater()
            self.sink = None
        if device is None:
            return
        self.sink = QtMultimedia.QAudioSink(device, audio_format, self)
        self.sink.setBufferSize(self.buffer_bytes(buffer_ms))
        self.set_muted(muted)
        self.timer.start(5)

    @QtCore.Slot(bool)
    def set_muted(self, muted):
        if self.sink is not None:
            self.sink.setVolume(0.0 if muted else 1.0)

    @QtCore.Slot(float)
    def set_gain(self, gain):
        new_gain = max(0.0, float(gain))
        if new_gain != self._gain_lut_value:
            self._gain_lut = None
        self.gain = new_gain

    def _get_gain_lut(self):
        lut = self._gain_lut
        g = self.gain
        if lut is None or self._gain_lut_value != g:
            pos = [32767 if v * g > 32767 else int(v * g) for v in range(32768)]
            neg = [-32768 if v * g < -32768 else int(v * g) for v in range(-32768, 0)]
            lut = pos + neg
            self._gain_lut = lut
            self._gain_lut_value = g
        return lut

    def _pcm_bytes(self, frames):
        g = self.gain
        if g == 1.0:
            return ctypes.string_at(self.pcm, frames * 4)
        if g == 0.0:
            return bytes(frames * 4)
        lut = self._get_gain_lut()
        src = array.array("H")
        src.frombytes(ctypes.string_at(self.pcm, frames * 4))
        return array.array("h", map(lut.__getitem__, src)).tobytes()

    @QtCore.Slot()
    def stop(self):
        if self.sink is not None and self.io is not None:
            self.sink.stop()
            self.io = None
        self.pending = b""

    @QtCore.Slot()
    def shutdown(self):
        self.timer.stop()
        self.stop()

    @QtCore.Slot()
    def pump(self):
        window = self.window
        if not window.running:
            self.stop()
            return
        if self.io is None:
            self.io = self.sink.start()
            if self.io is not None:
                half = (self.sink.bufferSize() // 8) * 4
                if half > 0:
                    self.io.write(b"\x00" * half)
        if self.io is None:
            return
        if self.pending:
            written = self.io.write(self.pending)
            self.pending = self.pending[max(0, written):]
            if self.pending:
                return
        available = min(960, self.sink.bytesFree() // 4)
        if available <= 0 or not window.machine:
            return
        frames = window.lib.pc98_read_opna_pcm(window.machine, self.pcm, available)
        if frames:
            data = self._pcm_bytes(frames)
            written = self.io.write(data)
            self.pending = data[max(0, written):]


class FmKeyboard(QtWidgets.QWidget):
    """Chromatic keyboard for one YM2608 channel."""
    def __init__(self):
        super().__init__()
        self.note = None
        self.setFixedHeight(24)

    def set_note(self, note):
        if note != self.note:
            self.note = note
            self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        white = (0, 2, 4, 5, 7, 9, 11)
        black = ((1, 1), (3, 2), (6, 4), (8, 5), (10, 6))
        note_octave = self.note // 12 - 1 if self.note is not None else 0
        first_octave = min(-1, note_octave)
        last_octave = max(8, note_octave)
        width = self.width() / (7 * (last_octave - first_octave + 1))
        outline = QtGui.QColor("#505761")
        active = QtGui.QColor("#6fbdf5")
        painter.setPen(outline)
        for column_group, octave in enumerate(range(first_octave, last_octave + 1)):
            base = 12 * (octave + 1)  # MIDI C0 is 12.
            for column, semitone in enumerate(white):
                x = (column_group * 7 + column) * width
                painter.setBrush(active if self.note == base + semitone else QtGui.QColor("#edf1f6"))
                painter.drawRect(QtCore.QRectF(x, 0, width, 23))
            for semitone, boundary in black:
                x = (column_group * 7 + boundary - 0.31) * width
                painter.setBrush(active if self.note == base + semitone else QtGui.QColor("#202633"))
                painter.drawRect(QtCore.QRectF(x, 0, width * 0.62, 14))


class MidiKeyboard(QtWidgets.QWidget):
    """Polyphonic chromatic keyboard for one MIDI channel."""
    def __init__(self):
        super().__init__()
        self.notes = frozenset()
        self.setFixedHeight(18)

    def set_notes(self, notes):
        nxt = frozenset(notes)
        if nxt != self.notes:
            self.notes = nxt
            self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        white = (0, 2, 4, 5, 7, 9, 11)
        black = ((1, 1), (3, 2), (6, 4), (8, 5), (10, 6))
        first_octave = -1
        last_octave = 8
        width = self.width() / (7 * (last_octave - first_octave + 1))
        outline = QtGui.QColor("#505761")
        active = QtGui.QColor("#6fbdf5")
        painter.setPen(outline)
        for column_group, octave in enumerate(range(first_octave, last_octave + 1)):
            base = 12 * (octave + 1)  # MIDI C0 is 12.
            for column, semitone in enumerate(white):
                x = (column_group * 7 + column) * width
                painter.setBrush(active if (base + semitone) in self.notes else QtGui.QColor("#edf1f6"))
                painter.drawRect(QtCore.QRectF(x, 0, width, 17))
            for semitone, boundary in black:
                x = (column_group * 7 + boundary - 0.31) * width
                painter.setBrush(active if (base + semitone) in self.notes else QtGui.QColor("#202633"))
                painter.drawRect(QtCore.QRectF(x, 0, width * 0.62, 11))


_DEFAULT_DIPSW = (0x3E, 0x73, 0x7B)
_DEFAULT_MEMSW = (0x48, 0x05, 0x04, 0x00, 0x01, 0x00, 0x00, 0x6E)


def _parse_memsw(raw):
    if isinstance(raw, (list, tuple)) and len(raw) == 8:
        try:
            return [int(v) & 0xFF for v in raw]
        except Exception:
            return None
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if len(parts) == 8:
            try:
                return [int(p, 16) & 0xFF for p in parts]
            except Exception:
                return None
    return None

_DIPSW_LABELS = (
    (
        "SW1-1: Graphics / CRT (ON=Std)",
        "SW1-2: Reserved",
        "SW1-3: Fixed disk / Ext ROM",
        "SW1-4: Internal RAM / Ext",
        "SW1-5: Disk / Modem",
        "SW1-6: Text / Kana",
        "SW1-7: Boot mode",
        "SW1-8: GDC clock (ON=5MHz / OFF=2.5MHz)",
    ),
    (
        "SW2-1: System mode (LT / Normal)",
        "SW2-2: Startup (ON=Terminal / OFF=BASIC)",
        "SW2-3: Columns (ON=80 / OFF=40)",
        "SW2-4: Lines (ON=25 / OFF=20)",
        "SW2-5: Memory switch (ON=Hold / OFF=Init)",
        "SW2-6: Internal HDD (ON=Disable / OFF=Enable)",
        "SW2-7: FDD motor / Reserved",
        "SW2-8: GDC / Graphics mode",
    ),
    (
        "SW3-1: System / Reserved",
        "SW3-2: System / Reserved",
        "SW3-3: System / Reserved",
        "SW3-4: System / Reserved",
        "SW3-5: System / Reserved",
        "SW3-6: System / Reserved",
        "SW3-7: System / Reserved",
        "SW3-8: System / Reserved",
    ),
)


def _normalize_mouse_irq_rate(hz):
    try:
        v = int(hz)
    except Exception:
        return 120
    return v if v in (15, 30, 60, 120) else 120


def _parse_dipsw(raw):
    if isinstance(raw, (list, tuple)) and len(raw) == 3:
        try:
            return [int(v) & 0xFF for v in raw]
        except Exception:
            return list(_DEFAULT_DIPSW)
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if len(parts) == 3:
            try:
                return [int(p, 16) & 0xFF for p in parts]
            except Exception:
                return list(_DEFAULT_DIPSW)
    return list(_DEFAULT_DIPSW)


class DipSwitchDialog(QtWidgets.QDialog):
    """Modal editor for PC-98 body/software DIP switches (active-low: ON=0, OFF=1)."""

    def __init__(self, dipsw, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DIP Switches (SW1-SW3)")
        self._reset_requested = False
        self._checkboxes = [[], [], []]
        cur = _parse_dipsw(dipsw)

        layout = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel(
            "Checked = ON (bit 0), Unchecked = OFF (bit 1). "
            "Changes to SW2-5 (Memory switch hold) typically require a reset.")
        note.setWordWrap(True)
        layout.addWidget(note)

        grid = QtWidgets.QHBoxLayout()
        bank_titles = ("SW1 (841Eh)", "SW2 (31h / 851Eh)", "SW3 (861Eh)")
        for b_idx, title in enumerate(bank_titles):
            box = QtWidgets.QGroupBox(title)
            v = QtWidgets.QVBoxLayout(box)
            for bit in range(8):
                cb = QtWidgets.QCheckBox(_DIPSW_LABELS[b_idx][bit])
                cb.setChecked((cur[b_idx] & (1 << bit)) == 0)
                cb.toggled.connect(self._update_hex_label)
                v.addWidget(cb)
                self._checkboxes[b_idx].append(cb)
            grid.addWidget(box)
        layout.addLayout(grid)

        self._hex_label = QtWidgets.QLabel()
        self._hex_label.setStyleSheet("font-family: monospace;")
        layout.addWidget(self._hex_label)
        self._update_hex_label()

        btns = QtWidgets.QHBoxLayout()
        btn_def = QtWidgets.QPushButton("Defaults (NP21W)")
        btn_def.clicked.connect(self._reset_defaults)
        btns.addWidget(btn_def)
        btns.addStretch(1)
        btn_apply_reset = QtWidgets.QPushButton("Apply && Cold Reset")
        btn_apply_reset.clicked.connect(self._accept_with_reset)
        btns.addWidget(btn_apply_reset)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        btns.addWidget(bb)
        layout.addLayout(btns)

    def _accept_with_reset(self):
        self._reset_requested = True
        self.accept()

    @property
    def reset_requested(self):
        return self._reset_requested

    def values(self):
        out = []
        for b_idx in range(3):
            byte_val = 0
            for bit in range(8):
                if not self._checkboxes[b_idx][bit].isChecked():
                    byte_val |= (1 << bit)
            out.append(byte_val)
        return out

    def _reset_defaults(self):
        for b_idx in range(3):
            for bit in range(8):
                self._checkboxes[b_idx][bit].setChecked(
                    (_DEFAULT_DIPSW[b_idx] & (1 << bit)) == 0)
        self._update_hex_label()

    def _update_hex_label(self):
        vals = self.values()
        self._hex_label.setText(
            f"Raw bytes (active-low): SW1={vals[0]:02X}h  SW2={vals[1]:02X}h  SW3={vals[2]:02X}h")


class BackConsoleWindow(QtWidgets.QMainWindow):
    frame_available = QtCore.Signal()
    opna_output_configured = QtCore.Signal(object, object, bool, int)
    opna_output_muted = QtCore.Signal(bool)
    opna_output_gain = QtCore.Signal(float)
    opna_output_stopped = QtCore.Signal()

    def __init__(self, args):
        super().__init__()
        _load_bundled_fonts()
        self.args = args
        self.lib = _LockedCore(load_core())
        self.cfg = Pc98Config()
        self.lib.pc98_config_default(ctypes.byref(self.cfg))
        self.cfg.ext_mib = 15
        self.cfg.gdc_vsync = 1
        self.cfg.gdc_vsync_period = 20
        self.cfg.timer_irq = int(os.environ.get("PC98_TIMER_IRQ", "2"))
        self._settings = getattr(args, "settings", None) or QtCore.QSettings(
            "pc98-clean-bios", "BackConsole")
        self._fdd1_path = args.fdd1 or self._restore_saved_media_path("fdd1")
        self._fdd2_path = args.fdd2 or self._restore_saved_media_path("fdd2")
        self._hdd1_path = getattr(args, "hdd1", None) or self._restore_saved_media_path("hdd1")
        self._hdd2_path = getattr(args, "hdd2", None) or self._restore_saved_media_path("hdd2")
        self.cfg.ide_present = 1 if (self._hdd1_path or self._hdd2_path) else 0
        self._boot_drive = self._restore_saved_boot_drive()
        self.cfg.fd_drives_mask = 0x3
        self.machine_model = 2
        self.cfg.machine_model = self.machine_model
        self.dipsw = _parse_dipsw(self._settings.value("hardware/dipsw", ""))
        self.midi_enabled = str(self._settings.value("sound/midi_enabled", "false")).lower() in ("1", "true", "yes", "on")
        self.sb16_enabled = str(self._settings.value("sound/sb16_enabled", "false")).lower() in ("1", "true", "yes", "on")
        self.mouse_irq_rate = _normalize_mouse_irq_rate(self._settings.value("mouse/irq_rate", 120))
        try:
            self.midi_volume = max(0, min(100, int(self._settings.value("sound/midi_volume", 100))))
        except Exception:
            self.midi_volume = 100
        self._midi_out = midi_out.WinMmMidiOutput()
        self._midi_out.set_master_volume(self.midi_volume)
        self._midi_rx_buf = (ctypes.c_uint8 * 512)()
        self.memsw = _parse_memsw(self._settings.value("hardware/memsw", ""))
        self.machine = self.lib.pc98_create_standalone(ctypes.byref(self.cfg))
        self.lib.set_machine(self.machine)
        self._apply_dipsw_to_machine()
        self._apply_midi_to_machine()
        self._apply_sb16_to_machine()
        self._apply_mouse_irq_rate_to_machine()
        self._archive_session = archive_mount.ArchiveSession()
        self._load_initial_roms_and_media()
        self._apply_memsw_to_machine()

        self.running = False
        self.cpu_ips_limit = 0
        self.fdd_auto_save = True
        self.fdd_latency = False
        self._last_limited_cpu_ips = 1_000_000
        self.opna_buffer_ms = 80
        self.gdc_clock_override = -1
        self.layer_mode = 0  # 0=Composite, 1=TVRAM, 2=GVRAM
        self.scanlines_200 = False
        self.aspect_4_3 = False
        self.display_filter = "auto"
        self.crt_scanlines = False
        self.pixel_1to1 = True
        saved_dir = str(self._settings.value("media/last_dir", "", type=str) or "")
        self._last_media_dir = saved_dir if (saved_dir and os.path.isdir(saved_dir)) else ROOT
        self.rgb_buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        self.prev_counters = Pc98AccessCounters()
        self.last_fps_t = time.monotonic()
        self.frame_count = 0
        self.fps = 0.0

        self.setWindowTitle("pc98-clean-bios Back Console")
        self.setDockNestingEnabled(True)
        self.setTabPosition(QtCore.Qt.AllDockWidgetAreas, QtWidgets.QTabWidget.North)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.resize(1220, 740)
        self.setStyleSheet(
            "QMainWindow, QWidget { background-color: #181c24; color: #dbe2ea; }"
            "QMainWindow::separator { background: #3a465c; width: 3px; height: 3px; }"
            "QMainWindow::separator:hover { background: #4ea1ff; }"
            "QToolBar { background-color: #1c212b; border-bottom: 1px solid #3c485e; padding: 2px 4px; spacing: 4px; }"
            "QFrame#CentralArea { border: 1px solid #3c485e; background-color: #141820; }"
            "QPushButton { background-color: #262d3b; border: 1px solid #3a4458; "
            "padding: 4px 10px; border-radius: 4px; }"
            "QPushButton:hover { background-color: #323b4d; }"
            "QPushButton:checked { background-color: #2a3e5e; border: 1px solid #4ea1ff; color: #ffffff; }"
            "QLineEdit, QPlainTextEdit, QListWidget, QTreeWidget { background-color: #11151c; "
            "border: 1px solid #3a465c; color: #dbe2ea; " + _FIXED_STYLE + " }"
            "QGroupBox { border: 1px solid #3a465c; border-radius: 4px; margin-top: 6px; padding-top: 6px; }"
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #b9c5d6; }"
            "QDockWidget { border: 1px solid #3c485e; }"
            "QDockWidget::title { background: #232a38; padding: 5px 8px; font-weight: bold; "
            "border: 1px solid #3c485e; border-bottom: 1px solid #4a5975; }"
            "QTabBar::tab { background: #202633; padding: 6px 10px; font-size: 12px; "
            "border: 1px solid #3a465c; min-width: 64px; }"
            "QTabBar::tab:selected { background: #2c3547; color: #ffffff; border-bottom: 2px solid #4ea1ff; }"
            "QPushButton#DockTabCloseBtn { background: transparent; border: none; color: #9aa5b4; "
            "padding: 0px; font-size: 12px; font-weight: bold; border-radius: 3px; }"
            "QPushButton#DockTabCloseBtn:hover { background-color: #d9534f; color: #ffffff; }"
            "QToolTip { background-color: #1e2633; color: #f0f4f8; border: 1px solid #4ea1ff; "
            "padding: 3px 6px; " + _FIXED_STYLE + " font-size: 11px; }"
        )

        self._exec_bps = set()
        self._active_host_keys = {}  # Qt.Key -> (pc98_scancode, synth_shift)
        self._kbd_led_btns = {}
        self._heat_shadow = (ctypes.c_uint8 * 0x100000)()
        self._heat_dirty = (ctypes.c_uint8 * 256)()
        self._heat_changes = (Pc98MemChange * 8)()
        self._heat_levels = [0.0] * 256
        self._heat_score = [0.0] * 256
        self._heat_counts = [0] * 256
        self._heat_sel_cell = 0x00  # default 00000h
        self._heat_hex_off = 0
        self._heat_hex_prev = None
        self._heat_hex_row_tiers = {}
        self._heat_byte_counts = [0] * 4096
        self._heat_byte_heat = [0.0] * 4096
        self._io_rw_buf = (ctypes.c_uint8 * 256)()
        self._io_val_buf = (ctypes.c_uint8 * 256)()
        self._io_r_levels = [0.0] * 256
        self._io_w_levels = [0.0] * 256
        self._io_r_score = [0.0] * 256
        self._io_w_score = [0.0] * 256
        self._io_r_counts = [0] * 256
        self._io_w_counts = [0] * 256
        self._io_last_vals = [0] * 256
        self._io_max_entries = 4096
        self._io_cap_mode = "boot"  # "boot" (ring from boot) | "manual" (stop after N events)
        self._io_capturing = True
        self._io_history = collections.deque(maxlen=self._io_max_entries)
        self._io_log_t0 = time.monotonic()
        self._tick_div = 0
        self._hex_base = 0x00500
        self._fat_cache = {}
        self.lib.pc98_serial_dump_enable(self.machine, 1)
        self._build_toolbar()
        self._build_central_screen()
        self._build_debugger_dock()
        self._build_extra_docks()
        self._build_menubar()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start(50)
        self._midi_pump_timer = QtCore.QTimer(self)
        self._midi_pump_timer.setTimerType(QtCore.Qt.PreciseTimer)
        self._midi_pump_timer.timeout.connect(self._pump_midi_output)
        self._midi_pump_timer.start(5)
        self.frame_available.connect(self._refresh_screen, QtCore.Qt.QueuedConnection)
        self._paste_groups = collections.deque()
        self._paste_done = 0
        self._paste_skipped = 0
        self._paste_timer = QtCore.QTimer(self)
        self._paste_timer.setInterval(10)
        self._paste_timer.timeout.connect(self._paste_pump)
        self.screen_active = True
        self.frame_worker = _FrameWorker(self)
        self.frame_worker.start()
        self._setup_opna_audio()
        self._restore_ui_settings()

        self.mcp_srv = None
        if getattr(args, "mcp", True) and not args.no_mcp:
            self._set_mcp_enabled(True)
        else:
            self._refresh_mcp_menu()

    def _refresh_mcp_menu(self):
        act_en = getattr(self, "_act_mcp_enable", None)
        act_st = getattr(self, "_act_mcp_status", None)
        port = getattr(self.args, "mcp_port", 9800)
        running = getattr(self, "mcp_srv", None) is not None
        if act_en is not None:
            old = act_en.blockSignals(True)
            act_en.setChecked(running)
            act_en.blockSignals(old)
        if act_st is not None:
            if running:
                act_st.setText(f"Status: Listening on 127.0.0.1:{port}")
            else:
                act_st.setText(f"Status: Stopped (port {port})")

    def _set_mcp_enabled(self, enable):
        if enable:
            if self.mcp_srv is None:
                port = getattr(self.args, "mcp_port", 9800)
                try:
                    self.mcp_srv, _ = mcp_server.start_mcp_server(self, port=port)
                except OSError as exc:
                    print(f"warning: MCP server disabled ({exc})", file=sys.stderr)
                    QtWidgets.QMessageBox.warning(
                        self, "MCP Server",
                        f"Failed to start MCP server on port {port}:\n{exc}",
                    )
        else:
            if self.mcp_srv is not None:
                self.mcp_srv.shutdown()
                self.mcp_srv.server_close()
                self.mcp_srv = None
        self._refresh_mcp_menu()

    def _on_toggle_mcp_server(self, checked=False):
        self._set_mcp_enabled(bool(checked))

    def _on_set_mcp_port(self):
        cur = getattr(self.args, "mcp_port", 9800)
        port, ok = QtWidgets.QInputDialog.getInt(
            self, "MCP Server Port", "Port (1-65535):", cur, 1, 65535, 1)
        if not ok or port == cur:
            return
        was_running = self.mcp_srv is not None
        if was_running:
            self._set_mcp_enabled(False)
        self.args.mcp_port = port
        if was_running:
            self._set_mcp_enabled(True)
        else:
            self._refresh_mcp_menu()

    def _load_initial_roms_and_media(self):
        roms_dir = os.path.join(ROOT, "dist", "roms")
        if getattr(self.args, "opna", True):
            self.lib.pc98_enable_opna(self.machine)
            rhythm_rom = os.path.join(roms_dir, "ym2608_adpcm_rom.bin")
            if os.path.isfile(rhythm_rom):
                with open(rhythm_rom, "rb") as rf:
                    rdata = rf.read(8192)
                if rdata:
                    rbuf = (ctypes.c_uint8 * len(rdata)).from_buffer_copy(rdata)
                    self.lib.pc98_load_opna_rhythm_rom(self.machine, rbuf, len(rdata))
        # Load banks and font from dist/roms/ (or build/ fallback)
        for idx in range(8):
            p = self.args.bank7 if (idx == 7 and self.args.bank7) else os.path.join(roms_dir, f"pc98bank{idx}.bin")
            if p and os.path.isfile(p):
                data = open(p, "rb").read()
                buf = (ctypes.c_uint8 * len(data))(*data)
                self.lib.pc98_load_bank(self.machine, idx, buf, len(data))
        font_path = self.args.font or os.path.join(roms_dir, "pc98font.bin")
        if font_path and os.path.isfile(font_path):
            fdata = open(font_path, "rb").read()
            fbuf = (ctypes.c_uint8 * len(fdata))(*fdata)
            self.lib.pc98_load_font(self.machine, fbuf, len(fdata))
        ide_path = os.path.join(roms_dir, "pc98ide.bin")
        if os.path.isfile(ide_path):
            idata = open(ide_path, "rb").read()
            ibuf = (ctypes.c_uint8 * len(idata))(*idata)
            self.lib.pc98_load_ide_rom(self.machine, ibuf, len(idata))
        sasi_path = os.path.join(roms_dir, "pc98sasi.bin")
        if not os.path.isfile(sasi_path):
            sasi_path = os.path.join(os.path.dirname(os.path.dirname(roms_dir)), "dist", "banks", "pc98sasi.bin")
        if os.path.isfile(sasi_path):
            sdata = open(sasi_path, "rb").read()
            sbuf = (ctypes.c_uint8 * len(sdata))(*sdata)
            self.lib.pc98_load_sasi_rom(self.machine, sbuf, len(sdata))
        if self._fdd1_path and os.path.isfile(self._fdd1_path):
            self.lib.pc98_swap_media(self.machine, 1, self._fdd1_path.encode("utf-8"))
        if self._fdd2_path and os.path.isfile(self._fdd2_path):
            self.lib.pc98_swap_media(self.machine, 2, self._fdd2_path.encode("utf-8"))
        if self._hdd1_path and os.path.isfile(self._hdd1_path):
            self.lib.pc98_swap_media(self.machine, 3, self._hdd1_path.encode("utf-8"))
        if self._hdd2_path and os.path.isfile(self._hdd2_path):
            self.lib.pc98_swap_media(self.machine, 4, self._hdd2_path.encode("utf-8"))
        self.lib.pc98_reset_cpu(self.machine)
        self._apply_boot_drive_request()

    def _build_toolbar(self):
        tb = QtWidgets.QToolBar("Controls")
        tb.setMovable(False)
        tb.setObjectName("ControlsToolBar")
        self.addToolBar(tb)

        # Add the MCP lamp with the other access indicators below.
        self.lamps = {"mcp": ActivityLamp("MCP", "#2b6cb0")}

        self.btn_fdd1 = QtWidgets.QPushButton()
        self.btn_fdd1.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_fdd1.clicked.connect(lambda: self._fdd_menu(1, self.btn_fdd1, "FDD1"))
        self.btn_fdd2 = QtWidgets.QPushButton()
        self.btn_fdd2.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_fdd2.clicked.connect(lambda: self._fdd_menu(2, self.btn_fdd2, "FDD2"))
        if self.machine:
            self.lib.pc98_fdc_set_write_protect_drive(self.machine, 1, 1)
            self.lib.pc98_fdc_set_write_protect_drive(self.machine, 2, 1)
        self._update_fdd_btn_labels()
        self.btn_hdd1 = QtWidgets.QPushButton()
        self.btn_hdd1.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_hdd1.clicked.connect(lambda: self._hdd_menu(3, self.btn_hdd1, "HDD1"))
        self.btn_hdd2 = QtWidgets.QPushButton()
        self.btn_hdd2.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_hdd2.clicked.connect(lambda: self._hdd_menu(4, self.btn_hdd2, "HDD2"))
        self._update_hdd_btn_labels()
        tb.addWidget(self.btn_fdd1)
        tb.addWidget(self.btn_fdd2)
        tb.addWidget(self.btn_hdd1)
        tb.addWidget(self.btn_hdd2)
        self.btn_tb_boot = QtWidgets.QPushButton("BOOT")
        self.btn_tb_boot.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_tb_boot.setToolTip("Boot (起動)")
        self.btn_tb_boot.clicked.connect(self.on_boot)
        tb.addWidget(self.btn_tb_boot)
        self.btn_tb_reset = QtWidgets.QPushButton("RESET")
        self.btn_tb_reset.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_tb_reset.setToolTip("Cold Reset (PC-98再起動)")
        self.btn_tb_reset.clicked.connect(self.on_reset)
        tb.addWidget(self.btn_tb_reset)
        tb.addSeparator()

        self.lamps.update({
            "fdd1": ActivityLamp("FDD1", "#d95a1a"),
            "fdd2": ActivityLamp("FDD2", "#d95a1a"),
            "hdd": ActivityLamp("HDD", "#d95a1a"),
            "cmt": ActivityLamp("CMT", "#d95a1a"),
            "com": ActivityLamp("COM1 TX/RX", "#2b6cb0"),
            "fm_opna": ActivityLamp("FM OPNA", "#2b6cb0"),
            "kbd": ActivityLamp("KBD", "#2b6cb0"),
        })
        for lamp in self.lamps.values():
            tb.addWidget(lamp)

        spacer = QtWidgets.QWidget()
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        tb.addWidget(spacer)

        self.lbl_status = QtWidgets.QLabel("PAUSED | CS:IP FFFF:0000")
        self.lbl_status.setStyleSheet("color: #9aa5b4; padding-right: 8px;")
        tb.addWidget(self.lbl_status)

        self._saved_side_panel_docks = None
        self.btn_side_panel = QtWidgets.QPushButton("Sidebar ▸")
        self.btn_side_panel.setCheckable(True)
        self.btn_side_panel.setChecked(True)
        self.btn_side_panel.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_side_panel.setToolTip("Show/Hide Side Panel (Ctrl+B)")
        self.btn_side_panel.toggled.connect(self._set_side_panel_visible)
        tb.addWidget(self.btn_side_panel)


    def _build_central_screen(self):
        central = QtWidgets.QFrame()
        central.setObjectName("CentralArea")
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        top_row = QtWidgets.QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        self.layer_tabs = QtWidgets.QTabBar()
        self.layer_tabs.setFocusPolicy(QtCore.Qt.NoFocus)
        for child in self.layer_tabs.findChildren(QtWidgets.QToolButton):
            child.setFocusPolicy(QtCore.Qt.NoFocus)
        self.layer_tabs.addTab("Composite (Std)")
        self.layer_tabs.addTab("TVRAM")
        self.layer_tabs.addTab("GVRAM")
        self.layer_tabs.currentChanged.connect(self._on_layer_changed)
        top_row.addWidget(self.layer_tabs)
        top_row.addStretch(1)

        self.btn_1to1 = QtWidgets.QPushButton("1:1")
        self.btn_1to1.setCheckable(True)
        self.btn_1to1.setChecked(True)
        self.btn_1to1.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_1to1.setToolTip("Reset screen to exact 640x400 (1:1 pixels)")
        self.btn_1to1.toggled.connect(self._on_toggle_1to1)
        top_row.addWidget(self.btn_1to1)
        layout.addLayout(top_row)

        self.screen_lbl = Pc98Screen()
        self.screen_lbl.mouse_event_cb = self._on_screen_mouse
        layout.addWidget(self.screen_lbl, 1)

        self.crt_mode_lbl = QtWidgets.QLabel()
        self.crt_mode_lbl.setStyleSheet(
            "color: #9aa5b4; " + _FIXED_STYLE + " font-size: 11px; padding: 2px 4px;"
        )
        layout.addWidget(self.crt_mode_lbl)
        self.keys_dock = QtWidgets.QDockWidget("Keys", self)
        self.keys_dock.setObjectName("KeysDock")
        self.keys_dock.setFeatures(
            self.keys_dock.features() | QtWidgets.QDockWidget.DockWidgetVerticalTitleBar
        )
        self.keys_dock.setWidget(self._build_special_keys_bar())
        self.keys_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        self.addDockWidget(QtCore.Qt.BottomDockWidgetArea, self.keys_dock)
        self.setCentralWidget(central)

    def _build_special_keys_bar(self):
        box = QtWidgets.QWidget()
        vbox = QtWidgets.QVBoxLayout(box)
        vbox.setContentsMargins(6, 4, 6, 6)
        vbox.setSpacing(4)

        row1 = [
            ("STOP", 0x60), ("COPY", 0x61),
            ("VF1", 0x52), ("VF2", 0x53), ("VF3", 0x54), ("VF4", 0x55), ("VF5", 0x56),
            ("F1", 0x62), ("F2", 0x63), ("F3", 0x64), ("F4", 0x65), ("F5", 0x66),
            ("F6", 0x67), ("F7", 0x68), ("F8", 0x69), ("F9", 0x6A), ("F10", 0x6B),
            ("HELP", 0x3F),
        ]
        row2 = [
            ("XFER", 0x35), ("NFER", 0x51),
            ("SHIFT", 0x70), ("GRPH", 0x73), ("KANA", 0x72), ("CAPS", 0x71), ("CTRL", 0x74),
            ("ROLL UP", 0x36), ("ROLL DN", 0x37),
            ("HOME CLR", 0x3E), ("INS", 0x38), ("DEL", 0x39),
        ]
        for row_keys in (row1, row2):
            h = QtWidgets.QHBoxLayout()
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            for label, scancode in row_keys:
                btn = QtWidgets.QPushButton(label)
                btn.setFocusPolicy(QtCore.Qt.NoFocus)
                btn.setStyleSheet(
                    "QPushButton { font-size: 11px; padding: 3px 6px; min-width: 28px; }"
                )
                if label in ("SHIFT", "GRPH", "KANA", "CAPS", "CTRL"):
                    self._kbd_led_btns[label] = btn
                    btn.setCheckable(True)
                    btn.setToolTip("Click to hold; click again to release")
                    btn.toggled.connect(lambda checked, sc=scancode: self._send_key(sc, 0 if checked else 1))
                else:
                    if label == "INS":
                        self._kbd_led_btns[label] = btn
                        btn.setToolTip("Toggle BASIC insert mode (green LED = INS)")
                    btn.pressed.connect(lambda sc=scancode: self._send_key(sc, 0))
                    btn.released.connect(lambda sc=scancode: self._send_key(sc, 1))
                h.addWidget(btn)
            if row_keys is row2:
                self._alt_grph_btn = QtWidgets.QPushButton("Alt=GRPH")
                self._alt_grph_btn.setFocusPolicy(QtCore.Qt.NoFocus)
                self._alt_grph_btn.setCheckable(True)
                self._alt_grph_btn.setToolTip(
                    "When ON, Left Alt sends GRPH (0x73); when OFF, Left Alt sends NFER (0x51)"
                )
                self._alt_grph_btn.setStyleSheet(
                    "QPushButton { font-size: 11px; padding: 3px 6px; }"
                    "QPushButton:checked { background: #1f4d2e; color: #e8ffe8; }"
                )
                h.addWidget(self._alt_grph_btn)
            h.addStretch(1)
            vbox.addLayout(h)
        return box

    def _send_key(self, scancode, is_break):
        self.lib.pc98_inject_key(self.machine, scancode, is_break)
        self.lamps["kbd"].pulse()

    def _on_screen_mouse(self, dx, dy, buttons):
        if getattr(self, "machine", None):
            self.lib.pc98_mouseif_move(self.machine, int(dx), int(dy), int(buttons))

    def _set_mouse_capture(self, captured):
        self.screen_lbl.set_mouse_captured(captured)

    def _set_mouse_sensitivity(self, value):
        v = max(0.1, min(4.0, float(value)))
        self.screen_lbl.mouse_sensitivity = v
        if hasattr(self, "_settings"):
            self._settings.setValue("mouse/sensitivity", v)
        act = getattr(self, "_mouse_sens_actions", {}).get(v)
        if act is not None:
            act.setChecked(True)

    def _set_mouse_y_scale(self, value):
        v = max(0.25, min(4.0, float(value)))
        self.screen_lbl.mouse_y_scale = v
        if hasattr(self, "_settings"):
            self._settings.setValue("mouse/y_scale", v)
        act = getattr(self, "_mouse_yscale_actions", {}).get(v)
        if act is not None:
            act.setChecked(True)

    def changeEvent(self, event):
        if event.type() == QtCore.QEvent.ActivationChange and not self.isActiveWindow():
            if getattr(self, "screen_lbl", None) is not None and self.screen_lbl.mouse_captured:
                self.screen_lbl.set_mouse_captured(False)
        super().changeEvent(event)

    @QtCore.Slot()
    def _pulse_mcp_lamp(self):
        self.lamps["mcp"].pulse()

    _QT_TO_PC98 = {
        QtCore.Qt.Key_Escape: 0x00,
        QtCore.Qt.Key_1: 0x01, QtCore.Qt.Key_2: 0x02, QtCore.Qt.Key_3: 0x03,
        QtCore.Qt.Key_4: 0x04, QtCore.Qt.Key_5: 0x05, QtCore.Qt.Key_6: 0x06,
        QtCore.Qt.Key_7: 0x07, QtCore.Qt.Key_8: 0x08, QtCore.Qt.Key_9: 0x09,
        QtCore.Qt.Key_0: 0x0A, QtCore.Qt.Key_Minus: 0x0B,
        QtCore.Qt.Key_Equal: 0x0C, QtCore.Qt.Key_AsciiCircum: 0x0C,
        QtCore.Qt.Key_Backslash: 0x0D, QtCore.Qt.Key_Backspace: 0x0E,
        QtCore.Qt.Key_Tab: 0x0F, QtCore.Qt.Key_Backtab: 0x0F,
        QtCore.Qt.Key_Q: 0x10, QtCore.Qt.Key_W: 0x11, QtCore.Qt.Key_E: 0x12,
        QtCore.Qt.Key_R: 0x13, QtCore.Qt.Key_T: 0x14, QtCore.Qt.Key_Y: 0x15,
        QtCore.Qt.Key_U: 0x16, QtCore.Qt.Key_I: 0x17, QtCore.Qt.Key_O: 0x18,
        QtCore.Qt.Key_P: 0x19, QtCore.Qt.Key_At: 0x1A,
        QtCore.Qt.Key_BracketLeft: 0x1B,
        QtCore.Qt.Key_Return: 0x1C, QtCore.Qt.Key_Enter: 0x1C,
        QtCore.Qt.Key_A: 0x1D, QtCore.Qt.Key_S: 0x1E, QtCore.Qt.Key_D: 0x1F,
        QtCore.Qt.Key_F: 0x20, QtCore.Qt.Key_G: 0x21, QtCore.Qt.Key_H: 0x22,
        QtCore.Qt.Key_J: 0x23, QtCore.Qt.Key_K: 0x24, QtCore.Qt.Key_L: 0x25,
        QtCore.Qt.Key_Semicolon: 0x26, QtCore.Qt.Key_Colon: 0x27,
        QtCore.Qt.Key_Apostrophe: 0x27, QtCore.Qt.Key_BracketRight: 0x28,
        QtCore.Qt.Key_Z: 0x29, QtCore.Qt.Key_X: 0x2A, QtCore.Qt.Key_C: 0x2B,
        QtCore.Qt.Key_V: 0x2C, QtCore.Qt.Key_B: 0x2D, QtCore.Qt.Key_N: 0x2E,
        QtCore.Qt.Key_M: 0x2F, QtCore.Qt.Key_Comma: 0x30,
        QtCore.Qt.Key_Period: 0x31, QtCore.Qt.Key_Slash: 0x32,
        QtCore.Qt.Key_Underscore: 0x33, QtCore.Qt.Key_Space: 0x34,
        QtCore.Qt.Key_PageDown: 0x36, QtCore.Qt.Key_PageUp: 0x37,
        QtCore.Qt.Key_Insert: 0x38, QtCore.Qt.Key_Delete: 0x39,
        QtCore.Qt.Key_Up: 0x3A, QtCore.Qt.Key_Left: 0x3B,
        QtCore.Qt.Key_Right: 0x3C, QtCore.Qt.Key_Down: 0x3D,
        QtCore.Qt.Key_Home: 0x3E,
        QtCore.Qt.Key_F1: 0x62, QtCore.Qt.Key_F2: 0x63, QtCore.Qt.Key_F3: 0x64,
        QtCore.Qt.Key_F4: 0x65, QtCore.Qt.Key_F5: 0x66, QtCore.Qt.Key_F6: 0x67,
        QtCore.Qt.Key_F7: 0x68, QtCore.Qt.Key_F8: 0x69, QtCore.Qt.Key_F9: 0x6A,
        QtCore.Qt.Key_F10: 0x6B,
        QtCore.Qt.Key_Shift: 0x70,
        QtCore.Qt.Key_CapsLock: 0x71,
        QtCore.Qt.Key_Henkan: 0x35,
        QtCore.Qt.Key_Muhenkan: 0x51,
        QtCore.Qt.Key_Hiragana_Katakana: 0x72,
        QtCore.Qt.Key_Katakana: 0x72,
        QtCore.Qt.Key_Hiragana: 0x72,
    }

    _QT_KEYPAD_TO_PC98 = {
        QtCore.Qt.Key_Minus: 0x40,
        QtCore.Qt.Key_Slash: 0x41,
        QtCore.Qt.Key_7: 0x42,
        QtCore.Qt.Key_8: 0x43,
        QtCore.Qt.Key_9: 0x44,
        QtCore.Qt.Key_Asterisk: 0x45,
        QtCore.Qt.Key_4: 0x46,
        QtCore.Qt.Key_5: 0x47,
        QtCore.Qt.Key_6: 0x48,
        QtCore.Qt.Key_Plus: 0x49,
        QtCore.Qt.Key_1: 0x4A,
        QtCore.Qt.Key_2: 0x4B,
        QtCore.Qt.Key_3: 0x4C,
        QtCore.Qt.Key_Equal: 0x4D,
        QtCore.Qt.Key_0: 0x4E,
        QtCore.Qt.Key_Comma: 0x4F,
        QtCore.Qt.Key_Period: 0x50,
    }

    _CHAR_TO_PC98 = {
        "!": (0x01, True), "\"": (0x02, True), "#": (0x03, True), "$": (0x04, True),
        "%": (0x05, True), "&": (0x06, True), "'": (0x07, True), "(": (0x08, True),
        ")": (0x09, True), "-": (0x0B, False), "=": (0x0B, True), "^": (0x0C, False),
        "~": (0x0C, True), "\\": (0x0D, False), "\u00a5": (0x0D, False), "|": (0x0D, True), "@": (0x1A, False),
        "`": (0x1A, True), "[": (0x1B, False), "{": (0x1B, True), ";": (0x26, False),
        "+": (0x26, True), ":": (0x27, False), "*": (0x27, True), "]": (0x28, False),
        "}": (0x28, True), ",": (0x30, False), "<": (0x30, True), ".": (0x31, False),
        ">": (0x31, True), "/": (0x32, False), "?": (0x32, True), "_": (0x33, True),
        " ": (0x34, False),
    }

    # Host clipboard text -> guest keyboard. Fold full-width ASCII to the
    # corresponding ASCII character; leave kanji/kana for the unsupported
    # path so they are skipped and counted.
    _TEXT_FOLD = {
        0x3000: " ",
        **{0xFF01 + i: chr(0x21 + i) for i in range(0x5E)},
    }
    _TEXT_CONTROL_KEYS = {
        "\n": 0x1C,  # Enter
        "\t": 0x0F,
        "\b": 0x0E,
        "\x1b": 0x00,
    }
    KB_QUEUE_COUNT = 0x0528
    KB_QUEUE_SLOTS = 16

    def _host_caps_state(self, event=None):
        """Return host CapsLock state (True/False), or None if unavailable."""
        if sys.platform == "win32":
            try:
                return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)
            except Exception:
                pass
        if event is not None:
            key = event.key()
            txt = event.text()
            mods = event.modifiers()
            if (QtCore.Qt.Key_A <= key <= QtCore.Qt.Key_Z
                    and len(txt) == 1
                    and not (mods & QtCore.Qt.ControlModifier)):
                shift_mod = bool(mods & QtCore.Qt.ShiftModifier)
                if "A" <= txt <= "Z":
                    return not shift_mod
                if "a" <= txt <= "z":
                    return shift_mod
        return None

    def _sync_caps_lock(self, host_caps):
        btn = self._kbd_led_btns.get("CAPS")
        if btn is not None and btn.isChecked() != bool(host_caps):
            btn.setChecked(bool(host_caps))

    @staticmethod
    def _is_alt_meta(event):
        if event.key() != QtCore.Qt.Key_Meta:
            return False
        nvk = event.nativeVirtualKey()
        nsc = event.nativeScanCode()
        return nvk in (0xFFE7, 0xFFE8, 0xFFE9, 0xFFEA) or nsc in (56, 64, 100, 108)

    @staticmethod
    def _is_right_alt(event):
        if event.key() == QtCore.Qt.Key_AltGr:
            return True
        nvk = event.nativeVirtualKey()
        if nvk in (0xFFEA, 0xFE03, 0xFFE8, 0x00A5):
            # XK_Alt_R, XK_ISO_Level3_Shift, XK_Meta_R, VK_RMENU
            return True
        if nvk in (0xFFE9, 0xFFE7, 0x00A4):
            # XK_Alt_L, XK_Meta_L, VK_LMENU
            return False
        nsc = event.nativeScanCode()
        return nsc in (92, 100, 108, 0x138, 0xE038)

    def _handle_host_key(self, event, is_break):
        mods = event.modifiers()
        key = event.key()
        if key == QtCore.Qt.Key_Backtab:
            key = QtCore.Qt.Key_Tab
        if self._is_alt_meta(event):
            key = QtCore.Qt.Key_Alt
        modifier_scancodes = {QtCore.Qt.Key_Shift: 0x70,
                              QtCore.Qt.Key_Control: 0x74,
                              QtCore.Qt.Key_Alt: 0x51,
                              QtCore.Qt.Key_AltGr: 0x35}
        if key == QtCore.Qt.Key_CapsLock:
            if is_break:
                return True
            host_caps = self._host_caps_state()
            if host_caps is not None:
                self._sync_caps_lock(host_caps)
            else:
                self._kbd_led_btns["CAPS"].toggle()
            return True
        if key in modifier_scancodes:
            if is_break:
                entry = self._active_host_keys.pop(key, None)
                if entry is not None:
                    self._send_key(entry[0], 1)
                    return True
                return False
            if key not in self._active_host_keys:
                sc = modifier_scancodes[key]
                if key == QtCore.Qt.Key_Alt:
                    if self._is_right_alt(event):
                        sc = 0x35
                    elif getattr(self, "_alt_grph_btn", None) is not None and self._alt_grph_btn.isChecked():
                        sc = 0x73
                self._active_host_keys[key] = (sc, None)
                self._send_key(sc, 0)
            return True
        if mods & QtCore.Qt.MetaModifier:
            return False
        if is_break:
            entry = self._active_host_keys.pop(key, None)
            if entry is None:
                return False
            sc, synth_mod = entry
            self._send_key(sc, 1)
            if synth_mod == "shift" and not self._kbd_led_btns["SHIFT"].isChecked():
                self._send_key(0x70, 1)
            elif synth_mod == "ctrl" and not self._kbd_led_btns["CTRL"].isChecked():
                self._send_key(0x74, 1)
            return True

        if mods & QtCore.Qt.ControlModifier:
            if QtCore.Qt.Key_A <= key <= QtCore.Qt.Key_Z:
                sc = self._QT_TO_PC98.get(key)
                if sc is not None:
                    ctrl_held = QtCore.Qt.Key_Control in self._active_host_keys or self._kbd_led_btns["CTRL"].isChecked()
                    self._active_host_keys[key] = (sc, None if ctrl_held else "ctrl")
                    if not ctrl_held:
                        self._send_key(0x74, 0)
                    self._send_key(sc, 0)
                    return True

        if mods & QtCore.Qt.KeypadModifier:
            sc = self._QT_KEYPAD_TO_PC98.get(key)
            if sc is not None:
                self._active_host_keys[key] = (sc, None)
                self._send_key(sc, 0)
                return True

        txt = event.text()
        if txt and len(txt) == 1:
            if ("a" <= txt <= "z") or ("A" <= txt <= "Z"):
                host_caps = self._host_caps_state(event)
                if host_caps is not None:
                    self._sync_caps_lock(host_caps)
                sc = self._QT_TO_PC98.get(key)
                if sc is not None:
                    caps_on = self._kbd_led_btns["CAPS"].isChecked()
                    need_shift = ("A" <= txt <= "Z") ^ caps_on
                    shift_held = (
                        QtCore.Qt.Key_Shift in self._active_host_keys
                        or self._kbd_led_btns["SHIFT"].isChecked()
                    )
                    if need_shift:
                        self._active_host_keys[key] = (sc, None if shift_held else "shift")
                        if not shift_held:
                            self._send_key(0x70, 0)
                    else:
                        self._active_host_keys[key] = (sc, None)
                        if shift_held and QtCore.Qt.Key_Shift not in self._active_host_keys:
                            pass
                        elif not shift_held:
                            self._send_key(0x70, 1)
                    self._send_key(sc, 0)
                    return True
            elif "0" <= txt <= "9":
                sc = self._QT_TO_PC98.get(key)
                if sc is not None:
                    self._active_host_keys[key] = (sc, None)
                    if not self._kbd_led_btns["SHIFT"].isChecked() and QtCore.Qt.Key_Shift not in self._active_host_keys:
                        self._send_key(0x70, 1)
                    self._send_key(sc, 0)
                    return True
            elif txt in self._CHAR_TO_PC98:
                sc, need_shift = self._CHAR_TO_PC98[txt]
                self._active_host_keys[key] = (sc, "shift" if need_shift else None)
                if need_shift or not self._kbd_led_btns["SHIFT"].isChecked():
                    self._send_key(0x70, 0 if need_shift else 1)
                self._send_key(sc, 0)
                return True

        sc = self._QT_TO_PC98.get(key)
        if sc is None:
            return False
        self._active_host_keys[key] = (sc, None)
        self._send_key(sc, 0)
        return True

    def focusNextPrevChild(self, next):
        fw = self.focusWidget()
        if isinstance(fw, (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)):
            if super().focusNextPrevChild(next):
                return True
            self.setFocus(QtCore.Qt.TabFocusReason)
            return True
        return False

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            key = QtCore.Qt.Key_Tab if event.key() == QtCore.Qt.Key_Backtab else event.key()
            if key in (QtCore.Qt.Key_Shift, QtCore.Qt.Key_Control,
                       QtCore.Qt.Key_Alt, QtCore.Qt.Key_AltGr) or self._is_alt_meta(event):
                event.accept()
                return
            entry = self._active_host_keys.get(key)
            if entry is not None:
                sc, synth_mod = entry
                if synth_mod == "shift":
                    self._send_key(0x70, 0)
                elif synth_mod == "ctrl":
                    self._send_key(0x74, 0)
                self._send_key(sc, 0)
                event.accept()
                return
        elif self._clipboard_shortcut(event):
            event.accept()
            return
        elif self._handle_host_key(event, 0):
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if not event.isAutoRepeat() and self._handle_host_key(event, 1):
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _clipboard_shortcut(self, event):
        mods = event.modifiers()
        if not (mods & QtCore.Qt.ControlModifier and mods & QtCore.Qt.ShiftModifier):
            return False
        if event.key() == QtCore.Qt.Key_C:
            self._copy_screen_text()
            return True
        if event.key() == QtCore.Qt.Key_V:
            self._paste_from_clipboard()
            return True
        return False

    def _char_to_key(self, ch):
        if "a" <= ch <= "z" or "A" <= ch <= "Z":
            sc = self._QT_TO_PC98.get(
                QtCore.Qt.Key_A + (ord(ch.lower()) - ord("a")))
            return None if sc is None else (sc, ch.isupper())
        if "0" <= ch <= "9":
            sc = self._QT_TO_PC98.get(QtCore.Qt.Key_0 + (ord(ch) - ord("0")))
            return None if sc is None else (sc, False)
        if ch in self._TEXT_CONTROL_KEYS:
            return (self._TEXT_CONTROL_KEYS[ch], False)
        return self._CHAR_TO_PC98.get(ch)

    def _text_to_key_groups(self, text):
        """Translate host text into per-character scan-code event groups.

        Each group is a list of ``(scancode, is_break)`` pairs and queues
        exactly one key in the guest BIOS buffer.  Returns the groups, the
        number of typed characters, and the number of skipped characters.
        """
        groups = []
        typed = 0
        skipped = 0
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = text.translate(self._TEXT_FOLD)
        shift_btn = self._kbd_led_btns.get("SHIFT")
        shift_held = bool(shift_btn and shift_btn.isChecked())
        for ch in text:
            entry = self._char_to_key(ch)
            if entry is None:
                if ch:
                    skipped += 1
                continue
            sc, need_shift = entry
            group = []
            if need_shift and not shift_held:
                group.append((0x70, 0))
            group.append((sc, 0))
            group.append((sc, 1))
            if need_shift and not shift_held:
                group.append((0x70, 1))
            groups.append(group)
            typed += 1
        return groups, typed, skipped

    def _kb_queue_count(self):
        buf = ctypes.c_uint8(0)
        rc = self.lib.pc98_mem_read(
            self.machine, self.KB_QUEUE_COUNT, ctypes.byref(buf), 1)
        if rc != 0:
            return self.KB_QUEUE_SLOTS
        return int(buf.value)

    def _cancel_paste(self):
        self._paste_timer.stop()
        self._paste_groups.clear()

    def _release_host_modifiers_for_paste(self):
        # The paste shortcut itself holds CTRL+SHIFT.  A held host CTRL would
        # turn pasted letters into control codes and a held SHIFT would flip
        # their case, so clear those transient keys before the first group.
        # Latched on-screen buttons are deliberate guest state and stay on.
        for key, sc, btn_name in (
                (QtCore.Qt.Key_Control, 0x74, "CTRL"),
                (QtCore.Qt.Key_Shift, 0x70, "SHIFT")):
            btn = self._kbd_led_btns.get(btn_name)
            if key in self._active_host_keys and not (btn and btn.isChecked()):
                self._send_key(sc, 1)

    def _paste_from_clipboard(self):
        text = QtWidgets.QApplication.clipboard().text()
        self._cancel_paste()
        if not text:
            self.statusBar().showMessage("Clipboard paste: nothing to paste", 3000)
            return 0
        groups, typed, skipped = self._text_to_key_groups(text)
        if not groups:
            self.statusBar().showMessage(
                f"Clipboard paste: no typeable characters ({skipped} skipped)",
                5000)
            return 0
        self._release_host_modifiers_for_paste()
        self._paste_groups = collections.deque(groups)
        self._paste_done = 0
        self._paste_skipped = skipped
        suffix = f", {skipped} skipped" if skipped else ""
        self.statusBar().showMessage(
            f"Clipboard paste: {typed} character(s){suffix}", 3000)
        self._paste_timer.start()
        self._paste_pump()
        return typed

    def _paste_pump(self):
        if not self._paste_groups:
            self._finish_paste()
            return
        if not self.running:
            return  # hold the remaining keys until the guest resumes
        room = self.KB_QUEUE_SLOTS - self._kb_queue_count()
        while room > 0 and self._paste_groups:
            for sc, is_break in self._paste_groups.popleft():
                self._send_key(sc, is_break)
            room -= 1
            self._paste_done += 1
        if not self._paste_groups:
            self._finish_paste()

    def _finish_paste(self):
        self._paste_timer.stop()
        suffix = f", {self._paste_skipped} skipped" if self._paste_skipped else ""
        self.statusBar().showMessage(
            f"Clipboard paste complete: {self._paste_done} character(s){suffix}",
            4000)

    def _copy_screen_text(self):
        raw = (ctypes.c_uint8 * 0x4000)()
        if self.lib.pc98_mem_read(
                self.machine, 0xA0000, raw, ctypes.sizeof(raw)) == 0:
            text = tvram_text.tvram_to_text(bytes(raw))
        else:
            buf = ctypes.create_string_buffer(2001)
            self.lib.pc98_render_tvram_ascii(self.machine, buf, 2001)
            raw_text = buf.value.decode("ascii", errors="replace").ljust(2000)
            lines = [raw_text[row * 80:(row + 1) * 80].rstrip()
                     for row in range(25)]
            while lines and not lines[-1]:
                lines.pop()
            text = "\n".join(lines)
        QtWidgets.QApplication.clipboard().setText(text)
        self.statusBar().showMessage(
            f"Copied {len(text.splitlines())} line(s) of screen text", 3000)
        return text

    def _render_screen_qimage(self):
        buf = (ctypes.c_uint8 * (640 * 400 * 3))()
        mode = self.layer_mode | (0x200 if self.scanlines_200 else 0)
        n = self.lib.pc98_render_frame_rgb24(
            self.machine, buf, ctypes.sizeof(buf), mode)
        if n != 640 * 400 * 3:
            return None
        return QtGui.QImage(
            buf, 640, 400, 640 * 3, QtGui.QImage.Format_RGB888).copy()

    def _copy_screen_image(self):
        img = self._render_screen_qimage()
        if img is None or img.isNull():
            self.statusBar().showMessage(
                "Copy image failed: renderer returned no frame", 5000)
            return None
        QtWidgets.QApplication.clipboard().setImage(img)
        self.statusBar().showMessage(
            f"Copied screen image ({img.width()}x{img.height()})", 3000)
        return img

    def _save_screenshot(self, path=None):
        if path is None:
            pictures = os.path.join(os.path.expanduser("~"), "Pictures")
            default_dir = pictures if os.path.isdir(pictures) else os.path.expanduser("~")
            default_name = time.strftime("pc98-%Y%m%d-%H%M%S.png")
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Save Screenshot",
                os.path.join(default_dir, default_name),
                "PNG Image (*.png)")
            if not path:
                return None
        if not path.lower().endswith(".png"):
            path += ".png"
        img = self._render_screen_qimage()
        if img is None:
            self.statusBar().showMessage(
                "Screenshot failed: renderer returned no frame", 5000)
            return None
        if not img.save(path, "PNG"):
            self.statusBar().showMessage(
                f"Screenshot failed: {path}", 5000)
            return None
        self.statusBar().showMessage(f"Saved screenshot: {path}", 4000)
        return path

    def _on_layer_changed(self, idx):
        self.layer_mode = idx
        self._refresh_screen()

    def _on_toggle_1to1(self, checked):
        self.pixel_1to1 = checked
        self.screen_lbl.pixel_1to1 = checked
        self.screen_lbl.update()
        if checked:
            self.adjustSize()

    def _on_toggle_aspect_4_3(self, checked):
        self.aspect_4_3 = bool(checked)
        self.screen_lbl.aspect_4_3 = bool(checked)
        self.screen_lbl.update()

    def _set_display_filter(self, mode):
        self.display_filter = mode
        self.screen_lbl.display_filter = mode
        self.screen_lbl.update()

    def _on_toggle_crt_scanlines(self, checked):
        self.crt_scanlines = bool(checked)
        self.screen_lbl.crt_scanlines = bool(checked)
        self.screen_lbl.update()

    def _resume_past_bp(self):
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.machine, ctypes.byref(regs))
        phys = ((regs.cs << 4) + regs.ip) & 0xFFFFF
        if phys in self._exec_bps:
            self.lib.pc98_bp_remove(self.machine, phys)
            self.lib.pc98_step_into(self.machine)
            self.lib.pc98_bp_add(self.machine, phys)

    def on_boot(self):
        self._resume_past_bp()
        self.running = True
        if hasattr(self, "btn_stop"):
            self.btn_stop.setText("PAUSE")

    def on_stop(self):
        self.running = False
        if hasattr(self, "btn_stop"):
            self.btn_stop.setText("RESUME")
        self._refresh_debugger()

    def on_toggle_pause(self):
        if self.running:
            self.on_stop()
        else:
            self.on_boot()

    def on_step_into(self):
        self.running = False
        self.lib.pc98_step_into(self.machine)
        self._refresh_screen()
        self._update_status()
        self._refresh_debugger()

    def on_step_over(self):
        self.running = False
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.machine, ctypes.byref(regs))
        phys = ((regs.cs << 4) + regs.ip) & 0xFFFFF
        buf = (ctypes.c_uint8 * 16)()
        self.lib.pc98_mem_read(self.machine, phys, buf, 16)
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
        insns = list(md.disasm(bytes(buf), regs.ip))
        if insns and insns[0].mnemonic in ("call", "int", "rep", "repe", "repne", "loop"):
            self.lib.pc98_step_over(self.machine, phys + insns[0].size, 200000)
        else:
            self.lib.pc98_step_into(self.machine)
        self._refresh_screen()
        self._update_status()
        self._refresh_debugger()

    def on_reset(self, interactive=True):
        if not self._maybe_save_dirty_fdd("resetting", interactive=interactive):
            return
        was_running = self.running
        self.running = False
        self._stop_opna_audio()
        self._cancel_paste()
        self.frame_worker.stop()
        self.frame_worker.join(timeout=0.5)
        for btn in self._kbd_led_btns.values():
            with QtCore.QSignalBlocker(btn):
                btn.setChecked(False)
        self._active_host_keys.clear()
        if getattr(self, "_debugger", None):
            self._debugger.cleanup()
            self._debugger.timer.deleteLater()
            self._debugger = None
        old_machine = self.machine
        # Preserve guest-updated memory switches across Cold Reset when SW2-5 is ON (Hold).
        if (getattr(self, "dipsw", _DEFAULT_DIPSW)[1] & 0x10) == 0:
            captured_memsw = self._read_memsw_from_machine(old_machine)
            if captured_memsw is not None:
                self.memsw = captured_memsw
        else:
            self.memsw = None
        self.cfg.ide_present = 1 if (self._hdd1_path or self._hdd2_path) else 0
        with self.lib.lock:
            self.lib.set_machine(None)
            self.machine = self.lib.pc98_create_standalone(ctypes.byref(self.cfg))
            wps = getattr(self, "_watchpoints", {})
            if wps:
                new_wps = {}
                for _old_id, (ws, we) in list(wps.items()):
                    nid = self.lib.pc98_wp_add(self.machine, ws, we)
                    if nid >= 0:
                        new_wps[nid] = (ws, we)
                self._watchpoints = new_wps
            self.lib.set_machine(self.machine)
            self._apply_dipsw_to_machine()
            self._apply_midi_to_machine()
            self._apply_sb16_to_machine()
            self._apply_mouse_irq_rate_to_machine()
            self.lib.pc98_serial_dump_enable(self.machine, 1)
            self.prev_counters = Pc98AccessCounters()
            self._heat_levels = [0.0] * 256
            self._heat_counts = [0] * 256
            self._exec_bps.clear()
            self._load_initial_roms_and_media()
            self._apply_memsw_to_machine()
            if hasattr(self.lib, "pc98_set_fdd_latency"):
                self.lib.pc98_set_fdd_latency(
                    self.machine, 1 if getattr(self, "fdd_latency", False) else 0)
        if old_machine:
            self._destroy_machine_async(old_machine)
        if not self.debug_recording.isChecked():
            self._debug_action("history", recording=False, limit=1)
        elif self.debug_detail.isChecked():
            self._debug_action("history", detail=True, limit=1)
        self.running = was_running
        self.frame_worker = _FrameWorker(self)
        self.frame_worker.start()
        self._refresh_screen()
        self._update_status()
        self._refresh_debugger()
        self._refresh_hex_dump()
        self._refresh_disk_explorer()

    def on_soft_reset(self):
        self._cancel_paste()
        with self.lib.lock:
            if self.machine:
                self.lib.pc98_reset_cpu(self.machine)
                self._apply_boot_drive_request()
        self._refresh_screen()
        self._update_status()
        self._refresh_debugger()
        self._refresh_hex_dump()

    def on_reload_app(self, interactive=True):
        if not self._maybe_save_dirty_fdd("reloading", interactive=interactive):
            return
        if getattr(self, "_debugger", None):
            self._debugger.cleanup()
        self._save_ui_settings()
        self._cancel_paste()
        self.running = False
        self.timer.stop()
        self._shutdown_opna_audio()
        if getattr(self, "_midi_out", None) is not None:
            self._midi_out.close()
        self.frame_worker.stop()
        self.frame_worker.join(timeout=2.0)
        if self.mcp_srv:
            self.mcp_srv.shutdown()
            self.mcp_srv.server_close()
            self.mcp_srv = None
        with self.lib.lock:
            if self.machine:
                self.lib.set_machine(None)
                self.lib.pc98_destroy(self.machine)
                self.machine = None
        argv = [sys.executable, os.path.abspath(__file__)]
        if self._fdd1_path:
            argv.extend(["--fdd1", self._fdd1_path])
        if self._fdd2_path:
            argv.extend(["--fdd2", self._fdd2_path])
        if self._hdd1_path:
            argv.extend(["--hdd1", self._hdd1_path])
        if self._hdd2_path:
            argv.extend(["--hdd2", self._hdd2_path])
        if not self.args.opna:
            argv.append("--no-opna")
        if self.args.no_mcp:
            argv.append("--no-mcp")
        elif self.args.mcp_port != 9800:
            argv.extend(["--mcp-port", str(self.args.mcp_port)])
        os.execv(sys.executable, argv)

    _BOOT_DRIVE_CODES = {
        None: 0,      # Auto: FD -> IDE#0 -> BASIC
        "fdd1": 1,    # FD only
        "hdd1": 2,    # IDE#0 only
    }

    def _restore_saved_boot_drive(self):
        val = str(self._settings.value("media/boot_drive", "", type=str) or "").strip().lower()
        return val if val in ("fdd1", "hdd1") else None

    def _apply_boot_drive_request(self):
        if not getattr(self, "machine", None):
            return
        code = self._BOOT_DRIVE_CODES.get(getattr(self, "_boot_drive", None), 0)
        buf = ctypes.c_uint8(code)
        self.lib.pc98_mem_write(self.machine, 0x04D0, ctypes.byref(buf), 1)

    def _set_boot_drive(self, drive_key):
        key = drive_key if drive_key in ("fdd1", "hdd1") else None
        self._boot_drive = key
        self._update_fdd_btn_labels()
        self._update_hdd_btn_labels()
        self._apply_boot_drive_request()

    def _update_hdd_btn_labels(self):
        boot_drive = getattr(self, "_boot_drive", None)
        for key, btn, prefix, path in (
            ("hdd1", getattr(self, "btn_hdd1", None), "HDD1", self._hdd1_path),
            ("hdd2", getattr(self, "btn_hdd2", None), "HDD2", self._hdd2_path),
        ):
            if btn is not None:
                suffix = " [BOOT]" if boot_drive == key else ""
                if path:
                    btn.setText(f"{prefix}: {os.path.basename(path)}{suffix}")
                else:
                    btn.setText(f"{prefix}: [None]{suffix}")

    def _update_fdd_btn_labels(self):
        boot_drive = getattr(self, "_boot_drive", None)
        for drive_id, btn, prefix, path in (
            (1, getattr(self, "btn_fdd1", None), "FDD1", self._fdd1_path),
            (2, getattr(self, "btn_fdd2", None), "FDD2", self._fdd2_path),
        ):
            if btn is not None:
                wp = bool(self.machine and self.lib.pc98_fdc_get_write_protect_drive(
                    self.machine, drive_id))
                suffix = " [WP]" if wp else ""
                if boot_drive == f"fdd{drive_id}":
                    suffix += " [BOOT]"
                btn.setText(f"{prefix}: {os.path.basename(path)}{suffix}" if path else f"{prefix}: [Empty]")
        act_wp = getattr(self, "act_fdd_wp", None)
        if act_wp is not None:
            signals_blocked = act_wp.blockSignals(True)
            act_wp.setChecked(all(
                not self.machine or self.lib.pc98_fdc_get_write_protect_drive(self.machine, d)
                for d in (1, 2) if (self._fdd1_path if d == 1 else self._fdd2_path)
            ))
            act_wp.blockSignals(signals_blocked)

    def _set_fdd_write_protect(self, wp, drive_id=None):
        if self.machine:
            drives = (drive_id,) if drive_id in (1, 2) else (1, 2)
            for drive in drives:
                self.lib.pc98_fdc_set_write_protect_drive(
                    self.machine, drive, 1 if wp else 0)
        self._update_fdd_btn_labels()

    def _set_fdd_auto_save(self, enabled):
        self.fdd_auto_save = bool(enabled)
        act = getattr(self, "act_fdd_auto_save", None)
        if act is not None and act.isChecked() != self.fdd_auto_save:
            with QtCore.QSignalBlocker(act):
                act.setChecked(self.fdd_auto_save)

    def _set_fdd_latency(self, enabled):
        self.fdd_latency = bool(enabled)
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_fdd_latency"):
            self.lib.pc98_set_fdd_latency(self.machine, 1 if self.fdd_latency else 0)

    def _auto_save_dirty_fdd(self, drive_id=None, show_warning=False):
        if not self.machine or not getattr(self, "fdd_auto_save", True):
            return True
        if getattr(self.args, "headless_smoke", False):
            return True
        drives = (drive_id,) if drive_id in (1, 2) else (1, 2)
        ok = True
        for drive in drives:
            if self.lib.pc98_fdc_get_write_protect_drive(self.machine, drive):
                continue
            if not self.lib.pc98_fdc_is_dirty_drive(self.machine, drive):
                continue
            with self.lib.lock:
                rc = self.lib.pc98_fdc_save_file_drive(self.machine, drive, None)
            if rc != 0:
                ok = False
                if show_warning:
                    QtWidgets.QMessageBox.warning(
                        self, "Save Error",
                        f"Failed to write changes back to the FDD{drive} image."
                    )
        return ok

    def _maybe_save_dirty_fdd(self, action_label="closing", drive_id=None, interactive=True):
        if not self.machine:
            return True
        if getattr(self.args, "headless_smoke", False):
            return True
        if getattr(self, "fdd_auto_save", True):
            if not self._auto_save_dirty_fdd(drive_id=drive_id, show_warning=interactive):
                return False
        drives = (drive_id,) if drive_id in (1, 2) else (1, 2)
        dirty_drives = [d for d in drives
                        if self.lib.pc98_fdc_is_dirty_drive(self.machine, d)]
        if not dirty_drives:
            return True
        if not interactive:
            return True
        ans = QtWidgets.QMessageBox.question(
            self,
            "Save Floppy Changes?",
            f"The floppy disk image has unsaved writes.\n"
            f"Write changes back to disk before {action_label}?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel,
            QtWidgets.QMessageBox.Cancel,
        )
        if ans == QtWidgets.QMessageBox.Cancel:
            return False
        if ans == QtWidgets.QMessageBox.Yes:
            for drive in dirty_drives:
                with self.lib.lock:
                    rc = self.lib.pc98_fdc_save_file_drive(self.machine, drive, None)
                if rc != 0:
                    QtWidgets.QMessageBox.warning(
                        self, "Save Error",
                        f"Failed to write changes back to the FDD{drive} image."
                    )
                    return False
        return True

    def _fdd_menu(self, drive_id, btn, prefix):
        menu = QtWidgets.QMenu(self)
        act_swap = menu.addAction("Insert / Swap Image...")
        act_mount_dir = menu.addAction("Mount Directory...")
        act_eject = menu.addAction("Eject")
        act_eject.setEnabled(not btn.text().endswith("[Empty]"))
        menu.addSeparator()
        act_wp = menu.addAction("Write Protect")
        act_wp.setCheckable(True)
        act_wp.setChecked(bool(self.machine and self.lib.pc98_fdc_get_write_protect_drive(
            self.machine, drive_id)))
        act_latency = menu.addAction("FDD Latency (2HD)")
        act_latency.setCheckable(True)
        act_latency.setChecked(bool(getattr(self, "fdd_latency", False)))
        act_boot = None
        if drive_id == 1:
            menu.addSeparator()
            act_boot = menu.addAction("Boot Flag (BOOT)")
            act_boot.setCheckable(True)
            act_boot.setChecked(getattr(self, "_boot_drive", None) == "fdd1")
        chosen = menu.exec(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        if chosen == act_swap:
            self._swap_dialog(drive_id, btn, prefix)
        elif chosen == act_mount_dir:
            self._mount_directory_dialog(drive_id, btn, prefix)
        elif chosen == act_eject:
            self._eject_drive(drive_id, btn, prefix)
        elif chosen == act_wp:
            self._set_fdd_write_protect(act_wp.isChecked(), drive_id)
        elif chosen == act_latency:
            self._set_fdd_latency(act_latency.isChecked())
        elif act_boot is not None and chosen == act_boot:
            self._set_boot_drive("fdd1" if act_boot.isChecked() else None)

    def _resolve_media_path(self, drive_id, path, prefix):
        if os.path.isdir(path):
            tmp_dir = self._archive_session.make_drive_dir(drive_id)
            packed_name = "__dir__.hdm" if drive_id in (1, 2) else "__dir__.hdi"
            packed_path = os.path.join(tmp_dir, packed_name)
            try:
                if drive_id in (1, 2):
                    fat_pack.pack_dir_to_fdd(path, packed_path)
                else:
                    fat_pack.pack_dir_to_hdd(path, packed_path)
                return packed_path
            except Exception as exc:
                self._archive_session.cleanup_drive(drive_id)
                QtWidgets.QMessageBox.warning(
                    self, "Directory Mount Error",
                    f"Failed to pack {prefix} directory into virtual disk:\n{path}\n\n{exc}",
                )
                return None
        if not archive_mount.is_archive(path):
            self._archive_session.cleanup_drive(drive_id)
            return path
        allowed = (
            archive_mount.FDD_IMAGE_EXTS
            if drive_id in (1, 2)
            else archive_mount.HDD_IMAGE_EXTS
        )
        tmp_dir = self._archive_session.make_drive_dir(drive_id)
        try:
            candidates = archive_mount.extract_archive_candidates(path, tmp_dir, allowed)
        except archive_mount.ArchiveError as exc:
            self._archive_session.cleanup_drive(drive_id)
            QtWidgets.QMessageBox.warning(
                self, "Archive Load Error",
                f"Failed to extract {prefix} archive:\n{path}\n\n{exc}",
            )
            return None
        if not candidates:
            # No disk image inside: pack extracted files into a virtual FAT image.
            packed_name = "__archive__.hdm" if drive_id in (1, 2) else "__archive__.hdi"
            packed_path = os.path.join(tmp_dir, packed_name)
            try:
                if drive_id in (1, 2):
                    fat_pack.pack_dir_to_fdd(tmp_dir, packed_path)
                else:
                    fat_pack.pack_dir_to_hdd(tmp_dir, packed_path)
                return packed_path
            except Exception as exc:
                self._archive_session.cleanup_drive(drive_id)
                QtWidgets.QMessageBox.warning(
                    self, "Archive Load Error",
                    f"Failed to pack {prefix} archive into virtual disk:\n{path}\n\n{exc}",
                )
                return None
        if len(candidates) == 1:
            return candidates[0]
        rel_items = [os.path.relpath(c, tmp_dir) for c in candidates]
        chosen, ok = QtWidgets.QInputDialog.getItem(
            self,
            f"Select {prefix} Image from Archive",
            f"Choose image in {os.path.basename(path)}:",
            rel_items,
            0,
            False,
        )
        if not ok or not chosen:
            self._archive_session.cleanup_drive(drive_id)
            return None
        return candidates[rel_items.index(chosen)]

    def _mount_media_path(self, drive_id, selected_path, prefix):
        path = self._resolve_media_path(drive_id, selected_path, prefix)
        if not path:
            return False
        rc = self.lib.pc98_swap_media(self.machine, drive_id, path.encode("utf-8"))
        if rc == 0:
            if drive_id == 1:
                self._fdd1_path = path
            elif drive_id == 2:
                self._fdd2_path = path
            elif drive_id == 3:
                self._hdd1_path = path
            elif drive_id == 4:
                self._hdd2_path = path
            if drive_id in (1, 2):
                self._update_fdd_btn_labels()
            else:
                self._update_hdd_btn_labels()
            self._refresh_disk_explorer()
            return True
        QtWidgets.QMessageBox.warning(
            self, "Media Load Error",
            f"Failed to load {prefix} image:\n{path}\n(rc={rc})"
        )
        return False

    def _mount_directory_dialog(self, drive_id, btn, prefix):
        if drive_id in (1, 2) and not self._maybe_save_dirty_fdd(
                "swapping the floppy", drive_id):
            return
        selected_dir = QtWidgets.QFileDialog.getExistingDirectory(
            self, f"Select {prefix} Directory", self._last_media_dir
        )
        if selected_dir:
            self._last_media_dir = os.path.dirname(selected_dir) or selected_dir
            self._mount_media_path(drive_id, selected_dir, prefix)

    def _swap_dialog(self, drive_id, btn, prefix, filters=None):
        if drive_id in (1, 2) and not self._maybe_save_dirty_fdd(
                "swapping the floppy", drive_id):
            return
        dlg = QtWidgets.QFileDialog(self, f"Select {prefix} Image", self._last_media_dir)
        dlg.setOption(QtWidgets.QFileDialog.DontUseNativeDialog, True)
        dlg.setFileMode(QtWidgets.QFileDialog.ExistingFile)
        dlg.setFilter(QtCore.QDir.AllDirs | QtCore.QDir.Files)
        dlg.setNameFilters(filters or [
            "PC-98 Floppy & Archives (*.img *.fdi *.d88 *.nfd *.hdm *.xdf *.zip *.rar *.lzh)",
            "PC-98 Floppy (*.img *.fdi *.d88 *.nfd *.hdm *.xdf)",
            "Archives (*.zip *.rar *.lzh)",
            "All Files (*)",
        ])
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            files = dlg.selectedFiles()
            if files:
                selected_path = files[0]
                self._last_media_dir = os.path.dirname(selected_path) or self._last_media_dir
                self._mount_media_path(drive_id, selected_path, prefix)

    def _hdd_menu(self, drive_id, btn, prefix):
        menu = QtWidgets.QMenu(self)
        act_swap = menu.addAction("Mount / Swap HDD Image...")
        act_mount_dir = menu.addAction("Mount Directory...")
        act_eject = menu.addAction("Unmount")
        act_eject.setEnabled(not btn.text().startswith(f"{prefix}: [None]"))
        act_boot = None
        if drive_id == 3:
            menu.addSeparator()
            act_boot = menu.addAction("Boot Flag (BOOT)")
            act_boot.setCheckable(True)
            act_boot.setChecked(getattr(self, "_boot_drive", None) == "hdd1")
        chosen = menu.exec(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        if chosen == act_swap:
            self._swap_dialog(
                drive_id, btn, prefix,
                filters=[
                    "PC-98 HDD & Archives (*.hdi *.nhd *.hdd *.img *.zip *.rar *.lzh)",
                    "PC-98 HDD (*.hdi *.nhd *.hdd *.img)",
                    "Archives (*.zip *.rar *.lzh)",
                    "All Files (*)",
                ],
            )
        elif chosen == act_mount_dir:
            self._mount_directory_dialog(drive_id, btn, prefix)
        elif chosen == act_eject:
            if self.lib.pc98_swap_media(self.machine, drive_id, None) == 0:
                self._archive_session.cleanup_drive(drive_id)
                if drive_id == 3:
                    self._hdd1_path = None
                    if getattr(self, "_boot_drive", None) == "hdd1":
                        self._boot_drive = None
                        self._apply_boot_drive_request()
                elif drive_id == 4:
                    self._hdd2_path = None
                self._update_hdd_btn_labels()
        elif act_boot is not None and chosen == act_boot:
            self._set_boot_drive("hdd1" if act_boot.isChecked() else None)

    HDD_BYTES_PER_CYLINDER = 512 * 17 * 8

    def _create_hdd_image(self, path, size_mb):
        """Create a blank Anex86-style HDI image and return its path."""
        if not path.lower().endswith((".hdi", ".nhd", ".hdd", ".img")):
            path += ".hdi"
        size_mb = max(1, int(size_mb))
        cylinders = max(
            1, (size_mb * 1024 * 1024) // self.HDD_BYTES_PER_CYLINDER)
        data_size = cylinders * self.HDD_BYTES_PER_CYLINDER
        file_size = data_size + 4096
        header = bytearray(4096)
        for offset, value in (
                (0x04, 10),            # Anex86 HDI marker
                (0x08, 4096),          # data offset
                (0x0C, file_size),     # total file size
                (0x10, 512),           # bytes per sector
                (0x14, 17),            # sectors per track
                (0x18, 8),             # heads
                (0x1C, cylinders)):
            header[offset:offset + 4] = int(value).to_bytes(4, "little")
        try:
            with open(path, "wb") as fp:
                fp.write(header)
                fp.truncate(file_size)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(
                self, "Create HDD Image",
                f"Failed to create {path}:\n{exc}")
            return None
        self._last_media_dir = os.path.dirname(path) or self._last_media_dir
        self.statusBar().showMessage(
            f"Created HDD image: {path} ({size_mb} MB, {cylinders} cylinders)",
            5000)
        return path

    FDD_SPECS = {
        "2hd_125": (77, 2, 8, 1024, 3, 0x20, 1, 192, 0xFE, 2),
        "2hd_144": (80, 2, 18, 512, 2, 0x20, 1, 224, 0xF0, 9),
        "2dd_640": (80, 2, 8, 512, 2, 0x10, 2, 112, 0xFB, 2),
    }

    def _create_fdd_image(self, path, fmt="2hd_125"):
        """Create a blank FAT12-formatted D88 floppy image and return its path."""
        if not path.lower().endswith(".d88"):
            path += ".d88"
        cyls, heads, spt, bps, n_code, media_d88, spc, nroot, media_bpb, spf = (
            self.FDD_SPECS.get(fmt, self.FDD_SPECS["2hd_125"])
        )
        total_secs = cyls * heads * spt
        # Build flat FAT12 payload (all sectors), then pack into D88 tracks.
        img = bytearray(total_secs * bps)
        # Boot sector BPB (LBA 0)
        img[0:3] = b"\xEB\x3C\x90"
        img[3:11] = b"PC98BIOS"
        struct.pack_into(
            "<HBHBHHBHHH", img, 11,
            bps, spc, 1, 2, nroot, total_secs, media_bpb, spf, spt, heads,
        )
        img[510:512] = b"\x55\xAA"
        fat_sig = bytes([media_bpb, 0xFF, 0xFF])
        for fat_idx in range(2):
            off = (1 + fat_idx * spf) * bps
            img[off:off + 3] = fat_sig

        hdr = bytearray(0x2B0)
        hdr[0x1B] = media_d88
        tracks = bytearray()
        cur_off = 0x2B0
        for trk in range(cyls * heads):
            c = trk // heads
            h = trk % heads
            struct.pack_into("<I", hdr, 0x20 + trk * 4, cur_off)
            for s in range(1, spt + 1):
                lba = (c * heads + h) * spt + (s - 1)
                sec_hdr = struct.pack(
                    "<BBBBHBB6sH", c, h, s, n_code, spt, 0, 0, b"\x00" * 6, bps
                )
                tracks.extend(sec_hdr)
                tracks.extend(img[lba * bps:(lba + 1) * bps])
                cur_off += 16 + bps
        struct.pack_into("<I", hdr, 0x1C, cur_off)
        try:
            with open(path, "wb") as fp:
                fp.write(hdr)
                fp.write(tracks)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(
                self, "Create FDD Image",
                f"Failed to create {path}:\n{exc}")
            return None
        self._last_media_dir = os.path.dirname(path) or self._last_media_dir
        self.statusBar().showMessage(
            f"Created FDD image: {path} ({fmt})", 5000)
        return path

    def _create_fdd_dialog(self):
        dlg = CreateFddDialog(self, self._last_media_dir)
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return None
        path, fmt = dlg.values()
        return self._create_fdd_image(path, fmt)

    def _create_hdd_dialog(self):
        dlg = CreateHddDialog(self, self._last_media_dir)
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return None
        path, size_mb = dlg.values()
        return self._create_hdd_image(path, size_mb)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.ActivationChange, QtCore.QEvent.WindowStateChange):
            self.screen_active = self.isActiveWindow() and not self.isMinimized()

    def _on_tick(self):
        if self.frame_worker.stop_pending:
            self.frame_worker.stop_pending = False
            self.on_stop()
        self._tick_div = (self._tick_div + 1) % 10
        self._refresh_midi_view()
        self._refresh_sb16_view()
        self._update_lamps()
        self._refresh_opna_view()
        self._refresh_heatmap()
        if self._tick_div % 3 == 0:
            self._refresh_serial_dump()
        if self._tick_div % 5 == 0:
            self._update_status()
            if not self.running:
                self._refresh_debugger()
                self._refresh_hex_dump()
        if self._tick_div == 0:
            self._auto_save_dirty_fdd()
            if self.heatmap_dock.isVisible():
                self._refresh_heatmap_hex()

    def _build_debugger_dock(self):
        dock = QtWidgets.QDockWidget("Disasm", self)
        dock.setObjectName("DebuggerDock")
        dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        panel = QtWidgets.QWidget()
        vbox = QtWidgets.QVBoxLayout(panel)
        vbox.setContentsMargins(8, 8, 8, 8)
        vbox.setSpacing(6)

        ctrl_row = QtWidgets.QHBoxLayout()
        btn_boot = QtWidgets.QPushButton("BOOT")
        btn_boot.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_boot.clicked.connect(self.on_boot)
        btn_reset = QtWidgets.QPushButton("RESET")
        btn_reset.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_reset.clicked.connect(self.on_reset)
        self.btn_stop = QtWidgets.QPushButton("PAUSE")
        self.btn_stop.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_stop.clicked.connect(self.on_toggle_pause)
        btn_step_in = QtWidgets.QPushButton("STEP IN")
        btn_step_in.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_step_in.clicked.connect(self.on_step_into)
        btn_step_over = QtWidgets.QPushButton("OVER")
        btn_step_over.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_step_over.clicked.connect(self.on_step_over)
        for btn in (btn_boot, btn_reset, self.btn_stop, btn_step_in, btn_step_over):
            ctrl_row.addWidget(btn)
        vbox.addLayout(ctrl_row)

        self.regs_lbl = QtWidgets.QLabel()
        self.regs_lbl.setStyleSheet(
            _FIXED_STYLE + " font-size: 12px; background: #11151c; "
            "border: 1px solid #30394a; padding: 6px;"
        )
        vbox.addWidget(self.regs_lbl)

        self.disasm_list = QtWidgets.QListWidget()
        self.disasm_list.setFocusPolicy(QtCore.Qt.NoFocus)
        self.disasm_list.setStyleSheet(_FIXED_STYLE + " font-size: 12px;")
        self.disasm_list.itemDoubleClicked.connect(self._toggle_bp_item)
        vbox.addWidget(self.disasm_list, 1)

        bp_row = QtWidgets.QHBoxLayout()
        self.bp_edit = QtWidgets.QLineEdit()
        self.bp_edit.setFocusPolicy(QtCore.Qt.ClickFocus)
        self.bp_edit.setPlaceholderText("Phys 0x1FE00 or IO 0x92")
        btn_bp = QtWidgets.QPushButton("+ BP")
        btn_bp.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_bp.clicked.connect(self._add_exec_bp_input)
        btn_iobp = QtWidgets.QPushButton("+ IO BP")
        btn_iobp.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_iobp.clicked.connect(self._add_io_bp_input)
        btn_clr = QtWidgets.QPushButton("Clear")
        btn_clr.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_clr.clicked.connect(self._clear_all_bps)
        bp_row.addWidget(self.bp_edit, 1)
        bp_row.addWidget(btn_bp)
        bp_row.addWidget(btn_iobp)
        bp_row.addWidget(btn_clr)
        vbox.addLayout(bp_row)

        self.bp_status_lbl = QtWidgets.QLabel("Double-click disassembly line to toggle BP")
        self.bp_status_lbl.setStyleSheet("color: #9aa5b4; font-size: 11px;")
        vbox.addWidget(self.bp_status_lbl)

        self.debugger_dock = dock
        dock.setWidget(panel)
        self._refresh_debugger()

    def _debug_action(self, tool, **args):
        import json
        try:
            report = self.mcp_call_tool("pc98_" + tool, args)
        except (ValueError, RuntimeError) as exc:
            if "detail" in args:
                self.debug_detail.setChecked(not args["detail"])
            QtWidgets.QMessageBox.warning(self, "Debugger", str(exc))
            return
        if "recording" in args or "detail" in args or tool in ("checkpoint", "restore", "reverse"):
            self.statusBar().showMessage(f"Debug / {tool} complete", 3000)
            return
        dialog = QtWidgets.QDialog(self)
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        dialog.setWindowTitle("Debug / " + tool.replace("_", " ").title())
        view = QtWidgets.QPlainTextEdit(dialog)
        view.setReadOnly(True)
        view.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        view.setPlainText(json.dumps(report, indent=2))
        QtWidgets.QVBoxLayout(dialog).addWidget(view)
        dialog.resize(760, 560)
        dialog.show()

    def _build_menubar(self):
        mb = self.menuBar()
        mb.setFocusPolicy(QtCore.Qt.NoFocus)
        mb.installEventFilter(self)
        self.installEventFilter(self)
        m_file = mb.addMenu("&File")
        m_file.addAction("FDD1: Insert / Swap...", lambda: self._swap_dialog(1, self.btn_fdd1, "FDD1"))
        m_file.addAction("FDD1: Eject", lambda: self._eject_drive(1, self.btn_fdd1, "FDD1"))
        m_file.addAction("FDD2: Insert / Swap...", lambda: self._swap_dialog(2, self.btn_fdd2, "FDD2"))
        m_file.addAction("FDD2: Eject", lambda: self._eject_drive(2, self.btn_fdd2, "FDD2"))
        self.act_fdd_wp = m_file.addAction("FDD: Write Protect")
        self.act_fdd_wp.setCheckable(True)
        self.act_fdd_wp.setChecked(True)
        self.act_fdd_wp.toggled.connect(self._set_fdd_write_protect)
        self.act_fdd_auto_save = m_file.addAction("FDD: Auto-Save Writes")
        self.act_fdd_auto_save.setCheckable(True)
        self.act_fdd_auto_save.setChecked(True)
        self.act_fdd_auto_save.toggled.connect(self._set_fdd_auto_save)
        m_file.addAction("Create FDD Image...", lambda: self._create_fdd_dialog())
        m_file.addAction("Create HDD Image...", lambda: self._create_hdd_dialog())
        m_file.addSeparator()
        m_io = m_file.addMenu("I/O R/W History")
        mode_grp = QtGui.QActionGroup(self)
        act_boot = m_io.addAction("Record from Boot (Ring Buffer)")
        act_boot.setCheckable(True)
        act_boot.setChecked(True)
        act_boot.triggered.connect(lambda: self._set_io_cap_mode("boot"))
        act_manual = m_io.addAction("Capture After Start (Fixed Limit)")
        act_manual.setCheckable(True)
        act_manual.triggered.connect(lambda: self._set_io_cap_mode("manual"))
        mode_grp.addAction(act_boot)
        mode_grp.addAction(act_manual)
        m_io_lim = m_io.addMenu("Max Entries")
        lim_grp = QtGui.QActionGroup(self)
        for limit in (1000, 4096, 16384, 65536):
            act_lim = m_io_lim.addAction(f"{limit:,} entries")
            act_lim.setCheckable(True)
            act_lim.setChecked(limit == self._io_max_entries)
            act_lim.triggered.connect(lambda checked=False, n=limit: self._set_io_max_entries(n))
            lim_grp.addAction(act_lim)
        m_io.addSeparator()
        m_io.addAction("Start / Restart Capture Now", self._start_io_capture)
        m_io.addAction("Save History (CSV)...", self._save_io_history)
        m_io.addAction("Clear Heatmap & History", self._clear_io_history)
        m_file.addSeparator()
        m_file.addAction("Save Screenshot (PNG)...",
                         lambda: self._save_screenshot())
        m_file.addAction("Reload App", self.on_reload_app)
        m_file.addAction("Exit", self.close)

        m_clip = mb.addMenu("&Clipboard")
        m_clip.addAction("Copy Screen Text\tCtrl+Shift+C",
                         lambda: self._copy_screen_text())
        m_clip.addAction("Copy as Image",
                         lambda: self._copy_screen_image())
        m_clip.addAction("Paste Text to Guest\tCtrl+Shift+V",
                         lambda: self._paste_from_clipboard())
        m_clip.addSeparator()
        m_clip.addAction("Cancel Paste", lambda: self._cancel_paste())

        m_emu = mb.addMenu("&Emulation")
        m_emu.addAction("Boot / Resume", self.on_boot)
        m_emu.addAction("Stop / Pause", self.on_stop)
        m_emu.addAction("Reset (Cold)", self.on_reset)
        m_emu.addAction("Reset (Soft)", self.on_soft_reset)
        m_emu.addSeparator()
        m_emu.addAction("Step Into", self.on_step_into)
        m_emu.addAction("Step Over", self.on_step_over)
        m_emu.addSeparator()
        self._turbo_action = m_emu.addAction("Turbo Mode (Unlimited CPU)")
        self._turbo_action.setCheckable(True)
        self._turbo_action.setChecked(self.cpu_ips_limit == 0)
        self._turbo_action.triggered.connect(self._toggle_turbo_mode)

        debug = mb.addMenu("&Debug")
        debug.setEnabled(hasattr(self.lib, "pc98_debug_read"))
        self.debug_recording = debug.addAction("Record Event History")
        self.debug_recording.setCheckable(True)
        self.debug_recording.setChecked(True)
        self.debug_recording.triggered.connect(
            lambda enabled: self._debug_action("history", recording=enabled, limit=1))
        self.debug_detail = debug.addAction("Record Instructions and Writes")
        self.debug_detail.setCheckable(True)
        self.debug_detail.triggered.connect(
            lambda enabled: self._debug_action("history", detail=enabled, limit=1))
        for label, tool, params in [
            ("Diagnosis…", "diagnose", {}),
            ("Recent Events…", "history", {"limit": 64}),
            ("BIOS Calls…", "bios_log", {}),
            ("Disk Transfers…", "disk_log", {}),
            ("I/O Events…", "io_log", {}),
            ("Save Checkpoint", "checkpoint", {}),
            ("Restore Checkpoint", "restore", {}),
            ("Record One Step", "reverse", {"op": "step"}),
            ("Step Back", "reverse", {"op": "back"}),
        ]:
            debug.addAction(label, lambda checked=False, t=tool, a=params: self._debug_action(t, **a))

        m_screen = mb.addMenu("&Screen")
        m_screen.addAction("Composite (Std)", lambda: self.layer_tabs.setCurrentIndex(0))
        m_screen.addAction("TVRAM Only", lambda: self.layer_tabs.setCurrentIndex(1))
        m_screen.addAction("GVRAM Only", lambda: self.layer_tabs.setCurrentIndex(2))
        m_screen.addSeparator()
        act_1to1 = m_screen.addAction("1:1 Pixel Scale (640x400)")
        act_1to1.setCheckable(True)
        act_1to1.setChecked(self.pixel_1to1)
        act_1to1.toggled.connect(self.btn_1to1.setChecked)
        self.btn_1to1.toggled.connect(act_1to1.setChecked)
        self._act_aspect_4_3 = m_screen.addAction("4:3 CRT Aspect Ratio")
        self._act_aspect_4_3.setCheckable(True)
        self._act_aspect_4_3.setChecked(self.aspect_4_3)
        self._act_aspect_4_3.toggled.connect(self._on_toggle_aspect_4_3)
        m_filter = m_screen.addMenu("Display Filter")
        filter_grp = QtGui.QActionGroup(self)
        self._display_filter_actions = {}
        for label, mode in (
            ("Auto (Smooth on 4:3)", "auto"),
            ("Sharp (Nearest)", "sharp"),
            ("Smooth (Bilinear)", "smooth"),
            ("Soft Focus (Light)", "soft_light"),
            ("Soft Focus (Medium)", "soft"),
            ("CRT Bloom (Glow)", "bloom"),
        ):
            act_f = m_filter.addAction(label)
            act_f.setCheckable(True)
            act_f.setChecked(mode == self.display_filter)
            act_f.triggered.connect(
                lambda checked=False, m=mode: self._set_display_filter(m))
            filter_grp.addAction(act_f)
            self._display_filter_actions[mode] = act_f
        self._act_scanlines = m_screen.addAction("200-Line Scanlines")
        self._act_scanlines.setCheckable(True)
        self._act_scanlines.setChecked(self.scanlines_200)
        self._act_scanlines.toggled.connect(lambda checked: setattr(self, "scanlines_200", bool(checked)))
        self._act_crt_scanlines = m_screen.addAction("CRT Scanlines (Overlay)")
        self._act_crt_scanlines.setCheckable(True)
        self._act_crt_scanlines.setChecked(self.crt_scanlines)
        self._act_crt_scanlines.toggled.connect(self._on_toggle_crt_scanlines)
        m_screen.addSeparator()
        m_gdc_clock = m_screen.addMenu("GDC Clock")
        self._gdc_clock_menu = m_gdc_clock
        gdc_clock_grp = QtGui.QActionGroup(self)
        self._gdc_clock_actions = {}
        for label, v in (
            ("Auto (Guest)", -1),
            ("Force 0", 0),
            ("Force 1", 1),
            ("Force 2", 2),
            ("Force 3", 3),
        ):
            act_clk = m_gdc_clock.addAction(label)
            act_clk.setCheckable(True)
            act_clk.setChecked(v == self.gdc_clock_override)
            act_clk.triggered.connect(
                lambda checked=False, val=v: self._set_gdc_clock_override(val))
            gdc_clock_grp.addAction(act_clk)
            self._gdc_clock_actions[v] = act_clk
        self._refresh_gdc_clock_title()

        m_sound = mb.addMenu("&Sound")
        self._act_sound_mute = m_sound.addAction("Mute")
        self._act_sound_mute.setCheckable(True)
        self._act_sound_mute.setChecked(self.opna_mute.isChecked())
        self._act_sound_mute.toggled.connect(self.opna_mute.setChecked)
        self.opna_mute.toggled.connect(self._act_sound_mute.setChecked)
        self._act_midi_enable = m_sound.addAction("MIDI (MPU-401)")
        self._act_midi_enable.setCheckable(True)
        self._act_midi_enable.setChecked(self.midi_enabled)
        self._act_midi_enable.toggled.connect(self._set_midi_enabled)
        self._act_sb16_enable = m_sound.addAction("Sound Blaster 16 (CT2720)")
        self._act_sb16_enable.setCheckable(True)
        self._act_sb16_enable.setChecked(self.sb16_enabled)
        self._act_sb16_enable.toggled.connect(self._set_sb16_enabled)
        m_buf = m_sound.addMenu("Sound Buffer")
        buf_grp = QtGui.QActionGroup(self)
        self._opna_buffer_actions = {}
        for label, ms in (
            ("20 ms", 20),
            ("40 ms", 40),
            ("80 ms (Default)", 80),
            ("120 ms", 120),
            ("200 ms", 200),
        ):
            act_buf = m_buf.addAction(label)
            act_buf.setCheckable(True)
            act_buf.setChecked(ms == self.opna_buffer_ms)
            act_buf.triggered.connect(lambda checked=False, v=ms: self._set_opna_buffer_ms(v))
            buf_grp.addAction(act_buf)
            self._opna_buffer_actions[ms] = act_buf

        m_hw = mb.addMenu("&Hardware")
        m_model = m_hw.addMenu("Machine Model")
        self._machine_model_menu = m_model
        model_grp = QtGui.QActionGroup(self)
        self._machine_model_actions = {}
        for label, mm in (
            ("PC-9801/F/E/M (Digital 8-color, legacy)", 0),
            ("PC-9801VM/VX+ / PC-9821 (Analog 16-color)", 1),
            ("PC-9821 (256-color PEGC, default)", 2),
        ):
            act_model = m_model.addAction(label)
            act_model.setCheckable(True)
            act_model.setChecked(mm == self.machine_model)
            act_model.triggered.connect(
                lambda checked=False, val=mm: self._set_machine_model(val))
            model_grp.addAction(act_model)
            self._machine_model_actions[mm] = act_model
        m_cpu = m_hw.addMenu("CPU Speed")
        cpu_grp = QtGui.QActionGroup(self)
        self._cpu_speed_actions = {}
        for label, ips in (
            ("Unlimited", 0),
            ("8086 5MHz (~0.3 MIPS)", 300_000),
            ("V30 8MHz (~1 MIPS)", 1_000_000),
            ("286 10MHz (~1.5 MIPS)", 1_500_000),
            ("286 12MHz (~2 MIPS)", 2_000_000),
            ("386SX 16MHz (~2.5 MIPS)", 2_500_000),
            ("386DX 20MHz (~4 MIPS)", 4_000_000),
            ("386DX 33MHz (~6 MIPS)", 6_000_000),
            ("486SX 25MHz (~10 MIPS)", 10_000_000),
            ("486DX 33MHz (~14 MIPS)", 14_000_000),
            ("486DX2 66MHz (~20 MIPS)", 20_000_000),
        ):
            act_cpu = m_cpu.addAction(label)
            act_cpu.setCheckable(True)
            act_cpu.setChecked(ips == self.cpu_ips_limit)
            act_cpu.triggered.connect(lambda checked=False, v=ips: self._set_cpu_ips_limit(v))
            cpu_grp.addAction(act_cpu)
            self._cpu_speed_actions[ips] = act_cpu

        m_hw.addSeparator()
        m_hw.addAction("DIP Switches...", self._on_open_dipsw_dialog)
        m_mouse = m_hw.addMenu("Mouse")
        self._act_mouse_capture = m_mouse.addAction("Capture Mouse")
        self._act_mouse_capture.setCheckable(True)
        self._act_mouse_capture.setShortcut(QtGui.QKeySequence("Ctrl+Alt+M"))
        self._act_mouse_capture.toggled.connect(self._set_mouse_capture)
        self.screen_lbl.mouse_capture_cb = lambda cap: (
            self._act_mouse_capture.blockSignals(True),
            self._act_mouse_capture.setChecked(cap),
            self._act_mouse_capture.blockSignals(False),
        )
        m_mouse.addSeparator()
        m_msens = m_mouse.addMenu("Sensitivity")
        msens_grp = QtGui.QActionGroup(self)
        msens_grp.setExclusive(True)
        self._mouse_sens_actions = {}
        for val in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
            act = m_msens.addAction(f"{val:g}x")
            act.setCheckable(True)
            act.setChecked(abs(self.screen_lbl.mouse_sensitivity - val) < 1e-6)
            act.triggered.connect(lambda checked=False, v=val: self._set_mouse_sensitivity(v))
            msens_grp.addAction(act)
            self._mouse_sens_actions[val] = act
        m_myscale = m_mouse.addMenu("Y-Axis Scale")
        myscale_grp = QtGui.QActionGroup(self)
        myscale_grp.setExclusive(True)
        self._mouse_yscale_actions = {}
        for val in (1.0, 1.5, 2.0):
            act = m_myscale.addAction(f"{val:g}x")
            act.setCheckable(True)
            act.setChecked(abs(self.screen_lbl.mouse_y_scale - val) < 1e-6)
            act.triggered.connect(lambda checked=False, v=val: self._set_mouse_y_scale(v))
            myscale_grp.addAction(act)
            self._mouse_yscale_actions[val] = act
        m_mrate = m_mouse.addMenu("IRQ Rate")
        mrate_grp = QtGui.QActionGroup(self)
        mrate_grp.setExclusive(True)
        self._mouse_irq_rate_actions = {}
        for label, hz in (("120 Hz (Default)", 120), ("60 Hz", 60), ("30 Hz", 30), ("15 Hz", 15)):
            act = m_mrate.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.mouse_irq_rate == hz)
            act.triggered.connect(lambda checked=False, r=hz: self._set_mouse_irq_rate(r))
            mrate_grp.addAction(act)
            self._mouse_irq_rate_actions[hz] = act
        m_hw.addSeparator()
        self.m_mcp = m_hw.addMenu("MCP Server")
        self._act_mcp_enable = self.m_mcp.addAction("Enable MCP Server")
        self._act_mcp_enable.setCheckable(True)
        self._act_mcp_enable.setChecked(getattr(self, "mcp_srv", None) is not None)
        self._act_mcp_enable.triggered.connect(self._on_toggle_mcp_server)
        self._act_mcp_status = self.m_mcp.addAction("Status: Stopped")
        self._act_mcp_status.setEnabled(False)
        self.m_mcp.addAction("Set Port...", self._on_set_mcp_port)
        self._refresh_mcp_menu()

        m_view = mb.addMenu("&View")
        m_view.addAction(self.debugger_dock.toggleViewAction())
        m_view.addAction(self.hex_dock.toggleViewAction())
        m_view.addAction(self.file_dock.toggleViewAction())
        m_view.addAction(self.serial_dock.toggleViewAction())
        m_view.addAction(self.disk_dock.toggleViewAction())
        m_view.addAction(self.heatmap_dock.toggleViewAction())
        m_view.addAction(self.gdc_dock.toggleViewAction())
        m_view.addAction(self.opna_dock.toggleViewAction())
        m_view.addAction(self.midi_dock.toggleViewAction())
        m_view.addAction(self.sb16_dock.toggleViewAction())
        m_view.addAction(self.keys_dock.toggleViewAction())
        m_view.addSeparator()
        self._act_side_panel = m_view.addAction("Show Side Panel")
        self._act_side_panel.setCheckable(True)
        self._act_side_panel.setChecked(True)
        self._act_side_panel.setShortcut(QtGui.QKeySequence("Ctrl+B"))
        self._act_side_panel.toggled.connect(self._set_side_panel_visible)
        m_view.addSeparator()
        m_view.addAction("DIP Switches...", self._on_open_dipsw_dialog)
        m_view.addAction("Reset Dock Tabs", self._reset_dock_tabs)
        for dock in (*self._all_docks(), self.keys_dock):
            dock.visibilityChanged.connect(lambda _v: self._schedule_dock_tab_close_buttons())
            dock.dockLocationChanged.connect(lambda _a: self._schedule_dock_tab_close_buttons())
        for dock in self._all_docks():
            dock.visibilityChanged.connect(lambda _v: self._sync_side_panel_toggle())
        self._schedule_dock_tab_close_buttons()

    def _build_extra_docks(self):
        # 1. HEX Dump dock (split right of Debugger)
        self.hex_dock = QtWidgets.QDockWidget("HEX Dump", self)
        self.hex_dock.setObjectName("HexDumpDock")
        self.hex_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        hw = QtWidgets.QWidget()
        hl = QtWidgets.QVBoxLayout(hw)
        hl.setContentsMargins(6, 6, 6, 6)
        hrow = QtWidgets.QHBoxLayout()
        self.hex_addr_edit = QtWidgets.QLineEdit("0x00500")
        self.hex_addr_edit.setFocusPolicy(QtCore.Qt.ClickFocus)
        self.hex_addr_edit.setPlaceholderText("0x00500 or 0000:0500")
        self.hex_addr_edit.returnPressed.connect(self._jump_hex_addr)
        btn_go = QtWidgets.QPushButton("Go")
        btn_go.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_go.clicked.connect(self._jump_hex_addr)
        hrow.addWidget(self.hex_addr_edit, 1)
        hrow.addWidget(btn_go)
        hl.addLayout(hrow)
        self.hex_view = QtWidgets.QPlainTextEdit()
        self.hex_view.setReadOnly(True)
        self.hex_view.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.hex_view.setFont(_make_fixed_font(12))
        self.hex_view.setStyleSheet(_FIXED_STYLE + " font-size: 12px;")
        self.hex_view.setFocusPolicy(QtCore.Qt.NoFocus)
        self.hex_view.setMouseTracking(True)
        self.hex_view.viewport().setMouseTracking(True)
        self.hex_view.viewport().installEventFilter(self)
        hl.addWidget(self.hex_view, 1)
        self.hex_dock.setWidget(hw)

        # 2. File View dock (tabified with HEX Dump)
        self.file_dock = QtWidgets.QDockWidget("File View", self)
        self.file_dock.setObjectName("FileViewDock")
        self.file_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        fw = QtWidgets.QWidget()
        fl = QtWidgets.QVBoxLayout(fw)
        fl.setContentsMargins(6, 6, 6, 6)
        fmedia = QtWidgets.QHBoxLayout()
        self.btn_fv_fdd1 = QtWidgets.QPushButton("FDD1: [Empty]")
        self.btn_fv_fdd1.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_fv_fdd1.setEnabled(False)
        self.btn_fv_fdd1.clicked.connect(lambda: self._fileview_pick_drive("FDD1"))
        self.btn_fv_fdd2 = QtWidgets.QPushButton("FDD2: [Empty]")
        self.btn_fv_fdd2.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_fv_fdd2.setEnabled(False)
        self.btn_fv_fdd2.clicked.connect(lambda: self._fileview_pick_drive("FDD2"))
        btn_open_host = QtWidgets.QPushButton("Host File...")
        btn_open_host.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_open_host.clicked.connect(self._open_host_file)
        self.btn_fv_hex = QtWidgets.QPushButton("HEX")
        self.btn_fv_hex.setCheckable(True)
        self.btn_fv_hex.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_fv_hex.toggled.connect(lambda _: self._render_file_view())
        self._file_raw_bytes = b""
        self._file_encoding = "cp932"
        fmedia.addWidget(self.btn_fv_fdd1)
        fmedia.addWidget(self.btn_fv_fdd2)
        fmedia.addStretch(1)
        fmedia.addWidget(self.btn_fv_hex)
        fmedia.addWidget(btn_open_host)
        fl.addLayout(fmedia)
        self.file_title_lbl = QtWidgets.QLabel("No file selected")
        self.file_title_lbl.setStyleSheet("color: #9aa5b4; font-size: 11px;")
        fl.addWidget(self.file_title_lbl)
        self.file_view = QtWidgets.QPlainTextEdit()
        self.file_view.setReadOnly(True)
        self.file_view.setFocusPolicy(QtCore.Qt.NoFocus)
        fl.addWidget(self.file_view, 1)
        self.file_dock.setWidget(fw)

        # 3. Serial Dump (COM1) dock (tabified with HEX Dump / File View)
        self.serial_dock = QtWidgets.QDockWidget("Serial", self)
        self.serial_dock.setObjectName("SerialDumpDock")
        self.serial_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        sw = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(sw)
        sl.setContentsMargins(6, 6, 6, 6)
        srow = QtWidgets.QHBoxLayout()
        srow.addWidget(QtWidgets.QLabel("COM1 RS-232C (0x30/0x32)"))
        srow.addStretch(1)
        btn_supload = QtWidgets.QPushButton("Upload File...")
        btn_supload.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_supload.clicked.connect(self._upload_com1_file)
        btn_sclr = QtWidgets.QPushButton("Clear")
        btn_sclr.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_sclr.clicked.connect(lambda: self.serial_view.clear())
        srow.addWidget(btn_supload)
        srow.addWidget(btn_sclr)
        sl.addLayout(srow)
        self.serial_view = QtWidgets.QPlainTextEdit()
        self.serial_view.setReadOnly(True)
        self.serial_view.setFocusPolicy(QtCore.Qt.NoFocus)
        sl.addWidget(self.serial_view, 1)
        stx_row = QtWidgets.QHBoxLayout()
        self.serial_tx_edit = QtWidgets.QLineEdit()
        self.serial_tx_edit.setFocusPolicy(QtCore.Qt.ClickFocus)
        self.serial_tx_edit.setPlaceholderText("Type text to send to COM1 RX (adds CR)...")
        self.serial_tx_edit.returnPressed.connect(self._send_com1_line)
        btn_ssend = QtWidgets.QPushButton("Send")
        btn_ssend.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_ssend.clicked.connect(self._send_com1_line)
        btn_seof = QtWidgets.QPushButton("EOF (1Ah)")
        btn_seof.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_seof.setToolTip("Send 0x1A (Ctrl+Z / BASIC EOF) to COM1 RX")
        btn_seof.clicked.connect(self._send_com1_eof)
        stx_row.addWidget(self.serial_tx_edit, 1)
        stx_row.addWidget(btn_ssend)
        stx_row.addWidget(btn_seof)
        sl.addLayout(stx_row)
        self.serial_dock.setWidget(sw)

        # 4. Disk Explorer (FDD1 / FDD2) dock (split vertically below HEX Dump)
        self.disk_dock = QtWidgets.QDockWidget("Disk Explorer", self)
        self.disk_dock.setObjectName("DiskExplorerDock")
        self.disk_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        dw = QtWidgets.QWidget()
        dl = QtWidgets.QVBoxLayout(dw)
        dl.setContentsMargins(6, 6, 6, 6)
        self.disk_tree = QtWidgets.QTreeWidget()
        self.disk_tree.setMinimumWidth(260)
        self.disk_tree.setFocusPolicy(QtCore.Qt.NoFocus)
        self.disk_tree.setHeaderLabels(["Name", "Size", "Cluster"])
        self.disk_tree.itemDoubleClicked.connect(self._on_disk_item_open)
        dl.addWidget(self.disk_tree, 1)
        self.disk_dock.setWidget(dw)

        # 5. Memory (Mem / I/O Map) dock — first tab in Memory -> HEXDUMP -> DISASM order
        self.heatmap_dock = QtWidgets.QDockWidget("Memory", self)
        self.heatmap_dock.setObjectName("HeatmapDock")
        self.heatmap_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        mw = QtWidgets.QWidget()
        ml = QtWidgets.QVBoxLayout(mw)
        ml.setContentsMargins(6, 6, 6, 6)
        maps_row = QtWidgets.QHBoxLayout()
        maps_row.setSpacing(8)

        mem_col = QtWidgets.QVBoxLayout()
        mem_t = QtWidgets.QLabel("Memory Write (1 MiB, 4K/cell)")
        mem_t.setStyleSheet("color: #9aa5b4; font-size: 10px;")
        self.heatmap_lbl = QtWidgets.QLabel()
        self.heatmap_lbl.setFixedSize(208, 144)
        self.heatmap_lbl.setMouseTracking(True)
        self.heatmap_lbl.setCursor(QtCore.Qt.PointingHandCursor)
        self.heatmap_lbl.mousePressEvent = self._on_heatmap_click
        self.heatmap_lbl.mouseMoveEvent = self._on_heatmap_hover
        mem_col.addWidget(mem_t)
        mem_col.addWidget(self.heatmap_lbl)

        io_col = QtWidgets.QVBoxLayout()
        io_t = QtWidgets.QLabel("I/O Map 00h-FFh (G=R, O=W, Y=RW)")
        io_t.setStyleSheet("color: #9aa5b4; font-size: 10px;")
        self.iomap_lbl = QtWidgets.QLabel()
        self.iomap_lbl.setFixedSize(208, 144)
        self.iomap_lbl.setMouseTracking(True)
        self.iomap_lbl.mouseMoveEvent = self._on_iomap_hover
        io_col.addWidget(io_t)
        io_col.addWidget(self.iomap_lbl)

        maps_row.addLayout(mem_col)
        maps_row.addLayout(io_col)
        maps_row.addStretch(1)
        ml.addLayout(maps_row)
        hinfo = QtWidgets.QHBoxLayout()
        self.btn_heatmap_hex_toggle = QtWidgets.QPushButton("HEX ▾")
        self.btn_heatmap_hex_toggle.setCheckable(True)
        self.btn_heatmap_hex_toggle.setChecked(True)
        self.btn_heatmap_hex_toggle.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_heatmap_hex_toggle.setToolTip("Show/Hide Memory HEX dump")
        self.btn_heatmap_hex_toggle.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        self.btn_heatmap_hex_toggle.toggled.connect(self._set_heatmap_hex_visible)
        self.heatmap_sel_lbl = QtWidgets.QLabel("Cell: 00000h-00FFFh (+000h)")
        self.heatmap_sel_lbl.setStyleSheet("color: #9aa5b4; font-size: 10px;")
        self._btn_heatmap_hprev = QtWidgets.QPushButton("-100h")
        self._btn_heatmap_hprev.setFocusPolicy(QtCore.Qt.NoFocus)
        self._btn_heatmap_hprev.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        self._btn_heatmap_hprev.clicked.connect(lambda: self._step_heatmap_hex(-0x100))
        self._btn_heatmap_hnext = QtWidgets.QPushButton("+100h")
        self._btn_heatmap_hnext.setFocusPolicy(QtCore.Qt.NoFocus)
        self._btn_heatmap_hnext.setStyleSheet("font-size: 10px; padding: 2px 6px;")
        self._btn_heatmap_hnext.clicked.connect(lambda: self._step_heatmap_hex(0x100))
        hinfo.addWidget(self.btn_heatmap_hex_toggle)
        hinfo.addWidget(self.heatmap_sel_lbl, 1)
        hinfo.addWidget(self._btn_heatmap_hprev)
        hinfo.addWidget(self._btn_heatmap_hnext)
        ml.addLayout(hinfo)
        self.heatmap_hex_view = QtWidgets.QPlainTextEdit()
        self.heatmap_hex_view.setReadOnly(True)
        self.heatmap_hex_view.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.heatmap_hex_view.setFont(_make_fixed_font(11))
        self.heatmap_hex_view.setFocusPolicy(QtCore.Qt.NoFocus)
        self.heatmap_hex_view.setMouseTracking(True)
        self.heatmap_hex_view.viewport().setMouseTracking(True)
        self.heatmap_hex_view.viewport().installEventFilter(self)
        self.heatmap_hex_view.setStyleSheet(_FIXED_STYLE + " font-size: 11px; background: #11151c;")
        ml.addWidget(self.heatmap_hex_view, 1)
        self.setDockOptions(
            QtWidgets.QMainWindow.AllowTabbedDocks
            | QtWidgets.QMainWindow.AllowNestedDocks
            | QtWidgets.QMainWindow.GroupedDragging
        )
        self.heatmap_dock.setWidget(mw)
        self.gdc_dock = QtWidgets.QDockWidget("GDC / Palette", self)
        self.gdc_dock.setObjectName("gdc_dock")
        self.gdc_view = QtWidgets.QTextBrowser()
        self.gdc_view.setFocusPolicy(QtCore.Qt.NoFocus)
        self.gdc_dock.setWidget(self.gdc_view)
        self._last_gdc_debug = None
        self.gdc_dock.visibilityChanged.connect(self._refresh_gdc_view)
        self.opna_dock = QtWidgets.QDockWidget("FM / OPNA", self)
        self.opna_dock.setObjectName("opna_dock")
        opna_panel = QtWidgets.QWidget()
        opna_panel.setObjectName("OpnaMdxPanel")
        opna_panel.setStyleSheet(
            "QWidget#OpnaMdxPanel { background-color: #070b12; }"
            "QLabel { color: #4b7ec4; background: transparent; }"
        )
        opna_layout = QtWidgets.QVBoxLayout(opna_panel)
        opna_layout.setContentsMargins(6, 6, 6, 6)
        opna_layout.setSpacing(2)
        output_row = QtWidgets.QHBoxLayout()
        output_row.addWidget(QtWidgets.QLabel("Output"))
        self.opna_output = QtWidgets.QComboBox()
        self.opna_output.setFocusPolicy(QtCore.Qt.NoFocus)
        self.opna_output.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.opna_output.setMinimumContentsLength(12)
        output_row.addWidget(self.opna_output, 1)
        self.opna_mute = QtWidgets.QPushButton("Mute")
        self.opna_mute.setFocusPolicy(QtCore.Qt.NoFocus)
        self.opna_mute.setCheckable(True)
        output_row.addWidget(self.opna_mute)
        opna_layout.addLayout(output_row)
        # Cross-platform monospace: Courier New (native on Windows) and
        # Liberation Mono (metric-compatible, common on Linux) keep the
        # same advances and nearly the same look on both platforms.
        fixed_font = QtGui.QFont()
        _fixed_families = QtGui.QFontDatabase.families()
        for _family in ("Unifont", "Unifont-JP", "DejaVu Sans Mono",
                        "Consolas", "Liberation Mono", "Menlo",
                        "Courier New", "Monospace"):
            if _family in _fixed_families:
                fixed_font.setFamily(_family)
                break
        else:
            fixed_font = QtGui.QFontDatabase.systemFont(
                QtGui.QFontDatabase.FixedFont)
        fixed_font.setPixelSize(16 if "Unifont" in fixed_font.family() else 12)
        fixed_font.setFixedPitch(True)
        fixed_font.setStyleStrategy(QtGui.QFont.NoAntialias)
        fixed_font.setBold(False if "Unifont" in fixed_font.family() else True)
        fixed_fm = QtGui.QFontMetrics(fixed_font)

        def pin_label(label, lines=1):
            label.setFont(fixed_font)
            label.setFixedHeight(fixed_fm.lineSpacing() * lines + 4)
            return label

        def add_slider_row(title, maximum=150, default=100, tick=50):
            row = QtWidgets.QHBoxLayout()
            lbl_title = QtWidgets.QLabel(title)
            lbl_title.setMinimumWidth(46)
            row.addWidget(lbl_title)
            slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setFocusPolicy(QtCore.Qt.NoFocus)
            slider.setRange(0, maximum)
            slider.setValue(default)
            slider.setTickInterval(tick)
            lbl_val = pin_label(QtWidgets.QLabel(f"{default:>3}%"))
            lbl_val.setMinimumWidth(40)
            row.addWidget(slider, 1)
            row.addWidget(lbl_val)
            opna_layout.addLayout(row)
            return slider, lbl_val

        self.opna_volume, self.opna_volume_label = add_slider_row("Volume", 600, 400, 100)
        self.opna_fm_volume, self.opna_fm_volume_label = add_slider_row("FM")
        self.opna_ssg_volume, self.opna_ssg_volume_label = add_slider_row("SSG")
        self.opna_view = QtWidgets.QLabel()
        self.opna_view.setWordWrap(False)
        pin_label(self.opna_view, 4)
        self.opna_view.setSizePolicy(
            QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        opna_layout.addWidget(self.opna_view)
        self.opna_channels = []
        for channel in range(1, 7):
            label = pin_label(QtWidgets.QLabel(f"FM {channel}"))
            keyboard = FmKeyboard()
            opna_layout.addWidget(label)
            opna_layout.addWidget(keyboard)
            self.opna_channels.append((label, keyboard))
        self.opna_ssg = []
        self.opna_ssg_noise_lamps = []
        for channel in ("A", "B", "C"):
            label = pin_label(QtWidgets.QLabel(f"SSG {channel} · —"))
            tone_lbl = pin_label(QtWidgets.QLabel("· Tone"))
            tone_lamp = ActivityLamp("", "#2b6cb0")
            tone_lamp.setToolTip(f"SSG {channel} Tone LED")
            noise_lbl = pin_label(QtWidgets.QLabel("· Noise"))
            noise_lamp = ActivityLamp("", "#2b6cb0")
            noise_lamp.setToolTip(f"SSG {channel} Noise LED")
            vol_lbl = pin_label(QtWidgets.QLabel("· Vol  0"))
            row = QtWidgets.QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(4)
            row.addWidget(label, 0)
            row.addWidget(tone_lbl, 0)
            row.addWidget(tone_lamp, 0, QtCore.Qt.AlignVCenter)
            row.addWidget(noise_lbl, 0)
            row.addWidget(noise_lamp, 0, QtCore.Qt.AlignVCenter)
            row.addWidget(vol_lbl, 0)
            row.addStretch(1)
            keyboard = FmKeyboard()
            opna_layout.addLayout(row)
            opna_layout.addWidget(keyboard)
            self.opna_ssg.append((label, keyboard))
            self.opna_ssg_noise_lamps.append((tone_lamp, noise_lamp, vol_lbl))
        self.opna_adpcm_label = pin_label(QtWidgets.QLabel("ADPCM · STOP"))
        opna_layout.addWidget(self.opna_adpcm_label)
        self.opna_rhythm_label = pin_label(QtWidgets.QLabel("Rhythm"))
        opna_layout.addWidget(self.opna_rhythm_label)
        rhythm_row = QtWidgets.QHBoxLayout()
        rhythm_row.setSpacing(4)
        self.opna_rhythm_boxes = {}
        self._rhythm_lvl = [0.0] * 6
        for name in ("BD", "SD", "TOP", "HH", "TOM", "RIM"):
            box = QtWidgets.QLabel(name)
            box.setAlignment(QtCore.Qt.AlignCenter)
            box.setFont(fixed_font)
            box.setFixedHeight(22)
            box.setStyleSheet(self._rhythm_box_style(0.0))
            rhythm_row.addWidget(box, 1)
            self.opna_rhythm_boxes[name] = box
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.VLine)
        sep.setFixedWidth(1)
        sep.setStyleSheet("background: #2d3542; border: none;")
        rhythm_row.addSpacing(4)
        rhythm_row.addWidget(sep)
        rhythm_row.addSpacing(4)
        self.opna_pcm86_box = QtWidgets.QLabel("86PCM")
        self.opna_pcm86_box.setAlignment(QtCore.Qt.AlignCenter)
        self.opna_pcm86_box.setFont(fixed_font)
        self.opna_pcm86_box.setFixedHeight(22)
        self.opna_pcm86_box.setStyleSheet(self._rhythm_box_style(0.0))
        rhythm_row.addWidget(self.opna_pcm86_box, 1)
        opna_layout.addLayout(rhythm_row)
        opna_layout.addStretch()
        scroll = QtWidgets.QScrollArea()
        scroll.setFocusPolicy(QtCore.Qt.NoFocus)
        scroll.setWidgetResizable(True)
        scroll.setWidget(opna_panel)
        self.opna_dock.setWidget(scroll)
        self.opna_dock.visibilityChanged.connect(self._refresh_opna_view)

        self.midi_dock = QtWidgets.QDockWidget("MIDI", self)
        self.midi_dock.setObjectName("midi_dock")
        self.midi_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        midi_panel = QtWidgets.QWidget()
        midi_layout = QtWidgets.QVBoxLayout(midi_panel)
        midi_layout.setContentsMargins(6, 6, 6, 6)
        midi_layout.setSpacing(6)
        midi_top = QtWidgets.QHBoxLayout()
        self.midi_enable_chk = QtWidgets.QCheckBox("Enable MIDI (MPU-401)")
        self.midi_enable_chk.setFocusPolicy(QtCore.Qt.NoFocus)
        self.midi_enable_chk.setChecked(self.midi_enabled)
        self.midi_enable_chk.toggled.connect(self._set_midi_enabled)
        midi_top.addWidget(self.midi_enable_chk)
        midi_top.addStretch(1)
        btn_midi_test = QtWidgets.QPushButton("Test Note")
        btn_midi_test.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_midi_test.clicked.connect(lambda: self._midi_out.test_note() if getattr(self, "_midi_out", None) else None)
        midi_top.addWidget(btn_midi_test)
        btn_midi_reset = QtWidgets.QPushButton("Reset")
        btn_midi_reset.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_midi_reset.setToolTip("Send All Notes Off / All Sound Off and reset MIDI output")
        btn_midi_reset.clicked.connect(self._reset_midi_output)
        midi_top.addWidget(btn_midi_reset)
        btn_midi_clear = QtWidgets.QPushButton("Clear")
        btn_midi_clear.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_midi_clear.clicked.connect(self._clear_midi_view)
        midi_top.addWidget(btn_midi_clear)
        midi_layout.addLayout(midi_top)
        midi_vol_row = QtWidgets.QHBoxLayout()
        self.midi_vol_lbl = QtWidgets.QLabel(f"Vol: {self.midi_volume:3d}%")
        self.midi_vol_lbl.setFixedWidth(56)
        midi_vol_row.addWidget(self.midi_vol_lbl)
        self.midi_vol_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.midi_vol_slider.setFocusPolicy(QtCore.Qt.NoFocus)
        self.midi_vol_slider.setRange(0, 100)
        self.midi_vol_slider.setValue(self.midi_volume)
        self.midi_vol_slider.valueChanged.connect(self._set_midi_volume)
        midi_vol_row.addWidget(self.midi_vol_slider, 1)
        midi_layout.addLayout(midi_vol_row)
        self.midi_status_lbl = QtWidgets.QLabel("Status: OFF")
        midi_layout.addWidget(self.midi_status_lbl)
        midi_scroll = QtWidgets.QScrollArea()
        midi_scroll.setWidgetResizable(True)
        midi_keys_host = QtWidgets.QWidget()
        midi_keys_grid = QtWidgets.QGridLayout(midi_keys_host)
        midi_keys_grid.setContentsMargins(2, 2, 2, 2)
        midi_keys_grid.setHorizontalSpacing(4)
        midi_keys_grid.setVerticalSpacing(2)
        self._midi_ch_rows = []
        for ch in range(16):
            ch_lbl = QtWidgets.QLabel(f"DR" if ch == 9 else f"C{ch + 1:02d}")
            ch_lbl.setFixedWidth(28)
            ch_lbl.setStyleSheet("font-family: Consolas, monospace; font-size: 11px;")
            prog_lbl = QtWidgets.QLabel("P--")
            prog_lbl.setFixedWidth(30)
            prog_lbl.setStyleSheet("font-family: Consolas, monospace; font-size: 11px; color: #9aa5b1;")
            kb = MidiKeyboard()
            midi_keys_grid.addWidget(ch_lbl, ch, 0)
            midi_keys_grid.addWidget(prog_lbl, ch, 1)
            midi_keys_grid.addWidget(kb, ch, 2)
            self._midi_ch_rows.append((ch_lbl, prog_lbl, kb))
        midi_keys_grid.setColumnStretch(2, 1)
        midi_scroll.setWidget(midi_keys_host)
        midi_layout.addWidget(midi_scroll, 2)
        self.midi_log_view = QtWidgets.QPlainTextEdit()
        self.midi_log_view.setReadOnly(True)
        self.midi_log_view.setMaximumBlockCount(128)
        self.midi_log_view.setMaximumHeight(96)
        midi_layout.addWidget(self.midi_log_view, 1)
        self.midi_dock.setWidget(midi_panel)
        self.midi_dock.visibilityChanged.connect(self._refresh_midi_view)

        self.sb16_dock = QtWidgets.QDockWidget("SB16", self)
        self.sb16_dock.setObjectName("sb16_dock")
        self.sb16_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        sb16_panel = QtWidgets.QWidget()
        sb16_layout = QtWidgets.QVBoxLayout(sb16_panel)
        sb16_layout.setContentsMargins(6, 6, 6, 6)
        sb16_layout.setSpacing(6)
        sb16_top = QtWidgets.QHBoxLayout()
        self.sb16_enable_chk = QtWidgets.QCheckBox("Enable Sound Blaster 16 (CT2720)")
        self.sb16_enable_chk.setFocusPolicy(QtCore.Qt.NoFocus)
        self.sb16_enable_chk.setChecked(self.sb16_enabled)
        self.sb16_enable_chk.toggled.connect(self._set_sb16_enabled)
        sb16_top.addWidget(self.sb16_enable_chk)
        sb16_top.addStretch(1)
        btn_sb16_midi = QtWidgets.QPushButton("Open MIDI Tab")
        btn_sb16_midi.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_sb16_midi.clicked.connect(lambda: (self.midi_dock.show(), self.midi_dock.raise_()))
        sb16_top.addWidget(btn_sb16_midi)
        sb16_layout.addLayout(sb16_top)
        self.sb16_status_lbl = QtWidgets.QLabel("SB16: OFF")
        sb16_layout.addWidget(self.sb16_status_lbl)

        self.sb16_mix_bars = {}
        mix_grid = QtWidgets.QGridLayout()
        mix_grid.setContentsMargins(0, 0, 0, 0)
        mix_grid.setHorizontalSpacing(6)
        mix_grid.setVerticalSpacing(2)
        for row_i, (key, label) in enumerate((
            ("master", "Master"),
            ("voice", "Voice"),
            ("fm", "OPL3 FM"),
            ("pcm", "DSP PCM"),
        )):
            lbl = QtWidgets.QLabel(label)
            lbl.setFont(fixed_font)
            lbl.setFixedWidth(56)
            bar = QtWidgets.QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setTextVisible(True)
            bar.setFixedHeight(14)
            mix_grid.addWidget(lbl, row_i, 0)
            mix_grid.addWidget(bar, row_i, 1)
            self.sb16_mix_bars[key] = bar
        sb16_layout.addLayout(mix_grid)

        sb16_scroll = QtWidgets.QScrollArea()
        sb16_scroll.setFocusPolicy(QtCore.Qt.NoFocus)
        sb16_scroll.setWidgetResizable(True)
        sb16_ch_host = QtWidgets.QWidget()
        sb16_ch_layout = QtWidgets.QVBoxLayout(sb16_ch_host)
        sb16_ch_layout.setContentsMargins(2, 2, 2, 2)
        sb16_ch_layout.setSpacing(3)
        self._sb16_opl_rows = []
        for ch in range(18):
            bank = ch // 9
            idx = ch % 9
            row_w = QtWidgets.QHBoxLayout()
            row_w.setSpacing(4)
            lbl = QtWidgets.QLabel(f"B{bank}·{idx + 1}")
            lbl.setFont(fixed_font)
            lbl.setFixedWidth(36)
            info = QtWidgets.QLabel("--")
            info.setFont(fixed_font)
            info.setFixedWidth(48)
            info.setStyleSheet("color: #9aa5b4;")
            kb = FmKeyboard()
            kb.setFixedHeight(20)
            row_w.addWidget(lbl)
            row_w.addWidget(info)
            row_w.addWidget(kb, 1)
            sb16_ch_layout.addLayout(row_w)
            self._sb16_opl_rows.append((lbl, info, kb))
        sb16_ch_layout.addStretch(1)
        sb16_scroll.setWidget(sb16_ch_host)
        sb16_layout.addWidget(sb16_scroll, 1)

        self.sb16_dock.setWidget(sb16_panel)
        self.sb16_dock.visibilityChanged.connect(self._refresh_sb16_view)

        self._reset_dock_tabs()

        self._refresh_hex_dump()
        self._refresh_disk_explorer()
        self._refresh_heatmap()
        self._refresh_heatmap_hex()

    def _set_cpu_ips_limit(self, ips):
        self.cpu_ips_limit = max(0, int(ips))
        if self.cpu_ips_limit > 0:
            self._last_limited_cpu_ips = self.cpu_ips_limit
        act = self._cpu_speed_actions.get(self.cpu_ips_limit)
        if act is not None:
            act.setChecked(True)
        if hasattr(self, "_turbo_action"):
            self._turbo_action.setChecked(self.cpu_ips_limit == 0)

    def _toggle_turbo_mode(self, checked=False):
        self._set_cpu_ips_limit(0 if checked else self._last_limited_cpu_ips)

    def _set_opna_buffer_ms(self, ms):
        self.opna_buffer_ms = max(20, min(500, int(ms)))
        act = self._opna_buffer_actions.get(self.opna_buffer_ms)
        if act is not None:
            act.setChecked(True)
        if hasattr(self, "opna_media_devices"):
            self._select_opna_output()

    def _refresh_gdc_clock_title(self):
        v = self.gdc_clock_override
        label = "Auto (Guest)" if v < 0 else f"Force {v}"
        self._gdc_clock_menu.setTitle(f"GDC Clock: {label}")

    def _set_machine_model(self, model, reboot=True):
        model = max(0, min(2, int(model)))
        changed = model != getattr(self, "machine_model", 2)
        self.machine_model = model
        self.cfg.machine_model = model
        act = getattr(self, "_machine_model_actions", {}).get(model)
        if act is not None and not act.isChecked():
            act.setChecked(True)
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_machine_model"):
            self.lib.pc98_set_machine_model(self.machine, model)
        if hasattr(self, "_settings"):
            self._settings.setValue("hardware/machine_model", model)
        if reboot and changed and getattr(self, "machine", None) and hasattr(self, "frame_worker"):
            self.on_reset()

    def _apply_dipsw_to_machine(self):
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_dipsw"):
            arr = (ctypes.c_uint8 * 3)(*self.dipsw)
            self.lib.pc98_set_dipsw(self.machine, arr)

    def _apply_midi_to_machine(self):
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_midi_enabled"):
            self.lib.pc98_set_midi_enabled(self.machine, 1 if self.midi_enabled else 0)
        midi_dev = getattr(self, "_midi_out", None)
        if midi_dev is not None:
            if self.midi_enabled or getattr(self, "sb16_enabled", False):
                midi_dev.open()
            else:
                midi_dev.close()

    def _apply_mouse_irq_rate_to_machine(self):
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_mouse_irq_rate"):
            self.lib.pc98_set_mouse_irq_rate(self.machine, int(self.mouse_irq_rate))

    def _set_mouse_irq_rate(self, hz):
        self.mouse_irq_rate = _normalize_mouse_irq_rate(hz)
        if hasattr(self, "_settings"):
            self._settings.setValue("mouse/irq_rate", self.mouse_irq_rate)
        act = getattr(self, "_mouse_irq_rate_actions", {}).get(self.mouse_irq_rate)
        if act is not None and not act.isChecked():
            act.setChecked(True)
        self._apply_mouse_irq_rate_to_machine()

    def _apply_sb16_to_machine(self):
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_sb16_enabled"):
            self.lib.pc98_set_sb16_enabled(self.machine, 1 if self.sb16_enabled else 0)
        midi_dev = getattr(self, "_midi_out", None)
        if midi_dev is not None:
            if self.midi_enabled or self.sb16_enabled:
                midi_dev.open()
            else:
                midi_dev.close()

    def _set_sb16_enabled(self, enabled):
        self.sb16_enabled = bool(enabled)
        self._settings.setValue("sound/sb16_enabled", self.sb16_enabled)
        if hasattr(self, "_act_sb16_enable") and self._act_sb16_enable.isChecked() != self.sb16_enabled:
            self._act_sb16_enable.blockSignals(True)
            self._act_sb16_enable.setChecked(self.sb16_enabled)
            self._act_sb16_enable.blockSignals(False)
        if hasattr(self, "sb16_enable_chk") and self.sb16_enable_chk.isChecked() != self.sb16_enabled:
            self.sb16_enable_chk.blockSignals(True)
            self.sb16_enable_chk.setChecked(self.sb16_enabled)
            self.sb16_enable_chk.blockSignals(False)
        self._apply_sb16_to_machine()
        self._refresh_midi_view()
        self._refresh_sb16_view()

    def _pump_midi_output(self):
        if not (getattr(self, "midi_enabled", False) or getattr(self, "sb16_enabled", False)):
            return
        if not getattr(self, "machine", None) or not hasattr(self.lib, "pc98_read_midi_tx"):
            return
        midi_dev = getattr(self, "_midi_out", None)
        if midi_dev is None or not midi_dev.is_open:
            return
        buf = self._midi_rx_buf
        while True:
            n = self.lib.pc98_read_midi_tx(self.machine, buf, len(buf))
            if n == 0:
                break
            midi_dev.feed(bytes(buf[:n]))

    def _set_midi_enabled(self, enabled):
        self.midi_enabled = bool(enabled)
        self._settings.setValue("sound/midi_enabled", self.midi_enabled)
        if hasattr(self, "_act_midi_enable") and self._act_midi_enable.isChecked() != self.midi_enabled:
            self._act_midi_enable.blockSignals(True)
            self._act_midi_enable.setChecked(self.midi_enabled)
            self._act_midi_enable.blockSignals(False)
        if hasattr(self, "midi_enable_chk") and self.midi_enable_chk.isChecked() != self.midi_enabled:
            self.midi_enable_chk.blockSignals(True)
            self.midi_enable_chk.setChecked(self.midi_enabled)
            self.midi_enable_chk.blockSignals(False)
        self._apply_midi_to_machine()
        self._refresh_midi_view()

    def _reset_midi_output(self):
        if getattr(self, "_midi_out", None) is not None:
            self._midi_out.reset()
        self._refresh_midi_view()

    def _set_midi_volume(self, percent):
        self.midi_volume = max(0, min(100, int(percent)))
        self._settings.setValue("sound/midi_volume", self.midi_volume)
        if hasattr(self, "midi_vol_lbl"):
            self.midi_vol_lbl.setText(f"Vol: {self.midi_volume:3d}%")
        if getattr(self, "_midi_out", None) is not None:
            self._midi_out.set_master_volume(self.midi_volume)

    def _clear_midi_view(self):
        if getattr(self, "_midi_out", None) is not None:
            self._midi_out.clear_stats()
        self._refresh_midi_view()

    def _refresh_sb16_view(self):
        if not hasattr(self, "sb16_dock") or not self.sb16_dock.isVisible():
            return
        dbg = (ctypes.c_uint8 * 72)()
        has_dbg = bool(getattr(self, "machine", None) and hasattr(self.lib, "pc98_get_sb16_debug"))
        if has_dbg:
            self.lib.pc98_get_sb16_debug(self.machine, dbg)
        core_on = bool(dbg[0]) if has_dbg else bool(getattr(self, "sb16_enabled", False))
        flags = int(dbg[1])
        sr = int(dbg[2]) | (int(dbg[3]) << 8)
        irq_sel = int(dbg[10]) & 0x0F
        dma_sel = int(dbg[11]) & 0x0F
        irq_name = {0x01: "INT0", 0x02: "INT1", 0x04: "INT41", 0x08: "INT5"}.get(irq_sel, f"{irq_sel:#x}")
        dma_name = "ch3" if (dma_sel & 0x08) else "ch0"
        dsp_bits = "16b" if (flags & 0x02) else "8b"
        dsp_ch = "ST" if (flags & 0x04) else "MO"
        dsp_run = "PLAY" if (flags & 0x01) else "IDLE"
        st = self._get_midi_state_dict()
        self.sb16_status_lbl.setText(
            f"SB16: {'ON' if core_on else 'OFF'} | {irq_name}/{dma_name} | "
            f"DSP {dsp_run} {dsp_bits} {dsp_ch} {sr}Hz | "
            f"MIDI: {st['note_on_count']} notes"
        )
        if hasattr(self, "sb16_mix_bars"):
            def _mix_pct(lo, hi):
                return int(round((((lo >> 3) & 0x1F) + ((hi >> 3) & 0x1F)) * 100 / 62))
            self.sb16_mix_bars["master"].setValue(_mix_pct(dbg[4], dbg[5]))
            self.sb16_mix_bars["voice"].setValue(_mix_pct(dbg[6], dbg[7]))
            self.sb16_mix_bars["fm"].setValue(_mix_pct(dbg[8], dbg[9]))
            self.sb16_mix_bars["pcm"].setValue(int(round(int(dbg[12]) * 100 / 255)))
        for ch, (_lbl, info, kb) in enumerate(getattr(self, "_sb16_opl_rows", ())):
            base = 16 + ch * 3
            key_on = bool(dbg[base])
            fnum = int(dbg[base + 1]) | ((int(dbg[base + 2]) & 0x03) << 8)
            block = (int(dbg[base + 2]) >> 2) & 0x07
            if key_on and fnum > 0:
                freq = fnum * 49716.0 / float(1 << (20 - block))
                note = max(0, min(127, int(round(69.0 + 12.0 * math.log2(freq / 440.0)))))
                info.setText(f"{int(round(freq))}Hz")
                kb.set_note(note)
            else:
                info.setText("--")
                kb.set_note(None)

    def _refresh_midi_view(self):
        if not hasattr(self, "midi_dock") or not self.midi_dock.isVisible():
            return
        st = self._get_midi_state_dict()
        self.midi_status_lbl.setText(
            f"MPU-401: {'ON' if st['enabled'] else 'OFF'} | "
            f"Output: {'OPEN' if st['is_open'] else 'CLOSED'} ({st['platform']}) | "
            f"TX: {st['bytes_sent']}B | Short: {st['short_count']} | "
            f"NoteOn: {st['note_on_count']} | SysEx: {st['sysex_count']}"
        )
        channels = st.get("channels") or []
        for ch, (_ch_lbl, prog_lbl, kb) in enumerate(getattr(self, "_midi_ch_rows", ())):
            if ch < len(channels):
                info = channels[ch]
                prog_lbl.setText(f"P{info['program']:02d}" if ch != 9 else f"D{info['program']:02d}")
                kb.set_notes(info["notes"])
            else:
                prog_lbl.setText("P--")
                kb.set_notes(())
        self.midi_log_view.setPlainText("\n".join(st["recent_events"]))

    def _get_midi_state_dict(self):
        dev_st = self._midi_out.status() if getattr(self, "_midi_out", None) is not None else {
            "platform": sys.platform,
            "is_open": False,
            "device_id": 0xFFFFFFFF,
            "bytes_sent": 0,
            "short_count": 0,
            "note_on_count": 0,
            "sysex_count": 0,
            "recent_events": [],
            "channels": [],
        }
        core_enabled = bool(self.midi_enabled)
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_get_midi_enabled"):
            core_enabled = bool(self.lib.pc98_get_midi_enabled(self.machine))
        sb16_core_enabled = bool(getattr(self, "sb16_enabled", False))
        if getattr(self, "machine", None) and hasattr(self.lib, "pc98_get_sb16_enabled"):
            sb16_core_enabled = bool(self.lib.pc98_get_sb16_enabled(self.machine))
        return {
            "enabled": bool(self.midi_enabled),
            "core_enabled": core_enabled,
            "sb16_enabled": bool(getattr(self, "sb16_enabled", False)),
            "sb16_core_enabled": sb16_core_enabled,
            **dev_st,
        }

    def _read_memsw_from_machine(self, machine=None):
        target = machine if machine is not None else getattr(self, "machine", None)
        if target and hasattr(self.lib, "pc98_get_memsw"):
            out = (ctypes.c_uint8 * 8)()
            self.lib.pc98_get_memsw(target, out)
            return [int(v) & 0xFF for v in out]
        return None

    def _apply_memsw_to_machine(self):
        memsw = getattr(self, "memsw", None)
        if memsw is not None and getattr(self, "machine", None) and hasattr(self.lib, "pc98_set_memsw"):
            arr = (ctypes.c_uint8 * 8)(*memsw)
            self.lib.pc98_set_memsw(self.machine, arr)

    def _set_dipsw(self, dipsw, reboot=False):
        self.dipsw = _parse_dipsw(dipsw)
        self._apply_dipsw_to_machine()
        if hasattr(self, "_settings"):
            self._settings.setValue(
                "hardware/dipsw", ",".join(f"{v:02x}" for v in self.dipsw))
        if reboot and getattr(self, "machine", None) and hasattr(self, "frame_worker"):
            self.on_reset()

    def _on_open_dipsw_dialog(self):
        dlg = DipSwitchDialog(getattr(self, "dipsw", _DEFAULT_DIPSW), parent=self)
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            self._set_dipsw(dlg.values(), reboot=dlg.reset_requested)

    def _set_gdc_clock_override(self, v):
        self.gdc_clock_override = -1 if v < 0 else (int(v) & 3)
        act = self._gdc_clock_actions.get(self.gdc_clock_override)
        if act is not None:
            act.setChecked(True)
        if self.machine and hasattr(self.lib, "pc98_set_gdc_clock_override"):
            self.lib.pc98_set_gdc_clock_override(
                self.machine, self.gdc_clock_override)
        self._refresh_gdc_clock_title()

    def _all_docks(self):
        return (
            self.heatmap_dock,
            self.hex_dock,
            self.debugger_dock,
            self.file_dock,
            self.serial_dock,
            self.disk_dock,
            self.gdc_dock,
            self.opna_dock,
            self.midi_dock,
            self.sb16_dock,
        )

    def _schedule_dock_tab_close_buttons(self):
        if getattr(self, "_tab_close_timer_pending", False):
            return
        self._tab_close_timer_pending = True
        QtCore.QTimer.singleShot(0, self._install_dock_tab_close_buttons)

    def _install_dock_tab_close_buttons(self):
        self._tab_close_timer_pending = False
        layer_tabs = getattr(self, "layer_tabs", None)
        docks_by_title = {}
        for d in (*self._all_docks(), getattr(self, "keys_dock", None)):
            if d is not None:
                docks_by_title[d.windowTitle()] = d
        for tb in self.findChildren(QtWidgets.QTabBar, options=QtCore.Qt.FindDirectChildrenOnly):
            if tb is layer_tabs:
                continue
            tb.setFocusPolicy(QtCore.Qt.NoFocus)
            for child in tb.findChildren(QtWidgets.QToolButton):
                child.setFocusPolicy(QtCore.Qt.NoFocus)
            for i in range(tb.count()):
                existing = tb.tabButton(i, QtWidgets.QTabBar.RightSide)
                if existing is not None and existing.objectName() == "DockTabCloseBtn":
                    continue
                raw_title = tb.tabText(i).replace("&&", "\0").replace("&", "").replace("\0", "&")
                dock = docks_by_title.get(raw_title)
                if dock is None:
                    continue
                btn = QtWidgets.QPushButton("×", tb)
                btn.setObjectName("DockTabCloseBtn")
                btn.setFixedSize(16, 16)
                btn.setFocusPolicy(QtCore.Qt.NoFocus)
                btn.setToolTip(f"Close {dock.windowTitle()}")
                btn.clicked.connect(lambda _c=False, d=dock: d.close())
                tb.setTabButton(i, QtWidgets.QTabBar.RightSide, btn)

    def _sync_side_panel_toggle(self):
        any_open = any(not d.isHidden() and not d.isFloating() for d in self._all_docks())
        if hasattr(self, "btn_side_panel"):
            with QtCore.QSignalBlocker(self.btn_side_panel):
                self.btn_side_panel.setChecked(any_open)
            self.btn_side_panel.setText("Sidebar ▸" if any_open else "◂ Sidebar")
        if hasattr(self, "_act_side_panel"):
            with QtCore.QSignalBlocker(self._act_side_panel):
                self._act_side_panel.setChecked(any_open)

    def _set_side_panel_visible(self, visible):
        docks = self._all_docks()
        if visible:
            saved = set(self._saved_side_panel_docks or ())
            if saved:
                restored = False
                for d in docks:
                    if d.objectName() in saved:
                        d.show()
                        restored = True
                if not restored:
                    self._reset_dock_tabs()
            else:
                self._reset_dock_tabs()
        else:
            open_names = [d.objectName() for d in docks if not d.isHidden() and not d.isFloating()]
            if open_names:
                self._saved_side_panel_docks = open_names
            for d in docks:
                if not d.isFloating():
                    d.hide()
        self._sync_side_panel_toggle()

    def _reset_dock_tabs(self):
        docks = self._all_docks()
        for d in docks:
            d.setFloating(False)
            d.show()
        self.addDockWidget(QtCore.Qt.RightDockWidgetArea, self.heatmap_dock)
        prev = self.heatmap_dock
        for d in docks[1:]:
            self.tabifyDockWidget(prev, d)
            prev = d
        self.heatmap_dock.raise_()
        self._sync_side_panel_toggle()
        self._schedule_dock_tab_close_buttons()

    def _refresh_gdc_view(self):
        if not self.gdc_dock.isVisible() or not hasattr(self, "frame_worker"):
            return
        snapshot = self.frame_worker.take_snapshot()
        if not snapshot:
            return
        state = snapshot["gdc"]
        pegc_on, pegc_pal = snapshot.get("pegc", (0, b""))
        key = (state, pegc_on, pegc_pal if pegc_on else b"")
        if key == self._last_gdc_debug:
            return
        self._last_gdc_debug = key
        cmd, pitch, zoom, mode = state[:4]
        pram = state[4:20]
        digital = state[20:24]
        analog = bool(mode & 1)
        def palette_table(is_analog):
            rows = []
            for index in range(16 if is_analog else 8):
                if is_analog:
                    start = 24 + 3 * index
                    r, g, b = (value * 17 for value in state[start:start + 3])
                else:
                    reg = digital[(3, 1, 2, 0)[index & 3]]
                    color = reg if index & 4 else reg >> 4
                    r, g, b = (255 if color & bit else 0 for bit in (2, 4, 1))
                rows.append(
                    f'<tr><td>{index:X}</td><td bgcolor="#{r:02X}{g:02X}{b:02X}">'
                    f'&nbsp;&nbsp;&nbsp;&nbsp;</td><td>{r:02X} {g:02X} {b:02X}</td></tr>'
                )
            name = "Analog 16" if is_analog else "Digital 8"
            return (
                f"<h4>{name}</h4>"
                "<table><tr><th>Index</th><th>Color</th><th>RGB</th></tr>"
                + "".join(rows) + "</table>"
            )

        def pegc_table(pal):
            groups = 4
            per = 256 // groups
            rows = []
            for row in range(per):
                cells = []
                for grp in range(groups):
                    index = grp * per + row
                    r, g, b = pal[3 * index:3 * index + 3]
                    cells.append(
                        f'<td>{index:02X}</td><td bgcolor="#{r:02X}{g:02X}{b:02X}">'
                        f'&nbsp;&nbsp;&nbsp;</td><td>{r:02X} {g:02X} {b:02X}</td>'
                    )
                rows.append("<tr>" + "".join(cells) + "</tr>")
            head = "".join("<th>Index</th><th>Color</th><th>RGB</th>"
                           for _ in range(groups))
            return ("<h4>PEGC 256</h4><table><tr>" + head + "</tr>"
                    + "".join(rows) + "</table>")

        sad = pram[0] | ((pram[1] & 0x3F) << 8)
        lines = ((pram[3] & 0x3F) << 4) | (pram[2] >> 4)
        self.gdc_view.setHtml(
            f"<p>Graphics GDC command: {cmd:02X}h<br>Pitch: {pitch}<br>"
            f"Vertical repeat: ×{zoom}<br>SAD1: {sad:04X}h (word)<br>SL1: {lines}<br>"
            f"PRAM: {pram.hex(' ').upper()}</p>"
            f"<p>6Ah = {mode:02X}h<br>"
            f"Digital registers A8 / AA / AC / AE: {digital.hex(' ').upper()}</p>"
            + (pegc_table(pegc_pal) if pegc_on else palette_table(analog))
        )

    def _setup_opna_audio(self):
        self.opna_audio_label = "Audio output unavailable"
        self.opna_audio_thread = None
        self.opna_audio_worker = None
        self.opna_output.addItem("Default", None)
        self.opna_output.setEnabled(False)
        self.opna_mute.setEnabled(False)
        self.opna_volume.valueChanged.connect(self._set_opna_volume)
        self.opna_fm_volume.valueChanged.connect(self._set_opna_mix)
        self.opna_ssg_volume.valueChanged.connect(self._set_opna_mix)
        if not getattr(self.args, "opna", True):
            self.opna_audio_label = "Disabled"
            return
        if QtMultimedia is None or getattr(self.args, "headless_smoke", False):
            return
        self.opna_media_devices = QtMultimedia.QMediaDevices(self)
        self.opna_audio_format = QtMultimedia.QAudioFormat()
        self.opna_audio_format.setSampleRate(48000)
        self.opna_audio_format.setChannelCount(2)
        self.opna_audio_format.setSampleFormat(QtMultimedia.QAudioFormat.Int16)
        self.opna_output.setEnabled(True)
        self.opna_mute.setEnabled(True)
        self.opna_output.currentIndexChanged.connect(self._select_opna_output)
        self.opna_mute.toggled.connect(self._mute_opna_output)
        self.opna_media_devices.audioOutputsChanged.connect(self._update_opna_outputs)
        self.opna_audio_thread = QtCore.QThread(self)
        self.opna_audio_thread.setObjectName("pc98-audio-output")
        self.opna_audio_worker = OpnaAudioOutput(self)
        self.opna_audio_worker.moveToThread(self.opna_audio_thread)
        self.opna_audio_thread.finished.connect(self.opna_audio_worker.deleteLater)
        self.opna_output_configured.connect(self.opna_audio_worker.configure, QtCore.Qt.QueuedConnection)
        self.opna_output_muted.connect(self.opna_audio_worker.set_muted, QtCore.Qt.QueuedConnection)
        self.opna_output_gain.connect(self.opna_audio_worker.set_gain, QtCore.Qt.QueuedConnection)
        self.opna_output_stopped.connect(self.opna_audio_worker.stop, QtCore.Qt.QueuedConnection)
        self.opna_audio_thread.start()
        self._update_opna_outputs()

    def _update_opna_outputs(self):
        selected = self.opna_output.currentData()
        with QtCore.QSignalBlocker(self.opna_output):
            self.opna_output.clear()
            self.opna_output.addItem("Default", None)
            for device in self.opna_media_devices.audioOutputs():
                self.opna_output.addItem(device.description(), bytes(device.id()))
            index = self.opna_output.findData(selected) if selected is not None else 0
            self.opna_output.setCurrentIndex(max(0, index))
        self._select_opna_output()

    def _select_opna_output(self):
        selected = self.opna_output.currentData()
        device = self.opna_media_devices.defaultAudioOutput()
        if selected is not None:
            device = next((d for d in self.opna_media_devices.audioOutputs()
                           if bytes(d.id()) == selected), device)
        if device.isNull():
            self.opna_audio_label = "No output device"
            device = None
        elif not device.isFormatSupported(self.opna_audio_format):
            self.opna_audio_label = f"{device.description()} · 48 kHz stereo unavailable"
            device = None
        else:
            self.opna_audio_label = f"{device.description()} · 48 kHz stereo"
        self.opna_output_configured.emit(
            device, self.opna_audio_format, self.opna_mute.isChecked(), self.opna_buffer_ms)
        self._refresh_opna_view()

    def _mute_opna_output(self, muted):
        self.opna_output_muted.emit(muted)
        self.opna_mute.setText("Unmute" if muted else "Mute")
        self._refresh_opna_view()

    def _set_opna_volume(self, percent):
        self.opna_volume_label.setText(f"{percent:>3}%")
        self.opna_output_gain.emit(percent / 100.0)

    def _set_opna_mix(self, _value=0):
        fm = self.opna_fm_volume.value()
        ssg = self.opna_ssg_volume.value()
        self.opna_fm_volume_label.setText(f"{fm:>3}%")
        self.opna_ssg_volume_label.setText(f"{ssg:>3}%")
        if self.machine:
            self.lib.pc98_set_opna_mix(self.machine, fm, ssg)

    def _stop_opna_audio(self):
        self.opna_output_stopped.emit()

    def _shutdown_opna_audio(self):
        if self.opna_audio_thread is not None:
            QtCore.QMetaObject.invokeMethod(
                self.opna_audio_worker, "shutdown", QtCore.Qt.BlockingQueuedConnection)
            self.opna_audio_thread.quit()
            self.opna_audio_thread.wait()
            self.opna_audio_thread = None
            self.opna_audio_worker = None

    @staticmethod
    def _rhythm_box_style(level_norm):
        base = _FIXED_STYLE + " font-size: 11px; font-weight: bold; border-radius: 3px; padding: 2px 4px;"
        if level_norm <= 0.02:
            return base + " background: #0d1522; color: #36507a; border: 1px solid #1d2d44;"
        t = max(0.0, min(1.0, level_norm))
        if t < 0.5:
            u = t * 2.0
            r = int(18 + u * (37 - 18))
            g = int(42 + u * (99 - 42))
            b = int(82 + u * (176 - 82))
        else:
            u = (t - 0.5) * 2.0
            r = int(37 + u * (59 - 37))
            g = int(99 + u * (130 - 99))
            b = int(176 + u * (206 - 176))
        return base + f" background: rgb({r},{g},{b}); color: #ffffff; border: 1px solid #e2e8f0;"

    def _refresh_opna_view(self):
        if not self.opna_dock.isVisible() or not hasattr(self, "frame_worker"):
            return
        snapshot = self.frame_worker.take_snapshot()
        if not snapshot:
            return
        data = snapshot["opna"]
        if not data[0]:
            self.opna_view.setText("OPNA disabled")
            return
        count = snapshot["counters"][_OPNA_COUNTER_INDEX]
        muted = self.opna_mute.isChecked()
        ssg = snapshot["ssg"]
        adpcm = snapshot.get("adpcm") or (0,) * 8
        rhythm = snapshot.get("rhythm") or (0,) * 8
        pcm86 = snapshot.get("pcm86") or (0,) * 8
        state = (data, ssg, adpcm, rhythm, pcm86, count, self.opna_audio_label, muted)
        if state == getattr(self, "_last_opna_debug", None):
            return
        self._last_opna_debug = state
        def heat_span(key, text, raw_val):
            prev_vals = getattr(self, "_opna_prev_fields", None)
            if prev_vals is None:
                prev_vals = {}
                self._opna_prev_fields = prev_vals
            changed = key in prev_vals and prev_vals[key] != raw_val
            prev_vals[key] = raw_val
            esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if changed:
                return f'<span style="color:#6cb2ff;">{esc}</span>'
            return esc

        names = ("C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B")
        active_sources = []
        fm_on = False
        for index, (label, keyboard) in enumerate(self.opna_channels):
            key, lo, hi = data[6 + index * 3:9 + index * 3]
            fnum = lo | ((hi & 7) << 8)
            block = (hi >> 3) & 7
            midi = None
            note = "—"
            if key and fnum:
                hz = fnum * (2.0 ** (block - 1)) * 7987200 / (144 * 2**20)
                midi = round(69 + 12 * math.log2(hz / 440))
                note = f"{names[midi % 12]}{midi // 12 - 1}"
                fm_on = True
            note_html = heat_span(f"fm{index}_note", f"{note:<3}", note)
            key_html = heat_span(f"fm{index}_key", f"{key:02X}", key)
            label.setText(f'<span style="white-space:pre;">FM {index + 1} {note_html} · Key-on {key_html}</span>')
            keyboard.set_note(midi)
        if fm_on:
            active_sources.append("FM")
        ssg_tone_on = False
        ssg_noise_on = False
        for index, (label, keyboard) in enumerate(self.opna_ssg):
            tone = not bool(ssg[7] & (1 << index))
            noise = not bool(ssg[7] & (8 << index))
            period = ssg[2 * index] | ((ssg[2 * index + 1] & 15) << 8)
            level = ssg[8 + index]
            volume = "Env" if level & 0x10 else str(level & 15)
            midi = None
            note = "—"
            if tone and (level & 0x1F):
                hz = 7987200 / (64 * max(1, period))
                midi = round(69 + 12 * math.log2(hz / 440))
                note = f"{names[midi % 12]}{midi // 12 - 1}"
                ssg_tone_on = True
            lamp_entry = (self.opna_ssg_noise_lamps[index]
                          if index < len(getattr(self, "opna_ssg_noise_lamps", ())) else None)
            if isinstance(lamp_entry, tuple) and len(lamp_entry) == 3:
                tone_lamp, noise_lamp, vol_lbl = lamp_entry
            elif isinstance(lamp_entry, tuple):
                tone_lamp = None
                noise_lamp, vol_lbl = lamp_entry
            else:
                tone_lamp, noise_lamp, vol_lbl = None, lamp_entry, None
            if tone and (level & 0x1F):
                if tone_lamp is not None:
                    tone_lamp.pulse()
            elif tone_lamp is not None:
                tone_lamp.decay()
            if noise and (level & 0x1F):
                ssg_noise_on = True
                if noise_lamp is not None:
                    noise_lamp.pulse()
            elif noise_lamp is not None:
                noise_lamp.decay()
            note_html = heat_span(f"ssg{index}_note", f"{note:<3}", note)
            vol_html = heat_span(f"ssg{index}_vol", f"{volume:>3}", volume)
            if vol_lbl is not None:
                label.setText(
                    f'<span style="white-space:pre;">SSG {"ABC"[index]} {note_html}</span>'
                )
                vol_lbl.setText(
                    f'<span style="white-space:pre;">· Vol {vol_html}</span>'
                )
            else:
                tone_html = heat_span(f"ssg{index}_tone", 'on ' if tone else 'off', tone)
                noise_html = heat_span(f"ssg{index}_noise", 'on ' if noise else 'off', noise)
                label.setText(
                    f'<span style="white-space:pre;">SSG {"ABC"[index]} {note_html} · '
                    f'Tone {tone_html} · Noise {noise_html} · Vol {vol_html}</span>'
                )
            keyboard.set_note(midi)
        if ssg_tone_on:
            active_sources.append("SSG")
        if ssg_noise_on:
            active_sources.append("Noise")
        adpcm = snapshot.get("adpcm") or (0,) * 8
        ctrl1, ctrl2 = adpcm[0], adpcm[1]
        delta_n = adpcm[2] | (adpcm[3] << 8)
        adpcm_lvl = adpcm[4]
        state = "PLAY" if (ctrl1 & 0x80) else ("REC" if (ctrl1 & 0x40) else "STOP")
        if ctrl1 & 0x10:
            state += " RPT"
        if ctrl1 & 0x80:
            active_sources.append("ADPCM")
        pan = ("L" if (ctrl2 & 0x80) else "") + ("R" if (ctrl2 & 0x40) else "") or "--"
        rate_hz = round(delta_n * 55467 / 65536) if delta_n else 0
        state_html = heat_span("adpcm_state", f"{state:<8}", state)
        rate_html = heat_span("adpcm_rate", f"{rate_hz:>5}", rate_hz)
        lvl_html = heat_span("adpcm_lvl", f"{adpcm_lvl:>3}", adpcm_lvl)
        self.opna_adpcm_label.setText(
            f'<span style="white-space:pre;">ADPCM · {state_html} · {pan:<2} · {rate_html} Hz · Lvl {lvl_html}</span>'
        )
        rhythm = snapshot.get("rhythm") or (0,) * 8
        r_mask, r_tl = rhythm[0] & 0x3F, rhythm[1] & 0x3F
        if r_mask:
            active_sources.append("Rhythm")
        self.opna_rhythm_label.setText(f"Rhythm · TL {r_tl:>2}")
        for bit, name in enumerate(("BD", "SD", "TOP", "HH", "TOM", "RIM")):
            if r_mask & (1 << bit):
                ch_lvl = rhythm[2 + bit] & 0x1F
                eff = (ch_lvl / 31.0) * (r_tl / 63.0)
                self._rhythm_lvl[bit] = max(0.08, eff)
            else:
                self._rhythm_lvl[bit] = 0.0
            self.opna_rhythm_boxes[name].setStyleSheet(
                self._rhythm_box_style(self._rhythm_lvl[bit])
            )
        fifoctrl, dactrl, p_vol, _p_mask = pcm86[0], pcm86[1], pcm86[2] & 0x0F, pcm86[3]
        fifo_cnt = pcm86[4] | (pcm86[5] << 8)
        p_lvl = pcm86[6]
        p_rates = (44100, 33075, 22050, 16537, 11025, 8268, 5512, 4134)
        p_rate = p_rates[fifoctrl & 7]
        p_bits = "8bit" if (dactrl & 0x40) else "16bit"
        p_pan = ("L" if (dactrl & 0x20) else "") + ("R" if (dactrl & 0x10) else "") or "--"
        p_play = bool(fifoctrl & 0x80) and (fifo_cnt > 0 or p_lvl > 0)
        p_state = "PLAY" if p_play else ("ARM" if (fifoctrl & 0x80) else "STOP")
        if p_play:
            active_sources.append("86PCM")
        self.opna_pcm86_box.setText(
            f"86PCM · {p_state}" if p_state != "STOP" else "86PCM"
        )
        self.opna_pcm86_box.setToolTip(
            f"86PCM · {p_state} · {p_rate} Hz · {p_bits} {p_pan} · FIFO {fifo_cnt}B"
        )
        if p_play:
            eff = max(0.18, (p_lvl / 255.0)) * ((15 - p_vol) / 15.0)
            p_norm = max(0.12, min(1.0, eff))
        else:
            p_norm = 0.0
        self.opna_pcm86_box.setStyleSheet(self._rhythm_box_style(p_norm))
        timers = ", ".join(name for bit, name in ((1, "A"), (2, "B")) if data[2] & bit)
        active_txt = ", ".join(active_sources) if active_sources else "idle"
        self.opna_view.setText(
            f"YM2608 · {self.opna_audio_label} · {'Muted' if muted else '     '}\n"
            f"IRQ12: {'on ' if data[1] else 'off'} · Timers: {(timers or 'off'):<4} · "
            f"Busy: {'yes' if data[3] else 'no '}\n"
            f"Address: {data[4]:02X}h / {data[5]:02X}h · I/O: {count:>10}\n"
            f"Active: {active_txt}"
        )

    def _jump_hex_addr(self):
        txt = self.hex_addr_edit.text().strip()
        if not txt:
            return
        try:
            if ":" in txt:
                seg, off = txt.split(":", 1)
                self._hex_base = ((int(seg, 16) << 4) + int(off, 16)) & 0xFFFFF
            else:
                self._hex_base = int(txt, 16) & 0xFFFFF
        except ValueError:
            return
        self._refresh_hex_dump()

    def _refresh_hex_dump(self):
        if not hasattr(self, "hex_view") or not self.machine:
            return
        buf = (ctypes.c_uint8 * 256)()
        self.lib.pc98_mem_read(self.machine, self._hex_base, buf, 256)
        data = bytes(buf)
        lines = []
        for off in range(0, 256, 16):
            chunk = data[off:off + 16]
            hp = " ".join(f"{b:02X}" for b in chunk)
            ap = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{self._hex_base + off:05X}: {hp:<47} | {ap}")
        self.hex_view.setPlainText("\n".join(lines))

    def _refresh_serial_dump(self):
        if not hasattr(self, "serial_view") or not self.machine:
            return
        ev = (Pc98SerialEvent * 64)()
        for _ in range(16):
            n = self.lib.pc98_serial_dump_read(self.machine, ev, 64)
            if n == 0:
                break
            tx_bytes = [ev[i].byte for i in range(n) if ev[i].is_tx]
            rx_bytes = [ev[i].byte for i in range(n) if not ev[i].is_tx]
            for tag, bs in (("TX", tx_bytes), ("RX", rx_bytes)):
                for off in range(0, len(bs), 16):
                    chunk = bs[off:off + 16]
                    hp = " ".join(f"{b:02X}" for b in chunk)
                    ap = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                    self.serial_view.appendPlainText(f"[{tag}] {hp:<47} | {ap}")
            if n < 64:
                break

    def _send_com1_line(self):
        txt = self.serial_tx_edit.text()
        if not txt or not self.machine:
            return
        data = (txt + "\r").encode("cp932", errors="replace")
        buf = (ctypes.c_uint8 * len(data))(*data)
        self.lib.pc98_com_push(self.machine, buf, len(data))
        self.serial_view.appendPlainText(f"[HOST->COM1] {txt!r} ({len(data)} B)")
        self.serial_tx_edit.clear()

    def _send_com1_eof(self):
        if not self.machine:
            return
        buf = (ctypes.c_uint8 * 1)(0x1A)
        self.lib.pc98_com_push(self.machine, buf, 1)
        self.serial_view.appendPlainText("[HOST->COM1] <EOF 1Ah> (1 B)")

    def _upload_com1_file(self):
        if not self.machine:
            return
        dlg = QtWidgets.QFileDialog(self, "Upload File to COM1 RX", self._last_media_dir)
        dlg.setOption(QtWidgets.QFileDialog.DontUseNativeDialog, True)
        dlg.setFileMode(QtWidgets.QFileDialog.ExistingFile)
        dlg.setFilter(QtCore.QDir.AllDirs | QtCore.QDir.Files)
        dlg.setNameFilters(["BASIC / Text (*.bas *.txt)", "All Files (*)"])
        if dlg.exec() == QtWidgets.QDialog.Accepted and dlg.selectedFiles():
            path = dlg.selectedFiles()[0]
            self._last_media_dir = os.path.dirname(path) or self._last_media_dir
            with open(path, "rb") as fh:
                raw = fh.read()
            if path.lower().endswith((".bas", ".txt")):
                raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            buf = (ctypes.c_uint8 * len(raw))(*raw)
            self.lib.pc98_com_push(self.machine, buf, len(raw))
            self.serial_view.appendPlainText(
                f"[HOST->COM1] Uploaded {os.path.basename(path)} ({len(raw)} bytes)"
            )

    def _refresh_disk_explorer(self):
        if not hasattr(self, "disk_tree"):
            return
        self.disk_tree.clear()
        self._fat_cache.clear()
        for drv, path in (("FDD1", self._fdd1_path), ("FDD2", self._fdd2_path)):
            top = QtWidgets.QTreeWidgetItem([
                f"{drv}: {os.path.basename(path)}" if path else f"{drv}: [Empty]", "", ""
            ])
            self.disk_tree.addTopLevelItem(top)
            if not path:
                continue
            info = fat_reader.parse_fat12_root(path)
            if not info:
                top.addChild(QtWidgets.QTreeWidgetItem(["(Non-FAT12 / Unreadable)", "", ""]))
                continue
            self._fat_cache[drv] = info
            auto_open = None
            for ent in info["entries"]:
                sz = "<DIR>" if ent["is_dir"] else f"{ent['size']} B"
                child = QtWidgets.QTreeWidgetItem([ent["name"], sz, f"{ent['cluster']}"])
                child.setData(0, QtCore.Qt.UserRole, (drv, ent))
                top.addChild(child)
                if auto_open is None and ent["name"] in ("AUTOEXEC.BAT", "FDCONFIG.SYS", "CONFIG.SYS"):
                    auto_open = ent
            top.setExpanded(True)
            if auto_open is not None and drv == "FDD1":
                self._show_fat_entry(drv, auto_open)
        for drv, path, btn in (
            ("FDD1", self._fdd1_path, getattr(self, "btn_fv_fdd1", None)),
            ("FDD2", self._fdd2_path, getattr(self, "btn_fv_fdd2", None)),
        ):
            if btn is None:
                continue
            has_files = drv in self._fat_cache
            btn.setEnabled(has_files)
            btn.setText(f"{drv}: {os.path.basename(path)}" if path else f"{drv}: [Empty]")

    def _fileview_pick_drive(self, drv):
        info = self._fat_cache.get(drv)
        btn = self.btn_fv_fdd1 if drv == "FDD1" else self.btn_fv_fdd2
        if not info:
            return
        menu = QtWidgets.QMenu(self)
        for ent in info["entries"]:
            if ent["is_dir"]:
                continue
            act = menu.addAction(f"{ent['name']}  ({ent['size']} B)")
            act.setData(ent)
        chosen = menu.exec(btn.mapToGlobal(QtCore.QPoint(0, btn.height())))
        if chosen and chosen.data():
            self._show_fat_entry(drv, chosen.data())

    def _render_file_view(self):
        data = self._file_raw_bytes
        if self.btn_fv_hex.isChecked():
            view = data[:65536]
            lines = []
            for off in range(0, len(view), 16):
                chunk = view[off:off + 16]
                hp = " ".join(f"{b:02X}" for b in chunk)
                ap = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                lines.append(f"{off:06X}: {hp:<47} | {ap}")
            if len(data) > len(view):
                lines.append(f"... ({len(data) - len(view)} more bytes)")
            self.file_view.setPlainText("\n".join(lines))
        else:
            try:
                text = data.decode(self._file_encoding, errors="replace")
            except Exception:
                text = data.decode("latin1", errors="replace")
            self.file_view.setPlainText(text)

    def _show_fat_entry(self, drv, ent):
        data = fat_reader.read_fat12_file(self._fat_cache.get(drv), ent)
        self.file_title_lbl.setText(f"{drv}: {ent['name']} ({len(data)} bytes, read-only)")
        self._file_raw_bytes = data
        self._file_encoding = "cp932"
        self._render_file_view()

    def _open_host_file(self):
        dlg = QtWidgets.QFileDialog(self, "Open Host File (Read-Only)", self._last_media_dir)
        dlg.setOption(QtWidgets.QFileDialog.DontUseNativeDialog, True)
        dlg.setFileMode(QtWidgets.QFileDialog.ExistingFile)
        dlg.setFilter(QtCore.QDir.AllDirs | QtCore.QDir.Files)
        if dlg.exec() == QtWidgets.QDialog.Accepted and dlg.selectedFiles():
            path = dlg.selectedFiles()[0]
            self._last_media_dir = os.path.dirname(path) or self._last_media_dir
            with open(path, "rb") as fh:
                data = fh.read(262144)
            self.file_title_lbl.setText(f"HOST: {os.path.basename(path)} ({len(data)} bytes)")
            self._file_raw_bytes = data
            self._file_encoding = "utf-8"
            self._render_file_view()

    def _on_disk_item_open(self, item, _col):
        payload = item.data(0, QtCore.Qt.UserRole)
        if not payload:
            return
        drv, ent = payload
        if ent["is_dir"]:
            return
        self._show_fat_entry(drv, ent)
        self.file_dock.raise_()

    def _refresh_heatmap(self):
        if not hasattr(self, "heatmap_lbl") or not self.machine:
            return
        snapshot = self.frame_worker.take_snapshot() if hasattr(self, "frame_worker") else None
        heat_dirty = snapshot["heat_dirty"] if snapshot else bytes(256)
        for i in range(256):
            if heat_dirty[i]:
                self._heat_levels[i] = 1.0
                self._heat_score[i] = min(1.0, self._heat_score[i] + 0.18)
                self._heat_counts[i] += 1
            else:
                if self._heat_levels[i] > 0.0:
                    self._heat_levels[i] = max(0.0, self._heat_levels[i] - 0.06)
                if self._heat_score[i] > 0.0:
                    self._heat_score[i] = max(0.0, self._heat_score[i] - 0.008)
        w, h = 208, 144
        img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB888)
        img.fill(QtGui.QColor("#11151c"))
        painter = QtGui.QPainter(img)
        cw, ch = w // 16, h // 16
        for i in range(256):
            gx, gy = i % 16, i // 16
            lvl = max(self._heat_levels[i], self._heat_score[i])
            if lvl > 0.02:
                col = QtGui.QColor(int(40 + 215 * lvl), int(30 + 130 * lvl), 20)
            elif 0xA0 <= i <= 0xE7:
                col = QtGui.QColor("#1e2b3c")  # VRAM
            elif i >= 0xE8:
                col = QtGui.QColor("#2c2030")  # ROM
            else:
                col = QtGui.QColor("#1a202c")
            painter.fillRect(gx * cw + 1, gy * ch + 1, cw - 2, ch - 2, col)
            if i == self._heat_sel_cell:
                painter.setPen(QtGui.QColor("#3dc2ff"))
                painter.drawRect(gx * cw, gy * ch, cw - 1, ch - 1)
        painter.end()
        self.heatmap_lbl.setPixmap(QtGui.QPixmap.fromImage(img))

        # Render I/O Map (00h..FFh R/W)
        if hasattr(self, "iomap_lbl"):
            io_rw = snapshot["io_rw"] if snapshot else bytes(256)
            io_values = snapshot["io_values"] if snapshot else bytes(256)
            io_img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB888)
            io_img.fill(QtGui.QColor("#11151c"))
            ip = QtGui.QPainter(io_img)
            now_rel = time.monotonic() - self._io_log_t0
            for i in range(256):
                rw = io_rw[i]
                if rw & 1:
                    self._io_r_levels[i] = 1.0
                    self._io_r_score[i] = min(1.0, self._io_r_score[i] + 0.18)
                    self._io_r_counts[i] += 1
                else:
                    if self._io_r_levels[i] > 0.0:
                        self._io_r_levels[i] = max(0.0, self._io_r_levels[i] - 0.06)
                    if self._io_r_score[i] > 0.0:
                        self._io_r_score[i] = max(0.0, self._io_r_score[i] - 0.008)
                if rw & 2:
                    self._io_w_levels[i] = 1.0
                    self._io_w_score[i] = min(1.0, self._io_w_score[i] + 0.18)
                    self._io_w_counts[i] += 1
                else:
                    if self._io_w_levels[i] > 0.0:
                        self._io_w_levels[i] = max(0.0, self._io_w_levels[i] - 0.06)
                    if self._io_w_score[i] > 0.0:
                        self._io_w_score[i] = max(0.0, self._io_w_score[i] - 0.008)
                if rw:
                    val = int(io_values[i])
                    self._io_last_vals[i] = val
                    if self._io_capturing:
                        self._io_history.append((now_rel, i, int(rw), val))
                        if self._io_cap_mode == "manual" and len(self._io_history) >= self._io_max_entries:
                            self._io_capturing = False
                            self.statusBar().showMessage(
                                f"I/O capture complete ({self._io_max_entries} entries)", 4000
                            )
                rl = max(self._io_r_levels[i], self._io_r_score[i])
                wl = max(self._io_w_levels[i], self._io_w_score[i])
                if rl > 0.02 and wl > 0.02:
                    col = QtGui.QColor(int(60 + 195 * max(rl, wl)), int(60 + 165 * max(rl, wl)), 30)  # Yellow (R+W)
                elif wl > 0.02:
                    col = QtGui.QColor(int(40 + 215 * wl), int(30 + 130 * wl), 20)  # Orange (W)
                elif rl > 0.02:
                    col = QtGui.QColor(25, int(60 + 175 * rl), int(40 + 80 * rl))  # Green (R)
                else:
                    col = QtGui.QColor("#1a202c")
                gx, gy = i % 16, i // 16
                ip.fillRect(gx * cw + 1, gy * ch + 1, cw - 2, ch - 2, col)
            ip.end()
            self.iomap_lbl.setPixmap(QtGui.QPixmap.fromImage(io_img))

    def _set_io_cap_mode(self, mode):
        self._io_cap_mode = mode
        if mode == "boot":
            self._io_capturing = True
            self.statusBar().showMessage(
                f"I/O history: Ring buffer from boot (max {self._io_max_entries:,})", 3000
            )
        else:
            self._io_capturing = False
            self.statusBar().showMessage(
                f"I/O history: Manual capture (use Start Capture Now, max {self._io_max_entries:,})", 4000
            )

    def _set_io_max_entries(self, limit):
        self._io_max_entries = limit
        self._io_history = collections.deque(self._io_history, maxlen=limit)
        self.statusBar().showMessage(f"I/O history max entries set to {limit:,}", 3000)

    def _start_io_capture(self):
        self._io_history.clear()
        self._io_log_t0 = time.monotonic()
        self._io_capturing = True
        self.statusBar().showMessage(
            f"I/O capture started ({self._io_cap_mode}, max {self._io_max_entries:,})", 3000
        )

    def _clear_io_history(self):
        self._io_r_levels = [0.0] * 256
        self._io_w_levels = [0.0] * 256
        self._io_r_score = [0.0] * 256
        self._io_w_score = [0.0] * 256
        self._io_r_counts = [0] * 256
        self._io_w_counts = [0] * 256
        self._io_history.clear()
        self._io_log_t0 = time.monotonic()
        self._io_capturing = (self._io_cap_mode == "boot")
        self._refresh_heatmap()

    def _save_io_history(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save I/O R/W History", "pc98_io_history.csv", "CSV Files (*.csv);;All Files (*)"
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["section", "port", "reads_or_op", "writes_or_val", "last_val_or_time_s"])
            for port in range(256):
                rc, wc = self._io_r_counts[port], self._io_w_counts[port]
                if rc or wc:
                    w.writerow(["summary", f"0x{port:02X}", rc, wc, f"0x{self._io_last_vals[port]:02X}"])
            for t_rel, port, rw, val in self._io_history:
                op = "RW" if (rw & 3) == 3 else ("W" if (rw & 2) else "R")
                w.writerow(["event", f"0x{port:02X}", op, f"0x{val:02X}", f"{t_rel:.3f}"])
        self.statusBar().showMessage(f"Saved I/O history to {path}", 4000)

    def _on_iomap_hover(self, event):
        pos = event.position()
        gx = max(0, min(15, int(pos.x()) // 13))
        gy = max(0, min(15, int(pos.y()) // 9))
        port = gy * 16 + gx
        desc = PC98_IO_PORT_NAMES.get(port, "Reserved / Other")
        tip = (
            f"Port 0x{port:02X}: {desc}\n"
            f"last=0x{self._io_last_vals[port]:02X} | R:{self._io_r_counts[port]} W:{self._io_w_counts[port]}"
        )
        self.iomap_lbl.setToolTip(tip)
        QtWidgets.QToolTip.showText(event.globalPosition().toPoint(), tip, self.iomap_lbl)

    def eventFilter(self, obj, event):
        etype = event.type()
        mb = self.menuBar()
        is_alt = (
            etype in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease)
            and (event.key() in (QtCore.Qt.Key_Alt, QtCore.Qt.Key_AltGr) or self._is_alt_meta(event))
        )
        is_tab = (
            etype == QtCore.QEvent.ShortcutOverride
            and event.key() in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab)
            and not (event.modifiers() & QtCore.Qt.AltModifier)
            and not isinstance(
                self.focusWidget(),
                (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit),
            )
        )
        if obj in (self, mb) and etype == QtCore.QEvent.ShortcutOverride and (is_alt or is_tab):
            event.accept()
            return True
        if obj is mb and etype in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            if is_alt:
                if not event.isAutoRepeat():
                    self._handle_host_key(event, int(etype == QtCore.QEvent.KeyRelease))
                if mb.activeAction() is None or not (mb.activeAction().menu() and mb.activeAction().menu().isVisible()):
                    mb.setActiveAction(None)
                    self.setFocus(QtCore.Qt.OtherFocusReason)
                return True
            active = mb.activeAction()
            menu_open = bool(active and active.menu() and active.menu().isVisible())
            if not menu_open:
                mb.setActiveAction(None)
                self.setFocus(QtCore.Qt.OtherFocusReason)
                if not event.isAutoRepeat() and self._handle_host_key(
                    event, int(etype == QtCore.QEvent.KeyRelease)
                ):
                    return True
        for view in (getattr(self, "heatmap_hex_view", None), getattr(self, "hex_view", None)):
            if view is not None and obj is view.viewport():
                if etype == QtCore.QEvent.MouseMove:
                    self._show_hex_hover_tooltip(view, event)
                elif etype == QtCore.QEvent.Leave:
                    QtWidgets.QToolTip.hideText()
                break
        return super().eventFilter(obj, event)

    def _show_hex_hover_tooltip(self, view, event):
        cur = view.cursorForPosition(event.position().toPoint())
        line_text = cur.block().text()
        if len(line_text) < 55 or line_text[5:7] != ": ":
            QtWidgets.QToolTip.hideText()
            return
        try:
            line_addr = int(line_text[:5], 16)
        except ValueError:
            QtWidgets.QToolTip.hideText()
            return
        col = cur.positionInBlock()
        tip = None
        if 0 <= col <= 5:
            tip = f"0x{line_addr:05X} - 0x{line_addr + 0xF:05X}"
        elif 7 <= col <= 54:
            j = min(15, (col - 7) // 3)
            addr = line_addr + j
            val_hex = line_text[7 + j * 3 : 9 + j * 3].strip()
            tip = f"0x{addr:05X} ({addr:05X}h): 0x{val_hex}"
        elif 57 <= col <= 73:
            j = min(15, col - 57)
            addr = line_addr + j
            val_hex = line_text[7 + j * 3 : 9 + j * 3].strip()
            tip = f"0x{addr:05X} ({addr:05X}h): 0x{val_hex}"
        if tip and view is getattr(self, "heatmap_hex_view", None) and col >= 7:
            off_in_cell = addr - (self._heat_sel_cell * 0x1000)
            if 0 <= off_in_cell < 4096:
                tip += f" | Writes: {self._heat_byte_counts[off_in_cell]}"
        if tip:
            QtWidgets.QToolTip.showText(event.globalPosition().toPoint(), tip, view.viewport())
        else:
            QtWidgets.QToolTip.hideText()

    def _on_heatmap_hover(self, event):
        pos = event.position()
        gx = max(0, min(15, int(pos.x()) // 13))
        gy = max(0, min(15, int(pos.y()) // 9))
        idx = gy * 16 + gx
        base = idx * 0x1000
        region = "VRAM" if (0xA0 <= idx <= 0xE7) else ("ROM" if idx >= 0xE8 else "RAM")
        tip = f"0x{base:05X} - 0x{base + 0xFFF:05X} ({region}) | Writes: {self._heat_counts[idx]}"
        self.heatmap_lbl.setToolTip(tip)
        QtWidgets.QToolTip.showText(event.globalPosition().toPoint(), tip, self.heatmap_lbl)

    def _on_heatmap_click(self, event):
        pos = event.position()
        gx = max(0, min(15, int(pos.x()) // 13))
        gy = max(0, min(15, int(pos.y()) // 9))
        self._heat_sel_cell = gy * 16 + gx
        self._heat_hex_off = 0
        self._heat_hex_prev = None
        self._heat_hex_row_tiers = {}
        self._heat_byte_counts = [0] * 4096
        self._heat_byte_heat = [0.0] * 4096
        self._refresh_heatmap()
        self._refresh_heatmap_hex()

    def _step_heatmap_hex(self, delta):
        self._heat_hex_off = (self._heat_hex_off + delta) & 0xF00
        self._heat_hex_prev = None
        self._refresh_heatmap_hex()

    def _set_heatmap_hex_visible(self, visible):
        visible = bool(visible)
        if hasattr(self, "heatmap_hex_view"):
            self.heatmap_hex_view.setVisible(visible)
        if hasattr(self, "_btn_heatmap_hprev"):
            self._btn_heatmap_hprev.setVisible(visible)
        if hasattr(self, "_btn_heatmap_hnext"):
            self._btn_heatmap_hnext.setVisible(visible)
        if hasattr(self, "btn_heatmap_hex_toggle"):
            with QtCore.QSignalBlocker(self.btn_heatmap_hex_toggle):
                self.btn_heatmap_hex_toggle.setChecked(visible)
            self.btn_heatmap_hex_toggle.setText("HEX ▾" if visible else "HEX ▸")
        if visible:
            self._heat_hex_prev = None
            self._refresh_heatmap_hex()

    def _refresh_heatmap_hex(self):
        if not hasattr(self, "heatmap_hex_view") or not self.machine:
            return
        if self.heatmap_hex_view.isHidden():
            return
        base = self._heat_sel_cell * 0x1000
        self.heatmap_sel_lbl.setText(f"Cell: {base:05X}h-{base + 0xFFF:05X}h (4 KiB)")
        buf = (ctypes.c_uint8 * 4096)()
        with self.lib.lock:
            self.lib.pc98_mem_read(self.machine, base, buf, 4096)
        data = bytes(buf)
        prev = self._heat_hex_prev
        doc = self.heatmap_hex_view.document()

        def _fmt_row(off):
            chunk = data[off:off + 16]
            hp = " ".join(f"{b:02X}" for b in chunk)
            ap = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            return f"{base + off:05X}: {hp} | {ap}"

        if prev is None or doc.blockCount() != 256:
            lines = [_fmt_row(off) for off in range(0, 4096, 16)]
            self.heatmap_hex_view.setPlainText("\n".join(lines))
            self._heat_hex_prev = data
            self._heat_hex_row_tiers = {}
            return

        row_tiers = self._heat_hex_row_tiers
        dirty_rows = []
        for r in range(256):
            off = r * 16
            row_changed = data[off:off + 16] != prev[off:off + 16]
            if not row_changed and r not in row_tiers:
                continue
            new_t = []
            for j in range(16):
                b_changed = data[off + j] != prev[off + j]
                if b_changed:
                    self._heat_byte_counts[off + j] += 1
                    self._heat_byte_heat[off + j] = min(1.0, self._heat_byte_heat[off + j] + 0.28)
                    new_t.append(4)
                else:
                    h = max(0.0, self._heat_byte_heat[off + j] - 0.06)
                    self._heat_byte_heat[off + j] = h
                    if h >= 0.70:
                        new_t.append(3)
                    elif h >= 0.35:
                        new_t.append(2)
                    elif h > 0.02:
                        new_t.append(1)
                    else:
                        new_t.append(0)
            new_tup = tuple(new_t)
            if row_changed or new_tup != row_tiers.get(r):
                dirty_rows.append((r, row_changed, new_tup))
            if any(new_tup):
                row_tiers[r] = new_tup
            else:
                row_tiers.pop(r, None)

        if not dirty_rows:
            self._heat_hex_prev = data
            return

        fmt_norm = QtGui.QTextCharFormat()
        fmt_norm.setForeground(QtGui.QColor("#dbe2ea"))
        fmt_norm.setFontWeight(QtGui.QFont.Normal)
        fmt_flash = QtGui.QTextCharFormat()
        fmt_flash.setForeground(QtGui.QColor("#ffbe55"))
        fmt_flash.setFontWeight(QtGui.QFont.Bold)
        fmt_low = QtGui.QTextCharFormat()
        fmt_low.setForeground(QtGui.QColor("#c8b25a"))
        fmt_mid = QtGui.QTextCharFormat()
        fmt_mid.setForeground(QtGui.QColor("#e5984b"))
        fmt_hot = QtGui.QTextCharFormat()
        fmt_hot.setForeground(QtGui.QColor("#ff6b6b"))
        tier_fmts = (None, fmt_low, fmt_mid, fmt_hot, fmt_flash)

        edit_cur = QtGui.QTextCursor(doc)
        edit_cur.beginEditBlock()
        for r, row_changed, tiers in dirty_rows:
            off = r * 16
            blk = doc.findBlockByNumber(r)
            if not blk.isValid():
                continue
            p0 = blk.position()
            edit_cur.setPosition(p0)
            edit_cur.setPosition(p0 + len(blk.text()), QtGui.QTextCursor.KeepAnchor)
            edit_cur.setCharFormat(fmt_norm)
            if row_changed:
                edit_cur.insertText(_fmt_row(off), fmt_norm)
            for j, t in enumerate(tiers):
                fmt = tier_fmts[t]
                if fmt is None:
                    continue
                edit_cur.setPosition(p0 + 7 + j * 3)
                edit_cur.setPosition(p0 + 9 + j * 3, QtGui.QTextCursor.KeepAnchor)
                edit_cur.setCharFormat(fmt)
                edit_cur.setPosition(p0 + 57 + j)
                edit_cur.setPosition(p0 + 58 + j, QtGui.QTextCursor.KeepAnchor)
                edit_cur.setCharFormat(fmt)
        edit_cur.endEditBlock()
        self._heat_hex_prev = data

    def _eject_drive(self, drive_id, btn, prefix):
        if drive_id in (1, 2) and not self._maybe_save_dirty_fdd(
                "ejecting the floppy", drive_id):
            return
        if self.lib.pc98_swap_media(self.machine, drive_id, None) == 0:
            if drive_id == 1:
                self._fdd1_path = None
                if getattr(self, "_boot_drive", None) == "fdd1":
                    self._boot_drive = None
                    self._apply_boot_drive_request()
            elif drive_id == 2:
                self._fdd2_path = None
            if drive_id in (1, 2):
                self._update_fdd_btn_labels()
            else:
                btn.setText(f"{prefix}: [Empty]")

    def _toggle_bp_item(self, item):
        phys = item.data(QtCore.Qt.UserRole)
        if phys is None:
            return
        if phys in self._exec_bps:
            self.lib.pc98_bp_remove(self.machine, phys)
            self._exec_bps.discard(phys)
        else:
            self.lib.pc98_bp_add(self.machine, phys)
            self._exec_bps.add(phys)
        self._refresh_debugger()

    def _add_exec_bp_input(self):
        txt = self.bp_edit.text().strip()
        if not txt:
            return
        try:
            phys = int(txt, 16) if txt.lower().startswith("0x") else int(txt, 16)
        except ValueError:
            return
        self.lib.pc98_bp_add(self.machine, phys)
        self._exec_bps.add(phys)
        self._refresh_debugger()

    def _add_io_bp_input(self):
        txt = self.bp_edit.text().strip()
        if not txt:
            return
        try:
            port = int(txt, 16) if txt.lower().startswith("0x") else int(txt, 16)
        except ValueError:
            return
        self.lib.pc98_io_bp_add(self.machine, port, port, 3, 0, 0)
        self.bp_status_lbl.setText(f"Added IO BP: 0x{port:04X}")

    def _clear_all_bps(self):
        self.lib.pc98_bp_clear(self.machine)
        self.lib.pc98_io_bp_clear(self.machine)
        self._exec_bps.clear()
        self._refresh_debugger()

    def _refresh_debugger(self):
        if not hasattr(self, "regs_lbl") or not self.machine:
            return
        regs = Pc98Regs()
        self.lib.pc98_get_regs(self.machine, ctypes.byref(regs))
        self.regs_lbl.setText(
            f"AX:{regs.ax:04X}  BX:{regs.bx:04X}  CX:{regs.cx:04X}  DX:{regs.dx:04X}\n"
            f"SI:{regs.si:04X}  DI:{regs.di:04X}  BP:{regs.bp:04X}  SP:{regs.sp:04X}\n"
            f"CS:{regs.cs:04X}  DS:{regs.ds:04X}  ES:{regs.es:04X}  SS:{regs.ss:04X}\n"
            f"IP:{regs.ip:04X}  FLAGS:{regs.flags:04X}"
        )
        phys = ((regs.cs << 4) + regs.ip) & 0xFFFFF
        pre_bytes = min(32, regs.ip)
        pre_lines = []
        if pre_bytes > 0:
            pbuf = (ctypes.c_uint8 * pre_bytes)()
            self.lib.pc98_mem_read(self.machine, phys - pre_bytes, pbuf, pre_bytes)
            md_pre = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
            for insn in md_pre.disasm(bytes(pbuf), regs.ip - pre_bytes):
                if insn.address < regs.ip:
                    pre_lines.append(insn)
            pre_lines = pre_lines[-6:]

        buf = (ctypes.c_uint8 * 72)()
        self.lib.pc98_mem_read(self.machine, phys, buf, len(buf))
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
        post_lines = []
        for insn in md.disasm(bytes(buf), regs.ip):
            post_lines.append(insn)
            if len(post_lines) >= 12:
                break

        self.disasm_list.clear()
        cur_row = -1
        for insn in pre_lines + post_lines:
            iphys = ((regs.cs << 4) + insn.address) & 0xFFFFF
            bp_mark = "●" if iphys in self._exec_bps else " "
            cur_mark = ">" if insn.address == regs.ip else " "
            line = f"{bp_mark}{cur_mark} {regs.cs:04X}:{insn.address:04X}  {insn.bytes.hex():<12} {insn.mnemonic} {insn.op_str}".rstrip()
            item = QtWidgets.QListWidgetItem(line)
            item.setData(QtCore.Qt.UserRole, iphys)
            if insn.address == regs.ip:
                item.setBackground(QtGui.QColor("#233b5c"))
                cur_row = self.disasm_list.count()
            self.disasm_list.addItem(item)
        if cur_row >= 0:
            self.disasm_list.setCurrentRow(cur_row)
            self.disasm_list.scrollToItem(
                self.disasm_list.item(cur_row), QtWidgets.QAbstractItemView.PositionAtCenter
            )
        stop = Pc98StopInfo()
        self.lib.pc98_last_stop_reason(self.machine, ctypes.byref(stop))
        if stop.reason == 7:
            self.bp_status_lbl.setText(f"STOP: {unicorn.UcError(stop.value)} @ 0x{stop.phys_addr:05X}")
        elif stop.reason == 8:
            self.bp_status_lbl.setText(f"STOP: Disk error 0x{stop.value:X}")
        elif stop.reason == 2:
            self.bp_status_lbl.setText(f"STOP: EXEC BP @ 0x{stop.phys_addr:05X}")
        elif stop.reason == 3:
            rw = "OUT" if stop.is_out else "IN"
            self.bp_status_lbl.setText(f"STOP: IO BP {rw} 0x{stop.port:04X} val=0x{stop.value:04X}")
        elif self._exec_bps:
            bps = ", ".join(f"0x{a:05X}" for a in sorted(self._exec_bps)[:4])
            self.bp_status_lbl.setText(f"BP: {bps}")
        else:
            self.bp_status_lbl.setText("Double-click disassembly line to toggle BP")

    def _update_lamps(self):
        snapshot = self.frame_worker.take_snapshot() if hasattr(self, "frame_worker") else None
        if snapshot is None:
            return
        cur = Pc98AccessCounters()
        for (name, _), value in zip(Pc98AccessCounters._fields_, snapshot["counters"]):
            setattr(cur, name, value)
        for k, lamp in self.lamps.items():
            lamp.decay()
        if cur.fdd1 != self.prev_counters.fdd1:
            self.lamps["fdd1"].pulse()
        if cur.fdd2 != self.prev_counters.fdd2:
            self.lamps["fdd2"].pulse()
        if cur.hdd != self.prev_counters.hdd:
            self.lamps["hdd"].pulse()
        if cur.cmt != self.prev_counters.cmt:
            self.lamps["cmt"].pulse()
        if cur.com_tx != self.prev_counters.com_tx or cur.com_rx != self.prev_counters.com_rx:
            self.lamps["com"].pulse()
        if cur.fm_opna != self.prev_counters.fm_opna:
            self.lamps["fm_opna"].pulse()
        if cur.kbd != self.prev_counters.kbd:
            self.lamps["kbd"].pulse()
        self.prev_counters = cur
        if self._kbd_led_btns and self.machine:
            key_flags = snapshot["key_flags"]
            for name, mask in (("SHIFT", 0x01), ("GRPH", 0x08),
                               ("KANA", 0x04), ("CAPS", 0x02), ("CTRL", 0x10)):
                on = bool(key_flags & mask) or self._kbd_led_btns[name].isChecked()
                btn = self._kbd_led_btns.get(name)
                if btn:
                    if on:
                        btn.setStyleSheet(
                            "QPushButton { font-size: 11px; padding: 3px 6px; min-width: 28px; "
                            "background-color: #1f4d2e; border: 1px solid #38d96c; color: #7bed9f; }"
                        )
                    else:
                        btn.setStyleSheet(
                            "QPushButton { font-size: 11px; padding: 3px 6px; min-width: 28px; }"
                        )
            ins_btn = self._kbd_led_btns.get("INS")
            if ins_btn is not None:
                if snapshot["ins_state"] & 0x01:
                    ins_btn.setStyleSheet(
                        "QPushButton { font-size: 11px; padding: 3px 6px; min-width: 28px; "
                        "background-color: #1f4d2e; border: 1px solid #38d96c; color: #7bed9f; }"
                    )
                else:
                    ins_btn.setStyleSheet(
                        "QPushButton { font-size: 11px; padding: 3px 6px; min-width: 28px; }"
                    )

    def _refresh_screen(self):
        frame = self.frame_worker.take_frame() if hasattr(self, "frame_worker") else None
        if frame is not None:
            self.screen_lbl.set_frame(frame)
            self.frame_count += 1

    def _update_status(self):
        now = time.monotonic()
        if now - self.last_fps_t >= 1.0:
            self.fps = self.frame_count / (now - self.last_fps_t)
            self.frame_count = 0
            self.last_fps_t = now
        snapshot = self.frame_worker.take_snapshot() if hasattr(self, "frame_worker") else None
        regs = Pc98Regs()
        if snapshot:
            for (name, _), value in zip(Pc98Regs._fields_, snapshot["regs"]):
                setattr(regs, name, value)
        self._refresh_gdc_view()
        state = "RUNNING" if self.running else "PAUSED"
        self.lbl_status.setText(
            f"{state} | CS:IP {regs.cs:04X}:{regs.ip:04X} | {self.fps:.1f} FPS"
        )
        if hasattr(self, "crt_mode_lbl"):
            crt = Pc98CrtInfo()
            if snapshot:
                for (name, _), value in zip(Pc98CrtInfo._fields_, snapshot["crt"]):
                    setattr(crt, name, value)
            rep = snapshot["rep"] if snapshot else 0
            leds = snapshot["leds"] if snapshot else 0
            cols = "40x25" if (crt.mode_68 & 0x08) else "80x25"
            atrsel = "GraphAttr" if (crt.mode_68 & 0x01) else "VertAttr"
            kcg = "Code" if (crt.mode_68 & 0x20) else "Dot"
            gfx_col = "Analog16" if (crt.mode_6a & 0x01) else "Digital8"
            res = "200L" if crt.is_200 else "400L"
            grcg = "On" if (crt.grcg_mode & 0x80) else "Off"
            self.crt_mode_lbl.setText(
                f"TXT: {cols} {atrsel} KCG:{kcg} (68h={crt.mode_68:02X}) | "
                f"GFX: {gfx_col} {res} D{crt.disp_bank}/W{crt.draw_bank} GRCG:{grcg} | "
                f"WA: 053C={crt.wa_crt_mode:02X} 054C={crt.wa_prxcrt:02X} | "
                f"KBD: Rep={rep:02X} LED={leds:02X}"
            )

    def _restore_saved_media_path(self, key):
        saved = str(self._settings.value(f"media/{key}", "", type=str) or "")
        if saved and os.path.isfile(saved) and not archive_mount.is_archive(saved):
            return saved
        return None

    def _is_temp_archive_path(self, drive_id, path):
        if not path:
            return False
        tmp_dir = self._archive_session._drive_dirs.get(drive_id)
        if not tmp_dir:
            return False
        tmp_real = os.path.realpath(tmp_dir)
        path_real = os.path.realpath(path)
        return path_real == tmp_real or path_real.startswith(tmp_real + os.sep)

    def _save_ui_settings(self):
        s = self._settings
        s.setValue("dock_state", self.saveState())
        s.setValue("mouse/sensitivity", self.screen_lbl.mouse_sensitivity)
        s.setValue("mouse/y_scale", self.screen_lbl.mouse_y_scale)
        for dock in self._all_docks():
            s.setValue(f"dock/visible/{dock.objectName()}", not dock.isHidden())
        s.setValue(f"dock/visible/{self.keys_dock.objectName()}", not self.keys_dock.isHidden())
        if getattr(self, "_saved_side_panel_docks", None):
            s.setValue("view/side_panel_saved", ",".join(self._saved_side_panel_docks))
        else:
            s.remove("view/side_panel_saved")
        s.setValue("view/scanlines_200", self.scanlines_200)
        s.setValue("view/heatmap_hex_visible", self.btn_heatmap_hex_toggle.isChecked())
        s.setValue("view/display_filter", self.display_filter)
        s.setValue("view/crt_scanlines", self.crt_scanlines)
        s.setValue("view/pixel_1to1", self.pixel_1to1)
        s.setValue("view/layer_mode", self.layer_mode)
        s.setValue("opna/volume", self.opna_volume.value())
        s.setValue("opna/fm_volume", self.opna_fm_volume.value())
        s.setValue("opna/ssg_volume", self.opna_ssg_volume.value())
        s.setValue("opna/mute", self.opna_mute.isChecked())
        s.setValue("opna/buffer_ms", self.opna_buffer_ms)
        s.setValue("hardware/machine_model", getattr(self, "machine_model", 2))
        s.setValue(
            "hardware/dipsw",
            ",".join(f"{v:02x}" for v in getattr(self, "dipsw", _DEFAULT_DIPSW)))
        if (getattr(self, "dipsw", _DEFAULT_DIPSW)[1] & 0x10) == 0:
            cur_memsw = self._read_memsw_from_machine() or getattr(self, "memsw", None)
            if cur_memsw is not None:
                self.memsw = cur_memsw
                s.setValue("hardware/memsw", ",".join(f"{v:02x}" for v in cur_memsw))
        else:
            s.remove("hardware/memsw")
        s.setValue("hardware/cpu_ips_limit", getattr(self, "cpu_ips_limit", 0))
        s.setValue("fdd/auto_save", getattr(self, "fdd_auto_save", True))
        s.setValue("fdd/latency", getattr(self, "fdd_latency", False))
        if self._last_media_dir:
            s.setValue("media/last_dir", self._last_media_dir)
        for drive_id, key, path in (
            (1, "fdd1", self._fdd1_path),
            (2, "fdd2", self._fdd2_path),
            (3, "hdd1", self._hdd1_path),
            (4, "hdd2", self._hdd2_path),
        ):
            if path and not self._is_temp_archive_path(drive_id, path):
                s.setValue(f"media/{key}", path)
            else:
                s.remove(f"media/{key}")
        boot_drive = getattr(self, "_boot_drive", None)
        if boot_drive in ("fdd1", "hdd1"):
            s.setValue("media/boot_drive", boot_drive)
        else:
            s.remove("media/boot_drive")
        s.sync()

    def _restore_ui_settings(self):
        s = self._settings
        dock_state = s.value("dock_state")
        try:
            msens = float(s.value("mouse/sensitivity", 1.0))
        except (TypeError, ValueError):
            msens = 1.0
        try:
            myscale = float(s.value("mouse/y_scale", 1.0))
        except (TypeError, ValueError):
            myscale = 1.0
        self.screen_lbl.mouse_sensitivity = max(0.1, min(4.0, msens))
        self.screen_lbl.mouse_y_scale = max(0.25, min(4.0, myscale))
        if hasattr(self, "_mouse_sens_actions"):
            act = self._mouse_sens_actions.get(self.screen_lbl.mouse_sensitivity)
            if act is not None:
                act.setChecked(True)
        if hasattr(self, "_mouse_yscale_actions"):
            act = self._mouse_yscale_actions.get(self.screen_lbl.mouse_y_scale)
            if act is not None:
                act.setChecked(True)
        if isinstance(dock_state, QtCore.QByteArray) and not dock_state.isEmpty():
            self.restoreState(dock_state)
        else:
            QtCore.QTimer.singleShot(0, lambda: self.heatmap_dock.raise_())
        for dock in self._all_docks():
            vis = s.value(f"dock/visible/{dock.objectName()}", None)
            if vis is not None:
                shown = vis.lower() in ("true", "1", "yes") if isinstance(vis, str) else bool(vis)
                dock.setVisible(shown)
        keys_vis = s.value(f"dock/visible/{self.keys_dock.objectName()}", None)
        if keys_vis is not None:
            shown = keys_vis.lower() in ("true", "1", "yes") if isinstance(keys_vis, str) else bool(keys_vis)
            self.keys_dock.setVisible(shown)
        saved_raw = str(s.value("view/side_panel_saved", "", type=str))
        self._saved_side_panel_docks = [x for x in saved_raw.split(",") if x] or None
        self._sync_side_panel_toggle()
        self._schedule_dock_tab_close_buttons()
        self._act_scanlines.setChecked(bool(s.value("view/scanlines_200", False, type=bool)))
        self._set_heatmap_hex_visible(bool(s.value("view/heatmap_hex_visible", True, type=bool)))
        filt = str(s.value("view/display_filter", "auto", type=str))
        if filt in self._display_filter_actions:
            self._display_filter_actions[filt].setChecked(True)
            self._set_display_filter(filt)
        self._act_crt_scanlines.setChecked(bool(s.value("view/crt_scanlines", False, type=bool)))
        self.btn_1to1.setChecked(bool(s.value("view/pixel_1to1", True, type=bool)))
        layer = int(s.value("view/layer_mode", 0, type=int))
        if 0 <= layer < self.layer_tabs.count():
            self.layer_tabs.setCurrentIndex(layer)
        self.opna_volume.setValue(max(0, min(600, int(s.value("opna/volume", 400, type=int)))))
        self.opna_fm_volume.setValue(max(0, min(150, int(s.value("opna/fm_volume", 100, type=int)))))
        self.opna_ssg_volume.setValue(max(0, min(150, int(s.value("opna/ssg_volume", 100, type=int)))))
        self.opna_mute.setChecked(bool(s.value("opna/mute", False, type=bool)))
        self._set_opna_buffer_ms(int(s.value("opna/buffer_ms", 80, type=int)))
        mm = int(s.value("hardware/machine_model", 2, type=int))
        self._set_machine_model(mm, reboot=False)
        dipsw_raw = s.value("hardware/dipsw", "")
        if dipsw_raw:
            self._set_dipsw(dipsw_raw, reboot=False)
        ips = s.value("hardware/cpu_ips_limit", None)
        if ips is not None:
            self._set_cpu_ips_limit(int(ips))
        self._set_fdd_auto_save(bool(s.value("fdd/auto_save", True, type=bool)))
        self._set_fdd_latency(bool(s.value("fdd/latency", False, type=bool)))

    def closeEvent(self, event):
        if not self._maybe_save_dirty_fdd("closing"):
            event.ignore()
            return
        if getattr(self, "_debugger", None):
            self._debugger.cleanup()
        self._save_ui_settings()
        self._cancel_paste()
        self.timer.stop()
        self._shutdown_opna_audio()
        if getattr(self, "_midi_out", None) is not None:
            self._midi_out.close()
        self.frame_worker.stop()
        self.frame_worker.join(timeout=2.0)
        if self.mcp_srv:
            self.mcp_srv.shutdown()
            self.mcp_srv.server_close()
            self.mcp_srv = None
        with self.lib.lock:
            if self.machine:
                self.lib.set_machine(None)
                self.lib.pc98_destroy(self.machine)
                self.machine = None
        self._archive_session.cleanup_all()
        super().closeEvent(event)

    def _destroy_machine_async(self, machine):
        destroy_fn = getattr(self.lib, "pc98_destroy", None)
        if not destroy_fn:
            return
        th = threading.Thread(
            target=lambda: destroy_fn(machine),
            name="pc98-machine-destroy",
            daemon=True,
        )
        th.start()

    def _get_mcp_opna_state(self):
        opna = (ctypes.c_uint8 * 24)()
        ssg = (ctypes.c_uint8 * 14)()
        adpcm = (ctypes.c_uint8 * 8)()
        rhythm = (ctypes.c_uint8 * 8)()
        pcm86 = (ctypes.c_uint8 * 8)()
        cnt = Pc98AccessCounters()
        self.lib.pc98_get_opna_debug(self.machine, opna)
        self.lib.pc98_get_opna_ssg_debug(self.machine, ssg)
        self.lib.pc98_get_opna_adpcm_debug(self.machine, adpcm)
        self.lib.pc98_get_opna_rhythm_debug(self.machine, rhythm)
        self.lib.pc98_get_opna_pcm86_debug(self.machine, pcm86)
        self.lib.pc98_get_access_counters(self.machine, ctypes.byref(cnt))
        fm = []
        fm_on = False
        for i in range(6):
            key, lo, hi = int(opna[6 + i * 3]), int(opna[7 + i * 3]), int(opna[8 + i * 3])
            fnum = lo | ((hi & 7) << 8)
            block = (hi >> 3) & 7
            on = bool(key and fnum)
            fm_on = fm_on or on
            fm.append({"ch": i + 1, "key_on": key, "fnum": fnum, "block": block, "active": on})
        ssg_ch = []
        ssg_tone_on = False
        ssg_noise_on = False
        for i, ch_name in enumerate(("A", "B", "C")):
            tone = not bool(ssg[7] & (1 << i))
            noise = not bool(ssg[7] & (8 << i))
            period = int(ssg[2 * i]) | ((int(ssg[2 * i + 1]) & 15) << 8)
            level = int(ssg[8 + i])
            vol = level & 0x1F
            if tone and vol:
                ssg_tone_on = True
            if noise and vol:
                ssg_noise_on = True
            ssg_ch.append({"ch": ch_name, "tone": tone, "noise": noise, "period": period, "level": level})
        adpcm_on = bool(adpcm[0] & 0x80)
        rhythm_mask = int(rhythm[0]) & 0x3F
        fifo_cnt = int(pcm86[4]) | (int(pcm86[5]) << 8)
        pcm86_on = bool(pcm86[0] & 0x80) and (fifo_cnt > 0 or int(pcm86[6]) > 0)
        active = []
        if fm_on:
            active.append("FM")
        if ssg_tone_on:
            active.append("SSG")
        if ssg_noise_on:
            active.append("Noise")
        if adpcm_on:
            active.append("ADPCM")
        if rhythm_mask:
            active.append("Rhythm")
        if pcm86_on:
            active.append("86PCM")
        return {
            "enabled": bool(opna[0]),
            "irq12": bool(opna[1]),
            "timers": [n for bit, n in ((1, "A"), (2, "B")) if opna[2] & bit],
            "busy": bool(opna[3]),
            "address": [int(opna[4]), int(opna[5])],
            "io_count": int(cnt.fm_opna),
            "active": active,
            "fm": fm,
            "ssg": ssg_ch,
            "adpcm": {"playing": adpcm_on, "ctrl1": int(adpcm[0]), "ctrl2": int(adpcm[1]), "level": int(adpcm[4])},
            "rhythm": {"mask": rhythm_mask, "tl": int(rhythm[1]) & 0x3F},
            "pcm86": {"playing": pcm86_on, "armed": bool(pcm86[0] & 0x80), "fifo": fifo_cnt, "level": int(pcm86[6])},
        }

    def _get_mcp_settings(self):
        return {
            "cpu_ips_limit": int(getattr(self, "cpu_ips_limit", 0)),
            "turbo": int(getattr(self, "cpu_ips_limit", 0)) == 0,
            "machine_model": int(getattr(self, "machine_model", 2)),
            "gdc_clock_override": int(getattr(self, "gdc_clock_override", -1)),
            "opna_buffer_ms": int(getattr(self, "opna_buffer_ms", 80)),
            "fdd_latency": bool(getattr(self, "fdd_latency", False)),
            "fdd_auto_save": bool(getattr(self, "fdd_auto_save", True)),
            "boot_drive": getattr(self, "_boot_drive", None) or "auto",
            "dipsw": [int(v) & 0xFF for v in getattr(self, "dipsw", _DEFAULT_DIPSW)],
            "fdd1": self._fdd1_path,
            "fdd2": self._fdd2_path,
            "hdd1": self._hdd1_path,
            "hdd2": self._hdd2_path,
        }

    def mcp_call_tool(self, name, args):
        if QtCore.QThread.currentThread() == self.thread():
            self._pulse_mcp_lamp()
        else:
            QtCore.QMetaObject.invokeMethod(
                self, "_pulse_mcp_lamp", QtCore.Qt.QueuedConnection)
        if name.startswith("pc98_") and name[5:] in pc98_debug.SPECS:
            if not getattr(self, "_debugger", None):
                self._debugger = pc98_debug.Debugger(
                    self, PC98_IO_PORT_NAMES, Pc98Regs, Pc98StopInfo)
            return self._debugger.call(name[5:], args)

        if name == "pc98_get_midi_state":
            return self._get_midi_state_dict()

        if name == "pc98_get_opna_state":
            return self._get_mcp_opna_state()

        if name == "pc98_get_settings":
            return self._get_mcp_settings()

        if name == "pc98_set_settings":
            reboot = bool(args.get("reboot", True))
            if "turbo" in args and "cpu_ips_limit" not in args:
                self._set_cpu_ips_limit(0 if args["turbo"] else getattr(self, "_last_limited_cpu_ips", 1_000_000))
            if "cpu_ips_limit" in args:
                self._set_cpu_ips_limit(int(args["cpu_ips_limit"]))
            if "gdc_clock_override" in args:
                self._set_gdc_clock_override(int(args["gdc_clock_override"]))
            if "opna_buffer_ms" in args:
                self._set_opna_buffer_ms(int(args["opna_buffer_ms"]))
            if "fdd_latency" in args:
                self._set_fdd_latency(bool(args["fdd_latency"]))
            if "fdd_auto_save" in args:
                self._set_fdd_auto_save(bool(args["fdd_auto_save"]))
            if "boot_drive" in args:
                bd = str(args["boot_drive"] or "").strip().lower()
                self._set_boot_drive(bd if bd in ("fdd1", "hdd1") else None)
            if "dipsw" in args:
                vals = args["dipsw"]
                if not isinstance(vals, (list, tuple)) or len(vals) != 3:
                    raise ValueError("dipsw must be a 3-element array of integers")
                self._set_dipsw([int(v) & 0xFF for v in vals], reboot=reboot)
            if "machine_model" in args:
                self._set_machine_model(int(args["machine_model"]), reboot=reboot)
            return self._get_mcp_settings()

        if name == "pc98_get_state":
            regs = Pc98Regs()
            self.lib.pc98_get_regs(self.machine, ctypes.byref(regs))
            cnt = Pc98AccessCounters()
            self.lib.pc98_get_access_counters(self.machine, ctypes.byref(cnt))
            stop = Pc98StopInfo()
            self.lib.pc98_last_stop_reason(self.machine, ctypes.byref(stop))
            mode = Pc98Mode()
            self.lib.pc98_get_mode(self.machine, ctypes.byref(mode))
            return {
                "running": self.running,
                "fdd1": self._fdd1_path,
                "fdd2": self._fdd2_path,
                "settings": self._get_mcp_settings(),
                "regs": {f: int(getattr(regs, f)) for f, _ in Pc98Regs._fields_},
                "regs_hex": {
                    "cs_ip": f"{regs.cs:04X}:{regs.ip:04X}",
                    "ax": f"{regs.ax:04X}", "bx": f"{regs.bx:04X}",
                    "cx": f"{regs.cx:04X}", "dx": f"{regs.dx:04X}",
                    "ss_sp": f"{regs.ss:04X}:{regs.sp:04X}",
                    "ds": f"{regs.ds:04X}", "es": f"{regs.es:04X}",
                    "flags": f"{regs.flags:04X}",
                },
                "stop": {
                    "reason": stop.reason,
                    "phys_addr": f"0x{stop.phys_addr:05X}",
                    "port": f"0x{stop.port:04X}",
                    "value": f"0x{stop.value:04X}",
                    "is_out": bool(stop.is_out),
                },
                "counters": {f: int(getattr(cnt, f)) for f, _ in Pc98AccessCounters._fields_},
                "kbd_pending": int(self.lib.pc98_kbd_len(self.machine)),
                "mode": {
                    "cr0": f"0x{mode.cr0:08X}",
                    "cr3": f"0x{mode.cr3:08X}",
                    "eflags": f"0x{mode.eflags:08X}",
                    "cr2": f"0x{mode.cr2:08X}",
                    "pm": bool(mode.is_pm),
                    "v86": bool(mode.is_v86),
                    "paging": bool(mode.paging),
                },
            }

        if name == "pc98_read_tvram":
            buf = ctypes.create_string_buffer(2001)
            self.lib.pc98_render_tvram_ascii(self.machine, buf, 2001)
            raw = buf.value.decode("ascii", errors="replace").ljust(2000)
            return "\n".join(raw[r * 80:(r + 1) * 80].rstrip() for r in range(25))

        if name == "pc98_read_memory":
            addr = int(args["phys_addr"])
            length = max(1, min(4096, int(args.get("length", 128))))
            buf = (ctypes.c_uint8 * length)()
            if args.get("linear"):
                rc = self.lib.pc98_mem_read_linear(self.machine, addr, buf, length)
                if rc != 0:
                    raise ValueError(
                        f"linear 0x{addr:05X} is not mapped under the current page tables"
                    )
            else:
                self.lib.pc98_mem_read(self.machine, addr, buf, length)
            data = bytes(buf)
            lines = []
            for off in range(0, len(data), 16):
                chunk = data[off:off + 16]
                hex_part = " ".join(f"{b:02X}" for b in chunk)
                asc_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                lines.append(f"{addr + off:05X}: {hex_part:<47} | {asc_part}")
            return "\n".join(lines)

        if name == "pc98_disassemble":
            regs = Pc98Regs()
            self.lib.pc98_get_regs(self.machine, ctypes.byref(regs))
            seg = int(args.get("seg", regs.cs))
            off = int(args.get("off", regs.ip))
            count = max(1, min(64, int(args.get("count", 16))))
            phys = ((seg << 4) + off) & 0xFFFFF
            buf = (ctypes.c_uint8 * (count * 15))()
            if args.get("linear"):
                if self.lib.pc98_mem_read_linear(self.machine, phys, buf, len(buf)) != 0:
                    raise ValueError(
                        f"linear 0x{phys:05X} is not mapped under the current page tables"
                    )
            else:
                self.lib.pc98_mem_read(self.machine, phys, buf, len(buf))
            md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
            out = []
            for insn in md.disasm(bytes(buf), off):
                out.append(f"{seg:04X}:{insn.address:04X}  {insn.bytes.hex():<14} {insn.mnemonic} {insn.op_str}".rstrip())
                if len(out) >= count:
                    break
            return "\n".join(out)

        if name == "pc98_screenshot":
            layer = int(args.get("layer", self.layer_mode))
            buf = (ctypes.c_uint8 * (640 * 400 * 3))()
            self.lib.pc98_render_frame_rgb24(self.machine, buf, ctypes.sizeof(buf), layer)
            img = QtGui.QImage(buf, 640, 400, 640 * 3, QtGui.QImage.Format_RGB888)
            ba = QtCore.QByteArray()
            qbuf = QtCore.QBuffer(ba)
            qbuf.open(QtCore.QIODevice.WriteOnly)
            img.save(qbuf, "PNG")
            return {"_image_png": bytes(ba)}

        if name == "pc98_control":
            act = args["action"]
            if act == "boot":
                self.on_boot()
            elif act == "pause":
                self.on_stop()
            elif act == "reset":
                self.on_reset(interactive=False)
            elif act == "reload_app":
                QtCore.QTimer.singleShot(150, lambda: self.on_reload_app(interactive=False))
                return {"ok": True, "reloading": True}
            elif act == "step_into":
                self.running = False
                self.lib.pc98_step_into(self.machine)
                self._refresh_screen()
                self._update_status()
            elif act == "step_over":
                self.running = False
                regs = Pc98Regs()
                self.lib.pc98_get_regs(self.machine, ctypes.byref(regs))
                phys = ((regs.cs << 4) + regs.ip) & 0xFFFFF
                buf = (ctypes.c_uint8 * 16)()
                self.lib.pc98_mem_read(self.machine, phys, buf, 16)
                md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
                insns = list(md.disasm(bytes(buf), regs.ip))
                if insns and insns[0].mnemonic in ("call", "int", "rep", "repe", "repne", "loop"):
                    self.lib.pc98_step_over(self.machine, phys + insns[0].size, 200000)
                else:
                    self.lib.pc98_step_into(self.machine)
                self._refresh_screen()
                self._update_status()
            return self.mcp_call_tool("pc98_get_state", {})

        if name == "pc98_bp":
            op = args["op"]
            if op == "add":
                self.lib.pc98_bp_add(self.machine, int(args["phys_addr"]))
            elif op == "remove":
                self.lib.pc98_bp_remove(self.machine, int(args["phys_addr"]))
            elif op == "clear":
                self.lib.pc98_bp_clear(self.machine)
            elif op == "io_add":
                d = {"in": 1, "out": 2, "both": 3}.get(args.get("dir", "both"), 3)
                port = int(args["port"])
                return {"bp_id": self.lib.pc98_io_bp_add(self.machine, port, port, d, 0, 0)}
            elif op == "io_clear":
                self.lib.pc98_io_bp_clear(self.machine)
            return {"ok": True}

        if name == "pc98_wp":
            op = args["op"]
            if not hasattr(self, "_watchpoints"):
                self._watchpoints = {}
            if op == "add":
                start = int(args["phys_start"])
                end = int(args.get("phys_end", start))
                wp_id = self.lib.pc98_wp_add(self.machine, start, end)
                if wp_id >= 0:
                    self._watchpoints[wp_id] = (start, end)
                return {"wp_id": wp_id}
            if op == "remove":
                wid = int(args["wp_id"])
                rc = self.lib.pc98_wp_remove(self.machine, wid)
                if rc == 0:
                    self._watchpoints.pop(wid, None)
                return {"ok": rc == 0}
            if op == "clear":
                self.lib.pc98_wp_clear(self.machine)
                self._watchpoints.clear()
                return {"ok": True}
            if op == "last_hit":
                hit = Pc98WpHit()
                self.lib.pc98_wp_last_hit(self.machine, ctypes.byref(hit))
                return {
                    "phys_addr": f"0x{hit.phys_addr:05X}",
                    "value": f"0x{hit.value:X}",
                    "size": hit.size,
                    "writer": f"{hit.cs:04X}:{hit.ip:04X}",
                }
            raise ValueError(f"unknown pc98_wp op: {op}")

        if name == "pc98_trace":
            op = args["op"]
            if op == "enable":
                self.lib.pc98_trace_enable(self.machine, 1)
                return {"ok": True}
            if op == "disable":
                self.lib.pc98_trace_enable(self.machine, 0)
                return {"ok": True}
            if op == "clear":
                self.lib.pc98_trace_clear(self.machine)
                return {"ok": True}
            if op == "stop_cs":
                self.lib.pc98_trace_stop_cs(self.machine, int(args.get("value", -1)))
                self.lib.pc98_trace_stop_ip(self.machine, int(args.get("value2", -1)))
                return {"ok": True}
            if op == "stop_sp":
                self.lib.pc98_trace_stop_sp(self.machine, int(args.get("value", -1)))
                return {"ok": True}
            if op == "dump":
                max_t = min(int(args.get("max_trace", 64)), 4096)
                max_i = min(int(args.get("max_int", 32)), 512)
                tbuf = (Pc98TraceEntry * max_t)()
                ibuf = (Pc98IntLogEntry * max_i)()
                nt = self.lib.pc98_trace_read(self.machine, tbuf, max_t)
                ni = self.lib.pc98_int_log_read(self.machine, ibuf, max_i)
                return {
                    "trace": [
                        f"{tbuf[k].cs:04X}:{tbuf[k].ip:04X} AX={tbuf[k].ax:04X} BX={tbuf[k].bx:04X} CX={tbuf[k].cx:04X} DX={tbuf[k].dx:04X} SS:SP={tbuf[k].ss:04X}:{tbuf[k].sp:04X}"
                        for k in range(nt)
                    ],
                    "ints": [
                        f"INT {ibuf[k].intno:02X}h at {ibuf[k].cs:04X}:{ibuf[k].ip:04X} AX={ibuf[k].ax:04X} BX={ibuf[k].bx:04X} CX={ibuf[k].cx:04X} DX={ibuf[k].dx:04X} CR2={ibuf[k].cr2:05X}"
                        for k in range(ni)
                    ],
                }
            raise ValueError(f"unknown pc98_trace op: {op}")

        if name == "pc98_send_key":
            sent = 0
            act = args.get("action", "tap")
            special_map = {
                "ESC": 0x00, "BS": 0x0E, "TAB": 0x0F, "RETURN": 0x1C, "ENTER": 0x1C,
                "SPACE": 0x34, "XFER": 0x35, "ROLL_UP": 0x36, "ROLL_DN": 0x37,
                "INS": 0x38, "DEL": 0x39, "UP": 0x3A, "LEFT": 0x3B, "RIGHT": 0x3C,
                "DOWN": 0x3D, "HOME": 0x3E, "HELP": 0x3F, "NFER": 0x51,
                "VF1": 0x52, "VF2": 0x53, "VF3": 0x54, "VF4": 0x55, "VF5": 0x56,
                "STOP": 0x60, "COPY": 0x61,
                "F1": 0x62, "F2": 0x63, "F3": 0x64, "F4": 0x65, "F5": 0x66,
                "F6": 0x67, "F7": 0x68, "F8": 0x69, "F9": 0x6A, "F10": 0x6B,
            }
            if "scancode" in args and args["scancode"] is not None:
                sc = int(args["scancode"]) & 0x7F
                if act in ("tap", "make"):
                    self._send_key(sc, 0)
                if act in ("tap", "break"):
                    self._send_key(sc, 1)
                sent += 1
            if args.get("key"):
                kname = str(args["key"]).strip().upper()
                if kname == "CTRL+C":
                    self._send_key(0x74, 0)
                    self._send_key(0x2B, 0)
                    self._send_key(0x2B, 1)
                    self._send_key(0x74, 1)
                    sent += 1
                elif kname in special_map:
                    sc = special_map[kname]
                    if act in ("tap", "make"):
                        self._send_key(sc, 0)
                    if act in ("tap", "break"):
                        self._send_key(sc, 1)
                    sent += 1
                else:
                    raise ValueError(f"Unknown key: {kname}")
            if args.get("text"):
                for ch in str(args["text"]):
                    if ch in ("\n", "\r"):
                        self._send_key(0x1C, 0)
                        self._send_key(0x1C, 1)
                        sent += 1
                    elif ch == "\t":
                        self._send_key(0x0F, 0)
                        self._send_key(0x0F, 1)
                        sent += 1
                    elif ch == "\b":
                        self._send_key(0x0E, 0)
                        self._send_key(0x0E, 1)
                        sent += 1
                    elif "a" <= ch <= "z":
                        sc = self._QT_TO_PC98.get(getattr(QtCore.Qt, f"Key_{ch.upper()}", None))
                        if sc is not None:
                            self._send_key(0x70, 1)
                            self._send_key(sc, 0)
                            self._send_key(sc, 1)
                            sent += 1
                    elif "A" <= ch <= "Z":
                        sc = self._QT_TO_PC98.get(getattr(QtCore.Qt, f"Key_{ch}", None))
                        if sc is not None:
                            self._send_key(0x70, 0)
                            self._send_key(sc, 0)
                            self._send_key(sc, 1)
                            self._send_key(0x70, 1)
                            sent += 1
                    elif "0" <= ch <= "9":
                        sc = self._QT_TO_PC98.get(getattr(QtCore.Qt, f"Key_{ch}", None))
                        if sc is not None:
                            self._send_key(0x70, 1)
                            self._send_key(sc, 0)
                            self._send_key(sc, 1)
                            sent += 1
                    elif ch in self._CHAR_TO_PC98:
                        sc, need_shift = self._CHAR_TO_PC98[ch]
                        if need_shift:
                            self._send_key(0x70, 0)
                        self._send_key(sc, 0)
                        self._send_key(sc, 1)
                        if need_shift:
                            self._send_key(0x70, 1)
                        sent += 1
            return {"ok": True, "sent": sent}

        if name == "pc98_get_gdc_state":
            state = (ctypes.c_uint8 * 72)()
            with self.lib.lock:
                self.lib.pc98_emu_lock(self.machine)
                try:
                    core = self.lib._lib
                    core.pc98_get_gdc_debug(self.machine, state)
                    if hasattr(core, "pc98_get_gdc_clock"):
                        clock = core.pc98_get_gdc_clock(self.machine)
                        override = core.pc98_get_gdc_clock_override(self.machine)
                    else:
                        clock = override = None
                finally:
                    self.lib.pc98_emu_unlock(self.machine)
            pram = list(state[4:20])
            areas = []
            for index in range(4):
                data = pram[index * 4:index * 4 + 4]
                areas.append({
                    "start_word": data[0] | ((data[1] & 0x3f) << 8),
                    "lines": ((data[3] & 0x3f) << 4) | (data[2] >> 4),
                })
            return {
                "command": state[0],
                "pitch": state[1],
                "vertical_repeat": state[2],
                "mode_6a": state[3],
                "pram": pram,
                "display_areas": areas,
                "clock_effective": clock,
                "clock_override": override,
                "machine_model": self.machine_model,
            }

        if name == "pc98_get_crt_info":
            crt = Pc98CrtInfo()
            self.lib.pc98_get_crt_info(self.machine, ctypes.byref(crt))
            io_ports = [
                {
                    "port": f"0x{p:02X}",
                    "name": PC98_IO_PORT_NAMES.get(p, "Reserved / Other"),
                    "reads": self._io_r_counts[p],
                    "writes": self._io_w_counts[p],
                    "last": f"0x{self._io_last_vals[p]:02X}",
                }
                for p in range(256)
                if self._io_r_counts[p] or self._io_w_counts[p]
            ]
            io_ports.sort(key=lambda x: x["reads"] + x["writes"], reverse=True)
            return {
                "txt": {
                    "cols": "40x25" if (crt.mode_68 & 0x08) else "80x25",
                    "attr": "GraphAttr" if (crt.mode_68 & 0x01) else "VertAttr",
                    "kcg": "Code" if (crt.mode_68 & 0x20) else "Dot",
                    "mode_68": f"0x{crt.mode_68:02X}",
                },
                "gfx": {
                    "color_mode": "Analog16" if (crt.mode_6a & 0x01) else "Digital8",
                    "lines": "200L" if crt.is_200 else "400L",
                    "mode_6a": f"0x{crt.mode_6a:02X}",
                    "disp_bank": crt.disp_bank,
                    "draw_bank": crt.draw_bank,
                    "grcg_mode": f"0x{crt.grcg_mode:02X}",
                },
                "work_area": {
                    "053C": f"0x{crt.wa_crt_mode:02X}",
                    "054C": f"0x{crt.wa_prxcrt:02X}",
                    "054D": f"0x{crt.wa_prxdupd:02X}",
                },
                "io_top": io_ports[:20],
            }

        if name == "pc98_swap_media":
            drv = int(args["drive"])
            if drv not in (1, 2, 3, 4):
                raise ValueError("drive must be 1, 2, 3, or 4")
            path = args.get("path") or None
            if drv == 1:
                btn, prefix = self.btn_fdd1, "FDD1"
            elif drv == 2:
                btn, prefix = self.btn_fdd2, "FDD2"
            elif drv == 3:
                btn, prefix = self.btn_hdd1, "HDD1"
            else:
                btn, prefix = self.btn_hdd2, "HDD2"
            empty_label = "[Empty]" if drv in (1, 2) else "[None]"
            if path:
                rc = self.lib.pc98_swap_media(self.machine, drv, str(path).encode("utf-8"))
                if rc != 0:
                    return {"ok": False, "rc": rc, "drive": drv, "path": path}
                if drv == 1:
                    self._fdd1_path = path
                elif drv == 4:
                    self._hdd2_path = path
                elif drv == 2:
                    self._fdd2_path = path
                else:
                    self._hdd1_path = path
                btn.setText(f"{prefix}: {os.path.basename(path)}")
                self._refresh_disk_explorer()
                return {"ok": True, "drive": drv, "path": path}
            if self.lib.pc98_swap_media(self.machine, drv, None) == 0:
                if drv == 1:
                    self._fdd1_path = None
                elif drv == 2:
                    self._fdd2_path = None
                elif drv == 3:
                    self._hdd1_path = None
                else:
                    self._hdd2_path = None
                btn.setText(f"{prefix}: {empty_label}")
            self._refresh_disk_explorer()
            return {"ok": True, "drive": drv, "path": None}

        raise ValueError(f"Unknown tool: {name}")


class _SigintController:
    """Handle console Ctrl+C (SIGINT) safely during Qt app.exec() or C hangs."""

    def __init__(self, app, on_quit, force_exit=os._exit, force_exit_timeout=1.5):
        self._app = app
        self._on_quit = on_quit
        self._force_exit = force_exit
        self._force_exit_timeout = force_exit_timeout
        self._count = 0
        self._quit_requested = False
        self._quit_dispatched = False
        self._prev_handler = signal.getsignal(signal.SIGINT)
        self.watchdog = None

        # Qt's C++ event loop does not yield to Python signal handlers unless
        # awakened periodically. Keep the signal handler itself Qt-free.
        self.timer = QtCore.QTimer(app)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._poll)
        self.timer.start()

        signal.signal(signal.SIGINT, self.handler)

    def _poll(self):
        if self._quit_requested and not self._quit_dispatched:
            self._quit_dispatched = True
            self._on_quit()

    def _write_notice(self, msg):
        try:
            os.write(2, msg)
        except OSError:
            pass

    def handler(self, _signum, _frame):
        self._count += 1
        if self._count == 1:
            self._quit_requested = True
            self._write_notice(b"\nReceived Ctrl+C, shutting down...\n")
            if self.watchdog is None:
                timer = threading.Timer(
                    self._force_exit_timeout, self._force_exit, args=(130,)
                )
                timer.daemon = True
                timer.start()
                self.watchdog = timer
            return
        self._write_notice(b"\nReceived Ctrl+C again, forcing exit.\n")
        self._force_exit(130)

    def cleanup(self):
        if self.watchdog is not None:
            self.watchdog.cancel()
            self.watchdog = None
        if self.timer is not None:
            self.timer.stop()
        try:
            signal.signal(signal.SIGINT, self._prev_handler)
        except (OSError, ValueError):
            pass


def _install_sigint_handler(app, on_quit, force_exit=os._exit, force_exit_timeout=1.5):
    return _SigintController(
        app,
        on_quit=on_quit,
        force_exit=force_exit,
        force_exit_timeout=force_exit_timeout,
    )


def main():
    ap = argparse.ArgumentParser(description="pc98-clean-bios GUI Back Console")
    ap.add_argument("preset", nargs="?", choices=["freedos"],
                    help="Optional boot preset (e.g. freedos)")
    ap.add_argument("--bank7", default=None, help="Path to BIOS bank7.bin")
    ap.add_argument("--font", default=None, help="Path to pc98font.bin")
    ap.add_argument("--fdd1", default=None, help="Path to FDD1 floppy image")
    ap.add_argument("--fdd2", default=None, help="Path to FDD2 floppy image")
    ap.add_argument("--hdd1", default=None, help="Path to HDD1 image (.hdi/.nhd/.hdd)")
    ap.add_argument("--hdd2", default=None, help="Path to HDD2 (primary IDE slave) image")
    ap.add_argument("--no-opna", dest="opna", action="store_false",
                    help="Disable the YM2608 FM sound device")
    ap.add_argument("--mcp", action="store_true", default=True,
                    help="Enable local MCP HTTP server on startup (default enabled)")
    ap.add_argument("--mcp-port", type=int, default=9800,
                    help="Local MCP HTTP port (default 9800)")
    ap.add_argument("--no-mcp", action="store_true",
                    help="Disable local MCP server on startup")
    ap.add_argument("--headless-smoke", action="store_true",
                    help="Instantiate offscreen window, render 1 frame, and exit")
    args = ap.parse_args()

    if args.preset == "freedos" and args.fdd1 is None:
        repo_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..")
        )
        freedos_img = os.path.join(
            repo_root, "tests", "freedos-boot", "freedos98-min.img"
        )
        if not os.path.isfile(freedos_img):
            ap.error(f"FreeDOS image not found: {freedos_img}")
        args.fdd1 = freedos_img

    if args.headless_smoke:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    app = QtWidgets.QApplication(sys.argv)
    app.setDesktopFileName("pc98-gui")
    _load_bundled_fonts()
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    icon_candidates = [
        os.path.join(base_dir, "assets", "app_icon.png"),
        os.path.join(base_dir, "unicorn-harness", "gui", "assets", "app_icon.png"),
        os.path.join(base_dir, "assets", "app_icon.ico"),
    ]
    for icon_path in icon_candidates:
        if os.path.isfile(icon_path):
            app.setWindowIcon(QtGui.QIcon(icon_path))
            break
    win = BackConsoleWindow(args)
    if not app.windowIcon().isNull():
        win.setWindowIcon(app.windowIcon())
    if args.headless_smoke:
        win._refresh_screen()
        win.close()
        print("HEADLESS_SMOKE_OK")
        return 0
    win.show()
    sigint_ctl = _install_sigint_handler(
        app,
        on_quit=lambda: (win.close(), app.quit()),
    )
    try:
        return app.exec()
    finally:
        sigint_ctl.cleanup()


if __name__ == "__main__":
    sys.exit(main())
