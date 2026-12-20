#!/usr/bin/env python3
"""End-to-end headless verification for Clean-Room DISK-BASIC (.fdi)."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

import unicorn
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_IP

ROOT = Path(__file__).resolve().parents[2]
LIB_PATH = ROOT / "unicorn-harness" / "core" / "libunicorn_pc98.so"
ROM_DIR = ROOT / "dist" / "roms"
FDI_PATH = ROOT / "disk-basic" / "disk-basic.fdi"

KEYMAP = {
    "0": 0x0A, "1": 0x01, "2": 0x02, "3": 0x03, "4": 0x04,
    "5": 0x05, "6": 0x06, "7": 0x07, "8": 0x08, "9": 0x09,
    "a": 0x1D, "b": 0x2D, "c": 0x2B, "d": 0x1F, "e": 0x12,
    "f": 0x20, "g": 0x21, "h": 0x22, "i": 0x17, "j": 0x23,
    "k": 0x24, "l": 0x25, "m": 0x2F, "n": 0x2E, "o": 0x18,
    "p": 0x19, "q": 0x10, "r": 0x13, "s": 0x1E, "t": 0x14,
    "u": 0x16, "v": 0x2C, "w": 0x11, "x": 0x2A, "y": 0x15,
    "z": 0x29, ".": 0x31, " ": 0x34, "\n": 0x1C,
}


def load_lib() -> ctypes.CDLL:
    uni_lib = Path(unicorn.__file__).resolve().parent / "lib" / "libunicorn.so.2"
    ctypes.CDLL(str(uni_lib), mode=ctypes.RTLD_GLOBAL)
    lib = ctypes.CDLL(str(LIB_PATH))
    lib.pc98_create_standalone.argtypes = [ctypes.c_void_p]
    lib.pc98_create_standalone.restype = ctypes.c_void_p
    lib.pc98_destroy.argtypes = [ctypes.c_void_p]
    lib.pc98_load_bank.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_load_font.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_fdc_load_fdi.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_fdc_load_fdi.restype = ctypes.c_int
    lib.pc98_mem_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_run.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]
    lib.pc98_kbd_push.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    lib.pc98_reg_read.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint32)]
    lib.pc98_render_tvram_ascii.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    return lib


def get_reg(lib: ctypes.CDLL, m: int, reg: int) -> int:
    v = ctypes.c_uint32()
    lib.pc98_reg_read(m, reg, ctypes.byref(v))
    return v.value


def rmem(lib: ctypes.CDLL, m: int, phys: int, n: int) -> bytes:
    buf = ctypes.create_string_buffer(n)
    lib.pc98_mem_read(m, phys, buf, n)
    return buf.raw


def get_tvram(lib: ctypes.CDLL, m: int) -> str:
    buf = ctypes.create_string_buffer(2001)
    lib.pc98_render_tvram_ascii(m, buf, 2001)
    raw = buf.value.decode("ascii", "replace")
    return "\n".join(raw[r * 80 : (r + 1) * 80].rstrip() for r in range(25))


def send(lib: ctypes.CDLL, m: int, text: str) -> str:
    buf = bytearray()
    for ch in text:
        if ch == '"':
            buf.extend([0x70, 0x02, 0x82, 0xF0])
        elif ch == "!":
            buf.extend([0x70, 0x01, 0x81, 0xF0])
        else:
            sc = KEYMAP[ch.lower()]
            buf.extend([sc, sc | 0x80])
    lib.pc98_kbd_push(m, bytes(buf), len(buf))
    for _ in range(max(24, len(text) * 4)):
        lib.pc98_run(m, get_reg(lib, m, UC_X86_REG_CS), get_reg(lib, m, UC_X86_REG_IP), 5_000_000)
    return get_tvram(lib, m)


def main() -> int:
    lib = load_lib()
    m = lib.pc98_create_standalone(None)
    try:
        for i in range(8):
            data = (ROM_DIR / f"pc98bank{i}.bin").read_bytes()
            lib.pc98_load_bank(m, i, data, len(data))
        font = (ROM_DIR / "pc98font.bin").read_bytes()
        lib.pc98_load_font(m, font, len(font))
        fdi = FDI_PATH.read_bytes()
        assert lib.pc98_fdc_load_fdi(m, fdi, len(fdi)) == 0, "FDI load failed"

        lib.pc98_run(m, 0xF800, 0x0000, 20_000_000)
        assert rmem(lib, m, 0x318, 4) == bytes.fromhex("08000012"), "IVT[C6h] not registered"

        tv = send(lib, m, "\n")
        assert "Clean-Room DISK-BASIC Ver 0.1.0" in tv, f"Missing credit banner:\n{tv}"

        tv = send(lib, m, "files\n")
        for expected in ("HELLO .BAS", "DEMO  .BAS", "README.TXT"):
            assert expected in tv, f"Missing {expected} in FILES:\n{tv}"

        tv = send(lib, m, 'load "hello.bas"\n')
        tv = send(lib, m, "run\n")
        assert "HELLO FROM CLEAN-ROOM DISK-BASIC!" in tv, f"HELLO.BAS failed:\n{tv}"

        send(lib, m, "new\n")
        send(lib, m, '10 print "saved ok!"\n')
        send(lib, m, 'save "test.bas"\n')
        tv = send(lib, m, "files\n")
        assert "TEST  .BAS" in tv, f"TEST.BAS missing after SAVE:\n{tv}"

        send(lib, m, "new\n")
        tv = send(lib, m, "list\n")
        assert "list\nOk" in tv, f"NEW did not clear program:\n{tv}"

        send(lib, m, 'load "test.bas"\n')
        tv = send(lib, m, "run\n")
        assert 'load "test.bas"\nOk\nrun\nsaved ok!' in tv, f"Reloaded TEST.BAS did not print:\n{tv}"

        send(lib, m, 'name "test.bas" as "ren.bas"\n')
        tv = send(lib, m, "files\n")
        last_files = tv.split("files\n")[-1]
        assert "REN   .BAS" in last_files and "TEST  .BAS" not in last_files, f"NAME failed:\n{tv}"

        send(lib, m, 'kill "ren.bas"\n')
        tv = send(lib, m, "files\n")
        last_files = tv.split("files\n")[-1]
        assert "REN   .BAS" not in last_files, f"KILL failed:\n{tv}"

        print("PASS: boot, banner, FILES, LOAD, RUN, NEW, SAVE, NAME, KILL")
        return 0
    finally:
        lib.pc98_destroy(m)


if __name__ == "__main__":
    sys.exit(main())
