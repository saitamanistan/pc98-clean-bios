# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""ctypes bindings for the unified C+Unicorn PC-98 core (libunicorn_pc98.so)."""

import ctypes
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE_DIR = os.path.join(os.path.dirname(_HERE), "core")
_C_SOURCES = (
    os.path.join(_CORE_DIR, "pc98_core.c"),
    os.path.join(_CORE_DIR, "pc98_core.h"),
    os.path.join(_CORE_DIR, "pc98_gfx.c"),
    os.path.join(_CORE_DIR, "pc98_gfx.h"),
)
_C_LIBRARY = os.path.join(_CORE_DIR, "libunicorn_pc98.so")

PORT_IN_CB = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
    ctypes.POINTER(ctypes.c_uint32))
PORT_OUT_CB = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
    ctypes.c_uint32)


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


class Pc98PortLogEntry(ctypes.Structure):
    _fields_ = [
        ("port", ctypes.c_uint16),
        ("value", ctypes.c_uint16),
        ("is_out", ctypes.c_uint8),
        ("pad", ctypes.c_uint8),
    ]


class Pc98PicState(ctypes.Structure):
    _fields_ = [
        ("stage", ctypes.c_uint8),
        ("base", ctypes.c_uint8),
        ("icw3", ctypes.c_uint8),
        ("icw4", ctypes.c_uint8),
        ("mask", ctypes.c_uint8),
        ("has_base", ctypes.c_uint8),
        ("has_icw3", ctypes.c_uint8),
        ("has_icw4", ctypes.c_uint8),
        ("has_mask", ctypes.c_uint8),
    ]


class Pc98BasicRunReq(ctypes.Structure):
    _fields_ = [
        ("image", ctypes.c_char_p),
        ("image_len", ctypes.c_uint32),
        ("entry_off", ctypes.c_uint32),
        ("halt_off", ctypes.c_uint32),
        ("break_at", ctypes.c_uint32),
        ("count", ctypes.c_uint64),
        ("keys", ctypes.c_char_p),
        ("keys_len", ctypes.c_uint32),
        ("has_keys", ctypes.c_int),
        ("serial_in", ctypes.c_char_p),
        ("serial_in_len", ctypes.c_uint32),
        ("has_serial_in", ctypes.c_int),
        ("patch_addrs", ctypes.POINTER(ctypes.c_uint32)),
        ("patch_vals", ctypes.POINTER(ctypes.c_uint8)),
        ("n_patches", ctypes.c_uint32),
        ("capture_vram", ctypes.c_int),
    ]


class Pc98BasicRunRes(ctypes.Structure):
    _fields_ = [
        ("out_buf", ctypes.c_char_p),
        ("out_cap", ctypes.c_uint32),
        ("out_len", ctypes.c_uint32),
        ("ser_buf", ctypes.c_char_p),
        ("ser_cap", ctypes.c_uint32),
        ("ser_len", ctypes.c_uint32),
        ("vram_buf", ctypes.c_char_p),
        ("c0002", ctypes.c_uint8),
        ("regs", ctypes.c_uint16 * 8),
        ("has_break", ctypes.c_int),
        ("halted", ctypes.c_int),
    ]


_lib = None
_lib_checked = False


