#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a numbered BASIC program from virtual CAS2 tape on the built ROM.

COM1 writes are captured by the Unicorn bench UART and saved as text.
"""
import argparse
import ctypes
import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "pc98-basic"))
sys.path.insert(0, os.path.join(ROOT, "bios", "basic", "tools"))
sys.path.insert(0, os.path.dirname(__file__))
from pc98_basic import COLS, ROWS, Machine, key_bytes, load_banks

# Import the project tokenizer by path: stdlib tokenize is pulled in by
# modules such as concurrent.futures/traceback, and `from tokenize`
# would then return the stdlib generator instead of this one.
_TOKENIZER_PATH = os.path.join(ROOT, "bios", "basic", "tools", "tokenize.py")
_TOKENIZER_MODULE = "pc98basic_tokenize"


def _load_tokenizer():
    module = sys.modules.get(_TOKENIZER_MODULE)
    if module is None:
        spec = importlib.util.spec_from_file_location(
            _TOKENIZER_MODULE, _TOKENIZER_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules[_TOKENIZER_MODULE] = module
        spec.loader.exec_module(module)
    return module


tokenize = _load_tokenizer().tokenize

# The ROM regression pass runs best on the C machine of the genuine-diff
# rig (unicorn-harness/diff/unicorn_pc98_c.c): the whole port/VRAM/INT
# hot path is C instead of a Python hook.  The standalone Python model is
# the reference and the fallback; PC98_BASIC_MACHINE=python forces it.
_DIFF_DIR = os.path.join(ROOT, "unicorn-harness", "diff")
_C_LIB_PATH = os.path.join(_DIFF_DIR, "libunicorn_pc98.so")
_c_lib = None
_c_lib_tried = False


def _load_c_lib():
    """Load (or build on demand) the C machine, or return None."""
    global _c_lib, _c_lib_tried
    if _c_lib_tried:
        return _c_lib
    _c_lib_tried = True
    if not sys.platform.startswith(("linux", "darwin")):
        return None
    try:
        import unicorn
        pkg = os.path.dirname(unicorn.__file__)
        for name in ("libunicorn.so.2", "libunicorn.so"):
            path = os.path.join(pkg, "lib", name)
            if os.path.exists(path):
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
                break
        src = os.path.join(_DIFF_DIR, "unicorn_pc98_c.c")
        if (not os.path.exists(_C_LIB_PATH)
                or os.path.getmtime(_C_LIB_PATH) < os.path.getmtime(src)):
            subprocess.run(
                ["make", "-C", _DIFF_DIR, "PYTHON=" + sys.executable,
                 os.path.basename(_C_LIB_PATH)],
                check=False, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        if not os.path.exists(_C_LIB_PATH):
            return None
        lib = ctypes.CDLL(_C_LIB_PATH)
    except OSError:
        return None
    lib.gr_create.restype = ctypes.c_void_p
    lib.gr_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                              ctypes.c_uint32]
    lib.gr_destroy.restype = None
    lib.gr_destroy.argtypes = [ctypes.c_void_p]
    lib.gr_boot_regs.restype = None
    lib.gr_boot_regs.argtypes = [ctypes.c_void_p]
    lib.gr_set_window.restype = None
    lib.gr_set_window.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.gr_run_at.restype = None
    lib.gr_run_at.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                              ctypes.c_uint32, ctypes.c_uint32]
    lib.gr_slice.restype = None
    lib.gr_slice.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_wait_screen.restype = ctypes.c_int
    lib.gr_wait_screen.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32]
    lib.gr_type_makes.restype = None
    lib.gr_type_makes.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                  ctypes.c_uint32, ctypes.c_uint32]
    lib.gr_set_tape.restype = None
    lib.gr_set_tape.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                ctypes.c_uint32]
    lib.gr_set_com_rx.restype = None
    lib.gr_set_com_rx.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                  ctypes.c_uint32]
    lib.gr_get_com_tx.restype = ctypes.c_uint32
    lib.gr_get_com_tx.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                  ctypes.c_uint32]
    lib.gr_clear_com_tx.restype = None
    lib.gr_clear_com_tx.argtypes = [ctypes.c_void_p]
    lib.gr_mem_write.restype = None
    lib.gr_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
    lib.gr_mem_read.restype = None
    lib.gr_mem_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                ctypes.c_char_p, ctypes.c_uint32]
    lib.gr_read_gvram.restype = ctypes.c_uint32
    lib.gr_read_gvram.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                  ctypes.c_char_p, ctypes.c_uint32]
    lib.gr_err_count.restype = ctypes.c_uint64
    lib.gr_err_count.argtypes = [ctypes.c_void_p]
    lib.gr_port_log_count.restype = ctypes.c_uint32
    lib.gr_port_log_count.argtypes = [ctypes.c_void_p]
    lib.gr_port_log_copy.restype = ctypes.c_uint32
    lib.gr_port_log_copy.argtypes = [ctypes.c_void_p,
                                     ctypes.POINTER(ctypes.c_uint32),
                                     ctypes.c_uint32]
    lib.gr_set_80col.restype = None
    lib.gr_set_80col.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _c_lib = lib
    return _c_lib


class CMachine:
    """The pc98_basic.Machine surface on the C genuine-diff machine."""

    def __init__(self, banks, cmt_stream=b""):
        lib = _load_c_lib()
        if lib is None:
            raise RuntimeError("libunicorn_pc98.so is unavailable")
        self._lib = lib
        image = b"".join(bytes(b) for b in banks)
        blank = b"\xff\xff\xff\xff"
        self._sess = lib.gr_create(image, blank, len(blank))
        if not self._sess:
            raise RuntimeError("unicorn_pc98_c: gr_create failed")
        self.kbd_rx = bytearray()
        self._serial_rx = b""
        # The C screen decoder auto-detects 40/80 columns from
        # [0A74h]; the regressions run the 80-column configuration.
        lib.gr_set_80col(self._sess, 1)
        if cmt_stream:
            lib.gr_set_tape(self._sess, bytes(cmt_stream), len(cmt_stream))

    @property
    def serial_rx(self):
        return self._serial_rx

    @serial_rx.setter
    def serial_rx(self, value):
        data = bytes(value or b"")
        self._serial_rx = data
        self._lib.gr_set_com_rx(self._sess, data, len(data))

    @property
    def serial_tx(self):
        lib = self._lib
        n = lib.gr_get_com_tx(self._sess, None, 0)
        if not n:
            return b""
        buf = ctypes.create_string_buffer(n)
        lib.gr_get_com_tx(self._sess, buf, n)
        return buf.raw

    @property
    def port_log(self):
        lib = self._lib
        n = lib.gr_port_log_count(self._sess)
        if not n:
            return []
        buf = (ctypes.c_uint32 * n)()
        lib.gr_port_log_copy(self._sess, buf, n)
        return [((entry >> 16) & 0xFFFF, entry & 0xFF) for entry in buf]

    @property
    def errors(self):
        return self._lib.gr_err_count(self._sess)

    def start(self):
        lib = self._lib
        lib.gr_boot_regs(self._sess)
        lib.gr_set_window(self._sess, 4)
        lib.gr_run_at(self._sess, 0xFFFF, 0x0000, 200000)
        if not lib.gr_wait_screen(self._sess, b"How many files", 5000):
            raise RuntimeError("files prompt never appeared\n"
                               + self.screen_text())

    def run_slice(self, count=60000):
        self._lib.gr_slice(self._sess, count)

    def inject_irq1(self):
        if not self.kbd_rx:
            return False
        data = bytes(self.kbd_rx)
        self.kbd_rx.clear()
        self._lib.gr_type_makes(self._sess, data, len(data), 1)
        return True

    def text_region(self):
        buf = ctypes.create_string_buffer(0x4000)
        self._lib.gr_mem_read(self._sess, 0xA0000, buf, 0x4000)
        return buf.raw

    def screen_text(self):
        raw = self.text_region()
        lines = []
        for row in range(ROWS):
            lines.append("".join(
                chr(raw[(row * COLS + col) * 2])
                if 0x20 <= raw[(row * COLS + col) * 2] < 0x7F else " "
                for col in range(COLS)))
        return "\n".join(lines)

    def plane(self, index):
        buf = ctypes.create_string_buffer(0x8000)
        n = self._lib.gr_read_gvram(self._sess, index, buf, 0x8000)
        return buf.raw[:n]

    def close(self):
        if getattr(self, "_sess", None):
            self._lib.gr_destroy(self._sess)
            self._sess = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


def machine_backend():
    return os.environ.get("PC98_BASIC_MACHINE", "auto").strip().lower()


def make_machine(banks, cmt_stream=b""):
    choice = machine_backend()
    if choice in ("auto", "c") and _load_c_lib() is not None:
        return CMachine(banks, cmt_stream)
    if choice == "c":
        raise RuntimeError("PC98_BASIC_MACHINE=c but libunicorn_pc98.so "
                           "is unavailable")
    return Machine(banks, cmt_stream)


def frame_cas2(source, name="TEST"):
    image = tokenize(source)
    return b"\xd3" * 10 + name.encode("ascii")[:6].ljust(6, b"\0") + image + b"\x1a\0\0\0\0"


def serialise_source(source):
    """Route ordinary PRINT statements to COM1 for regression cases."""
    lines = source.splitlines()
    if not lines:
        return source
    if not any('OPEN "COM1:"' in line.upper() for line in lines):
        numbered = [int(line.split(None, 1)[0]) for line in lines if line.split() and line.split(None, 1)[0].isdigit()]
        if not numbered:
            raise ValueError("expected numbered BASIC source")
        first_no = min(numbered)
        if first_no == 0:
            raise ValueError("cannot prepend serial OPEN before line 0")
        lines.insert(0, '%d OPEN "COM1:" AS #1' % (first_no - 1))
    out_lines = []
    for line in lines:
        out, i, quoted = [], 0, False
        upper = line.upper()
        while i < len(line):
            ch = line[i]
            if ch == '"':
                quoted = not quoted
                out.append(ch); i += 1; continue
            if not quoted:
                if ch == "'":
                    out.append(line[i:]); break
                if upper.startswith("REM", i) and (i + 3 == len(line) or not (line[i + 3].isalnum() or line[i + 3] in "$.")):
                    out.append(line[i:]); break
                if upper.startswith("DATA", i) and (i + 4 == len(line) or not (line[i + 4].isalnum() or line[i + 4] in "$.")):
                    out.append(line[i:]); break
                if upper.startswith("PRINT", i) and (i + 5 == len(line) or not (line[i + 5].isalnum() or line[i + 5] in "$.")):
                    out.append("PRINT")
                    i += 5
                    j = i
                    while j < len(line) and line[j].isspace(): j += 1
                    if j >= len(line) or line[j] != '#': out.append(" #1,")
                    continue
                if ch == '?':
                    out.append("PRINT #1,"); i += 1; continue
            out.append(ch); i += 1
        out_lines.append("".join(out))
    return "\n".join(out_lines)


def run_program(banks, source, execute=True, timeout_slices=500,
                serial_in=None, done=None, min_slices=0):
    machine = make_machine(banks, frame_cas2(source))
    if serial_in:
        machine.serial_rx = bytearray(serial_in)
    machine.start()
    type_line(machine, "0\r")
    type_line(machine, 'LOAD "CAS2:TEST"%s\r' % (",R" if execute else ""))
    for i in range(timeout_slices):
        machine.run_slice(120000)
        if done is not None and i + 1 >= min_slices and done(machine):
            break
    return machine


def type_line(machine, line):
    for ch in line:
        codes = key_bytes(ch)
        if not codes:
            raise ValueError("unsupported keyboard character %r" % ch)
        for code in codes:
            machine.kbd_rx.append(code)
            machine.inject_irq1()
            machine.run_slice(120000)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="numbered BASIC source file")
    ap.add_argument("--expect", required=True, help="expected serial text file")
    ap.add_argument("--output", required=True, help="captured serial text output")
    ap.add_argument("--banks", default=os.path.join(ROOT, "dist", "banks"))
    args = ap.parse_args()
    with open(args.source, encoding="latin-1") as f:
        source = f.read()
    with open(args.expect, encoding="utf-8", newline="") as f:
        if args.expect.endswith(".json"):
            expected = json.load(f)["output"]
        else:
            expected = f.read()
    # The BASIC prompt is line-oriented. LOAD,R executes the virtual tape image.
    machine = run_program(load_banks(args.banks), source)
    actual = bytes(machine.serial_tx).decode("ascii", "replace")
    with open(args.output, "w", encoding="ascii", newline="") as f:
        f.write(actual)
    sys.stdout.write(actual)
    if actual.replace("\r\n", "\n") != expected.replace("\r\n", "\n"):
        print("serial output mismatch: expected %r, got %r" % (expected, actual), file=sys.stderr)
        print("guest screen:\n%s" % machine.screen_text(), file=sys.stderr)
        if machine.errors: print("guest exceptions: %d" % machine.errors, file=sys.stderr)
        return 1
    print("serial output matched %s" % args.expect)
    return 0


if __name__ == "__main__":
    sys.exit(main())
