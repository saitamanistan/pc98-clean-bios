#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""C-accelerated genuine leg for the BASIC differential rig.

CGenuineRun is a drop-in replacement for genuine_run.GenuineRun
with the same session behaviour (boot, program entry with LIST
verification, RUN capture), but the emulation hot loop -- the
slices, IRQ/keyboard delivery, screen waits and the RUN
capture loop -- runs in libgenuine_run_c.so (genuine_run_c.c,
libunicorn's C API) instead of through the Python bindings.

Why: profiling (2026-12-05) showed ~99% of the Python leg's
wall time inside emu_start at ~2.3M instructions/s, throttled
by the harness's per-instruction UC_HOOK_CODE Python callback
(which in this leg only ever serves invoke()'s stop cell).
The C library mirrors the Python machine's semantics exactly
-- same budgets, same pacing, same port stubs, same published
post-POST state (handed over from genuine_run's tables below)
-- with no full-range code hook.  Orchestration stays here and
in genuine_run.py: the LIST verification comparisons, the
output trimming and all error reporting are the Python code,
unchanged.

Selection: genuine_run.py uses this class when the environment
variable GENUINE_RUN_C=1 is set (or --fast is passed); the
differ inherits the environment, so
    GENUINE_RUN_C=1 make genuine-diff
runs the whole comparison through the C leg.  The default
stays the Python leg.

The .so is a build artifact (see the Makefile in this
directory); it is built on demand if missing or stale.  It
does not link libunicorn: this module loads the libunicorn
bundled with the installed unicorn package with RTLD_GLOBAL
first, and the .so's uc_* symbols resolve from it.
"""

import ctypes
import os
import struct
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

# When genuine_run.py runs as __main__ and imports this module,
# it must see ITS OWN classes: a second import of the module
# would create a distinct RigError class and main() would not
# catch the errors the subclass raises.  Use the __main__
# module in that case (fully loaded by the time main() runs).
_main = sys.modules.get("__main__")
if (getattr(_main, "GenuineRun", None) is not None
        and os.path.basename(getattr(_main, "__file__", ""))
        == "genuine_run.py"):
    gr = _main
else:
    import genuine_run as gr  # noqa: E402
import bios_harness as bh  # noqa: E402


def _load_lib():
    import unicorn
    pkg = os.path.dirname(unicorn.__file__)
    for name in ("libunicorn.so.2", "libunicorn.so"):
        path = os.path.join(pkg, "lib", name)
        if os.path.exists(path):
            ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
            break
    so = os.path.join(_HERE, "libgenuine_run_c.so")
    src = os.path.join(_HERE, "genuine_run_c.c")
    if (not os.path.exists(so)
            or os.path.getmtime(so) < os.path.getmtime(src)):
        subprocess.run(
            ["make", "-C", _HERE,
             "PYTHON=" + sys.executable, "libgenuine_run_c.so"],
            check=True)
    lib = ctypes.CDLL(so)
    lib.gr_create.restype = ctypes.c_void_p
    lib.gr_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                              ctypes.c_uint32]
    lib.gr_destroy.restype = None
    lib.gr_destroy.argtypes = [ctypes.c_void_p]
    lib.gr_boot_regs.restype = None
    lib.gr_boot_regs.argtypes = [ctypes.c_void_p]
    lib.gr_run_at.restype = None
    lib.gr_run_at.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                              ctypes.c_uint32, ctypes.c_uint32]
    lib.gr_slice.restype = None
    lib.gr_slice.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_idle.restype = None
    lib.gr_idle.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_wait_screen.restype = ctypes.c_int
    lib.gr_wait_screen.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32]
    lib.gr_wait_stable.restype = ctypes.c_int
    lib.gr_wait_stable.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_screen_text.restype = ctypes.c_uint32
    lib.gr_screen_text.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32]
    lib.gr_type_makes.restype = None
    lib.gr_type_makes.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                  ctypes.c_uint32, ctypes.c_uint32]
    lib.gr_run_capture.restype = ctypes.c_uint32
    lib.gr_run_capture.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32, ctypes.c_uint8]
    lib.gr_plot_copy.restype = None
    lib.gr_plot_copy.argtypes = [ctypes.c_void_p,
                                 ctypes.POINTER(ctypes.c_uint32),
                                 ctypes.c_uint32]
    lib.gr_err_count.restype = ctypes.c_uint64
    lib.gr_err_count.argtypes = [ctypes.c_void_p]
    return lib


_LIB = None


def lib():
    global _LIB
    if _LIB is None:
        _LIB = _load_lib()
    return _LIB


def _writes_blob():
    """The published post-POST state, as (addr, bytes) records:
    the IVT image built from genuine_run.IVT and the work-area
    cells GenuineRun.__init__ writes, byte for byte."""
    ivt = bytearray(1024)
    for vec, (seg, off) in gr.IVT.items():
        struct.pack_into("<HH", ivt, vec * 4, off, seg)
    recs = [
        (0x000, bytes(ivt)),
        (0x401, struct.pack("<H", 120)),        # memory size
        (0x500, bytes([0x23, 0x24])),           # machine, [0501]
        (0x524, struct.pack("<HH", 0x0502, 0x0502)),
        (0x53C, bytes([0x84])),                 # CRT_MODE
        (0x597, bytes([0x84])),
        (0x5C0, bytes([0x80])),                 # DIP result
    ]
    return b"".join(struct.pack("<II", addr, len(data)) + data
                    for addr, data in recs)


class CGenuineRun(gr.GenuineRun):
    """GenuineRun with the drive layer in C.  Only the drive
    primitives are overridden; boot's sequence, enter_program,
    the LIST verification and the output trimming are the
    inherited Python code."""

    def __init__(self):
        img = open(gr.BIOS_ROM, "rb").read()
        itf = open(gr.ITF_ROM, "rb").read()
        if len(img) != 98304:
            raise gr.RigError("bios.rom: expected 98304 bytes, "
                              "got %d" % len(img))
        if len(itf) != 32768:
            raise gr.RigError("itf.rom: expected 32768 bytes, "
                              "got %d" % len(itf))
        zero = bytes(32768)
        banks = b"".join([zero, zero, img[0:32768], zero, itf,
                          img[0:32768], img[32768:65536],
                          img[65536:98304]])
        writes = _writes_blob()
        self._sess = lib().gr_create(banks, writes, len(writes))
        if not self._sess:
            raise gr.RigError("genuine_run_c: gr_create failed")
        self.errs = []
        self.plot = []
        self._plot_hook = None

    def close(self):
        if getattr(self, "_sess", None):
            lib().gr_destroy(self._sess)
            self._sess = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    # -- screen -------------------------------------------------

    def screen_text(self):
        buf = ctypes.create_string_buffer(4096)
        n = lib().gr_screen_text(self._sess, buf, 4096)
        return buf.raw[:n].decode("ascii")

    def logical_lines(self):
        return self.screen_text().split("\n")

    # -- drive --------------------------------------------------

    def _run(self, cs, ip, budget=200000):
        lib().gr_run_at(self._sess, cs, ip, budget)

    def _slice(self, budget=60000):
        lib().gr_slice(self._sess, budget)

    def idle(self, slices):
        lib().gr_idle(self._sess, slices)

    def wait_screen(self, needle, cap=600):
        return bool(lib().gr_wait_screen(
            self._sess, needle.encode("ascii"), cap))

    def wait_stable(self, cap=500):
        return bool(lib().gr_wait_stable(self._sess, cap))

    def type_text(self, text, gap=4):
        makes = bytes(bh._key_bytes(text))
        lib().gr_type_makes(self._sess, makes, len(makes), gap)

    # -- session --------------------------------------------------

    def boot(self):
        lib().gr_boot_regs(self._sess)
        self._run(0xE800, 0x0000, budget=100000)
        if not self.wait_screen("How many files", cap=300):
            raise gr.RigError("files prompt never appeared\n"
                              + self.screen_text())
        self.type_text("0\r")
        self.idle(60)
        self.wait_stable(400)
        self.type_text("A\r")
        self.idle(20)

    def run_program(self):
        run_makes = bytes(bh._key_bytes("RUN"))
        cr_make = bh._key_bytes("\r")[0]
        n = lib().gr_run_capture(self._sess, run_makes,
                                 len(run_makes), cr_make)
        buf = (ctypes.c_uint32 * (n * 3))()
        lib().gr_plot_copy(self._sess, buf, n)
        self.plot = [(buf[i * 3], buf[i * 3 + 1], buf[i * 3 + 2])
                     for i in range(n)]
        lines = [ln for ln in self._plot_lines()
                 if 'load "' not in ln and 'save "' not in ln]
        out = []
        for line in lines:
            if line.strip() == "Ok":
                break
            out.append(line)
        while out and not out[0]:
            out.pop(0)
        while out and not out[-1]:
            out.pop()
        return out