def load_core_library():
    """Load (or build on demand) libunicorn_pc98.so, or return None."""
    global _lib, _lib_checked
    if _lib_checked:
        return _lib
    _lib_checked = True
    if not sys.platform.startswith(("linux", "darwin")):
        return None
    try:
        if (not os.path.exists(_C_LIBRARY)
                or os.path.getmtime(_C_LIBRARY) < max(os.path.getmtime(s) for s in _C_SOURCES)):
            subprocess.run(
                ["make", "-C", _CORE_DIR, "PYTHON=" + sys.executable,
                 os.path.basename(_C_LIBRARY)],
                check=False, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        if not os.path.exists(_C_LIBRARY):
            return None
        import unicorn
        pkg = os.path.dirname(unicorn.__file__)
        for name in ("libunicorn.so.2", "libunicorn.so"):
            path = os.path.join(pkg, "lib", name)
            if os.path.exists(path):
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
                break
        lib = ctypes.CDLL(_C_LIBRARY)
    except OSError:
        return None

    c_vp = ctypes.c_void_p
    lib.pc98_config_default.argtypes = [ctypes.POINTER(Pc98Config)]
    lib.pc98_config_default.restype = None
    lib.pc98_attach.argtypes = [c_vp, ctypes.POINTER(Pc98Config)]
    lib.pc98_attach.restype = c_vp
    lib.pc98_destroy.argtypes = [c_vp]
    lib.pc98_destroy.restype = None
    lib.pc98_gfx.argtypes = [c_vp]
    lib.pc98_gfx.restype = c_vp
    lib.pc98_set_port_callbacks.argtypes = [c_vp, PORT_IN_CB, PORT_OUT_CB, c_vp]
    lib.pc98_set_port_callbacks.restype = None
    lib.pc98_load_bank.argtypes = [c_vp, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_load_bank.restype = ctypes.c_int
    lib.pc98_set_window.argtypes = [c_vp, ctypes.c_int]
    lib.pc98_set_window.restype = None
    lib.pc98_get_window.argtypes = [c_vp]
    lib.pc98_get_window.restype = ctypes.c_int
    lib.pc98_load_ide_rom.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_load_ide_rom.restype = ctypes.c_int
    lib.pc98_load_font.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_load_font.restype = ctypes.c_int
    lib.pc98_fdc_clear_media.argtypes = [c_vp]
    lib.pc98_fdc_clear_media.restype = None
    lib.pc98_fdc_set_sector.argtypes = [
        c_vp, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
        ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_fdc_set_sector.restype = ctypes.c_int
    lib.pc98_fdc_get_sector.argtypes = [
        c_vp, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
        ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_fdc_get_sector.restype = ctypes.c_int
    lib.pc98_fdc_set_default_n.argtypes = [c_vp, ctypes.c_uint8]
    lib.pc98_fdc_set_default_n.restype = None
    lib.pc98_fdc_set_drives_mask.argtypes = [c_vp, ctypes.c_uint32]
    lib.pc98_fdc_set_drives_mask.restype = None
    lib.pc98_fdc_load_file.argtypes = [c_vp, ctypes.c_char_p]
    lib.pc98_fdc_load_file.restype = ctypes.c_int
    lib.pc98_render_tvram_ascii.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_render_tvram_ascii.restype = ctypes.c_uint32
    lib.pc98_basic_attach_intr.argtypes = [c_vp]
    lib.pc98_basic_attach_intr.restype = ctypes.c_int
    lib.pc98_basic_set_out_stop.argtypes = [c_vp, ctypes.c_uint32, ctypes.c_uint16]
    lib.pc98_basic_set_out_stop.restype = ctypes.c_int
    lib.pc98_basic_ctx_create.argtypes = []
    lib.pc98_basic_ctx_create.restype = c_vp
    lib.pc98_basic_ctx_destroy.argtypes = [c_vp]
    lib.pc98_basic_ctx_destroy.restype = None
    lib.pc98_basic_ctx_write_rom.argtypes = [
        c_vp, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_basic_ctx_write_rom.restype = ctypes.c_int
    lib.pc98_basic_ctx_run.argtypes = [
        c_vp, ctypes.POINTER(Pc98BasicRunReq), ctypes.POINTER(Pc98BasicRunRes)]
    lib.pc98_basic_ctx_run.restype = ctypes.c_int
    lib.pc98_snapshot_capture.argtypes = [c_vp]
    lib.pc98_snapshot_capture.restype = c_vp
    lib.pc98_snapshot_restore.argtypes = [c_vp, c_vp]
    lib.pc98_snapshot_restore.restype = ctypes.c_int
    lib.pc98_snapshot_free.argtypes = [c_vp]
    lib.pc98_snapshot_free.restype = None
    lib.pc98_cmt_set_stream.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_cmt_set_stream.restype = None
    lib.pc98_cmt_get_tx.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_cmt_get_tx.restype = ctypes.c_uint32
    lib.pc98_cmt_latch_lo.argtypes = [c_vp]
    lib.pc98_cmt_latch_lo.restype = ctypes.c_uint8
    lib.pc98_kbd_push.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_kbd_push.restype = None
    lib.pc98_kbd_clear.argtypes = [c_vp]
    lib.pc98_kbd_clear.restype = None
    lib.pc98_kbd_len.argtypes = [c_vp]
    lib.pc98_kbd_len.restype = ctypes.c_uint32
    lib.pc98_com_push.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_com_push.restype = None
    lib.pc98_com_clear.argtypes = [c_vp]
    lib.pc98_com_clear.restype = None
    lib.pc98_prt_get_data.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_prt_get_data.restype = ctypes.c_uint32
    lib.pc98_prt_set_ready.argtypes = [c_vp, ctypes.c_int]
    lib.pc98_prt_set_ready.restype = None
    lib.pc98_set_cal_time.argtypes = [c_vp, ctypes.c_char_p]
    lib.pc98_set_cal_time.restype = None
    lib.pc98_set_cal_mode.argtypes = [c_vp, ctypes.c_uint8]
    lib.pc98_set_cal_mode.restype = None
    lib.pc98_get_cal_mode.argtypes = [c_vp]
    lib.pc98_get_cal_mode.restype = ctypes.c_uint8
    lib.pc98_set_a20.argtypes = [c_vp, ctypes.c_int]
    lib.pc98_set_a20.restype = None
    lib.pc98_get_a20.argtypes = [c_vp]
    lib.pc98_get_a20.restype = ctypes.c_int
    lib.pc98_set_stop_addrs.argtypes = [
        c_vp, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
    lib.pc98_set_stop_addrs.restype = None
    lib.pc98_set_magic_stop.argtypes = [c_vp, ctypes.c_int, ctypes.c_uint32]
    lib.pc98_set_magic_stop.restype = None
    lib.pc98_was_stopped.argtypes = [c_vp]
    lib.pc98_was_stopped.restype = ctypes.c_int
    lib.pc98_stopped_addr.argtypes = [c_vp]
    lib.pc98_stopped_addr.restype = ctypes.c_uint32
    lib.pc98_stopped_magic.argtypes = [c_vp]
    lib.pc98_stopped_magic.restype = ctypes.c_int
    lib.pc98_run.argtypes = [c_vp, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
    lib.pc98_run.restype = None
    lib.pc98_invoke.argtypes = [c_vp, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
    lib.pc98_invoke.restype = None
    lib.pc98_raise_int.argtypes = [c_vp, ctypes.c_uint8]
    lib.pc98_raise_int.restype = None
    lib.pc98_port_in.argtypes = [c_vp, ctypes.c_uint32, ctypes.c_int]
    lib.pc98_port_in.restype = ctypes.c_uint32
    lib.pc98_port_out.argtypes = [c_vp, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
    lib.pc98_port_out.restype = None
    lib.pc98_mouseif_move.argtypes = [c_vp, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.pc98_mouseif_move.restype = None
    lib.pc98_port_log_len.argtypes = [c_vp]
    lib.pc98_port_log_len.restype = ctypes.c_uint32
    lib.pc98_port_log_copy.argtypes = [
        c_vp, ctypes.POINTER(Pc98PortLogEntry), ctypes.c_uint32]
    lib.pc98_port_log_copy.restype = ctypes.c_uint32
    lib.pc98_port_log_clear.argtypes = [c_vp]
    lib.pc98_port_log_clear.restype = None
    lib.pc98_get_pic.argtypes = [c_vp, ctypes.c_int, ctypes.POINTER(Pc98PicState)]
    lib.pc98_get_pic.restype = None
    lib.pc98_get_timer_ticks.argtypes = [c_vp]
    lib.pc98_get_timer_ticks.restype = ctypes.c_uint64
    lib.pc98_get_irq0_pending.argtypes = [c_vp]
    lib.pc98_get_irq0_pending.restype = ctypes.c_int
    lib.pc98_get_irq0_in_service.argtypes = [c_vp]
    lib.pc98_get_irq0_in_service.restype = ctypes.c_int
    lib.pc98_get_pit_divisor.argtypes = [c_vp]
    lib.pc98_get_pit_divisor.restype = ctypes.c_uint32
    lib.pc98_get_mode1.argtypes = [c_vp, ctypes.c_int]
    lib.pc98_get_mode1.restype = ctypes.c_uint8
    lib.pc98_dmac_reset.argtypes = [c_vp]
    lib.pc98_dmac_reset.restype = None
    lib.pc98_dmac_get_mask.argtypes = [c_vp]
    lib.pc98_dmac_get_mask.restype = ctypes.c_uint8
    lib.pc98_dmac_get_chan.argtypes = [
        c_vp, ctypes.c_int, ctypes.POINTER(ctypes.c_uint16),
        ctypes.POINTER(ctypes.c_uint16), ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8)]
    lib.pc98_dmac_get_chan.restype = None
    _lib = lib
    return lib
