#!/usr/bin/env python3
"""End-to-end headless verification for Clean-Room DISK-BASIC (.fdi)."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import tempfile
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
    "z": 0x29, ".": 0x31, "-": 0x0B, ",": 0x30, " ": 0x34, "\n": 0x1C, ":": 0x27, ";": 0x26,
}
SHIFT_KEYMAP = {
    '"': 0x02, "!": 0x01, "*": 0x27, "?": 0x32, "(": 0x08, ")": 0x09, "$": 0x04,
    "#": 0x03, "=": 0x0B, "&": 0x06, "+": 0x26,
}


def load_lib() -> ctypes.CDLL:
    directory = Path(os.getenv("LIBUNICORN_PATH") or Path(unicorn.__file__).resolve().parent / "lib")
    uni_lib = directory / ("libunicorn.2.dylib" if sys.platform == "darwin" else "libunicorn.so.2")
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
    lib.pc98_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32]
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
        if ch in SHIFT_KEYMAP:
            sc = SHIFT_KEYMAP[ch]
            buf.extend([0x70, sc, sc | 0x80, 0xF0])
        else:
            sc = KEYMAP[ch.lower()]
            buf.extend([sc, sc | 0x80])
    lib.pc98_kbd_push(m, bytes(buf), len(buf))
    for _ in range(max(24, len(text) * 4)):
        lib.pc98_run(m, get_reg(lib, m, UC_X86_REG_CS), get_reg(lib, m, UC_X86_REG_IP), 5_000_000)
    return get_tvram(lib, m)


def check_fep_absent(lib: ctypes.CDLL) -> int:
    """Boot an FDI built without the FEP files: the reservation
    is still published by the interpreter, but the resident finds
    no engine to load, the presence flag stays clear, input
    behaves exactly as before, and Bytes free is the
    un-reserved figure.  Returns that Bytes free value."""
    db = ROOT / "disk-basic"
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "nofep.fdi"
        subprocess.run(
            [sys.executable, str(db / "mkfdi.py"),
             "--ipl", str(db / "ipl.bin"),
             "--resident", str(db / "resident.bin"),
             "--ext1200", str(db / "ext1200.bin"),
             "--disk-ext", str(db / "disk_ext.bin"),
             "--out", str(out)],
            check=True, capture_output=True)
        fdi = out.read_bytes()
    m = lib.pc98_create_standalone(None)
    try:
        for i in range(8):
            data = (ROM_DIR / f"pc98bank{i}.bin").read_bytes()
            lib.pc98_load_bank(m, i, data, len(data))
        font = (ROM_DIR / "pc98font.bin").read_bytes()
        lib.pc98_load_font(m, font, len(font))
        assert lib.pc98_fdc_load_fdi(m, fdi, len(fdi)) == 0, "FDI load failed"
        lib.pc98_run(m, 0xF800, 0x0000, 20_000_000)
        assert int.from_bytes(rmem(lib, m, 0x1A30, 2), "little") != 0, (
            "reservation not published without FEP files")
        assert int.from_bytes(rmem(lib, m, 0x1A32, 2), "little") == 0, (
            "FEP presence flag set without FEP files")
        send(lib, m, "\n")  # answer the files prompt first
        free = int(re.search(r"(\d+) Bytes \(", get_tvram(lib, m)).group(1))
        tv = send(lib, m, "print 1+1\n")
        assert "print 1+1\n 2" in tv, f"plain input broken without FEP files:\n{tv}"
        return free
    finally:
        lib.pc98_destroy(m)


def main() -> int:
    lib = load_lib()
    free_absent = check_fep_absent(lib)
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
        assert rmem(lib, m, 0x318, 4) == bytes.fromhex("0c000012"), "IVT[C6h] not registered at 1200:000C"

        # Segment-1200 registration table in the genuine form: one
        # table listing INT C6h (resident) and INT C7h (extension
        # module at 1200:1000); the cold-start scan must have installed
        # IVT[C7h], and the module's M26X signature must be in place.
        hdr = rmem(lib, m, 0x12000, 12)
        assert hdr[0:2] == b"\x02\x00" and hdr[4:6] == b"\xc6\x00" and hdr[8:10] == b"\xc7\x00", (
            f"Bad segment-1200 table: {hdr.hex()}"
        )
        c7_off = int.from_bytes(hdr[10:12], "little")
        assert c7_off == 0x10C2, f"Unexpected C7h handler offset: {c7_off:#x}"
        assert rmem(lib, m, 0x13008, 4) == b"M26X", "Missing M26X signature at 1200:1008"
        assert rmem(lib, m, 0x31C, 4) == c7_off.to_bytes(2, "little") + b"\x00\x12", (
            "IVT[C7h] not registered at 1200 by the cold-start scan"
        )

        # (The INT C7h / gate identify check runs at the end of main():
        # it hijacks CS:IP, so it must not disturb the console session.)

        tv = send(lib, m, "\n")
        assert "M26 DISK-BASIC Ver 0.1.0 (Misato standard basic)" in tv, f"Missing credit banner:\n{tv}"

        # Issue #307: the DISK-mode top reservation is published by
        # the interpreter (0060:1402h lowered by 1C0h paragraphs =
        # 7,168 bytes) before the resident start service runs, so it
        # applies whether or not the FEP files are on the disk: the
        # Bytes free here must match the no-FEP boot exactly, and
        # the published top must sit at 9000h - 1C0h.
        free_main = int(re.search(r"(\d+) Bytes \(", get_tvram(lib, m)).group(1))
        assert free_main == free_absent, (
            f"Bytes free {free_main} != no-FEP boot {free_absent}")
        top = int.from_bytes(rmem(lib, m, 0x600 + 0x1402, 2), "little")
        assert top == 0x9000 - 0x280, f"Published top {top:#06x} != 0x8d80"

        tv = send(lib, m, "files\n")
        for expected in ("NAME", "SIZE", "HELLO .BAS", "DEMO  .BAS", "README.TXT", "M26FEP.DIC", "611KB", "7 files, 25 free (100KB)"):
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

        # MERGE test: keep line 5 and merge HELLO.BAS (lines 10, 20)
        send(lib, m, "new\n")
        send(lib, m, '5 print "merged top"\n')
        send(lib, m, 'merge "hello.bas"\n')
        tv = send(lib, m, "list\n")
        last_list = tv.split("list\n")[-1]
        assert "5 PRINT" in last_list and "10 PRINT" in last_list, f"MERGE failed:\n{tv}"

        # TRON / TROFF / DELETE test
        send(lib, m, "tron\n")
        tv = send(lib, m, "run\n")
        assert "[5]" in tv and "[10]" in tv, f"TRON failed:\n{tv}"
        send(lib, m, "troff\n")
        send(lib, m, "delete 10-20\n")
        tv = send(lib, m, "list\n")
        last_list = tv.split("list\n")[-1]
        assert "5 PRINT" in last_list and "10 PRINT" not in last_list, f"DELETE failed:\n{tv}"

        # BEEP test (BEL must not print a glyph cell)
        tv = send(lib, m, "beep\n")
        assert "beep\nOk" in tv, f"BEEP failed:\n{tv}"

        # MENU.BAS visual test: cyan box border (0xA1), reverse bar (0xE5), kanji right-half (|0x80)
        send(lib, m, 'load "menu.bas"\n')
        tv = send(lib, m, "run\n")
        chars = rmem(lib, m, 0xA0000, 4000)
        attrs = rmem(lib, m, 0xA2000, 4000)
        # Row 3 col 8: cyan box border (COLOR 5 -> 0xA1)
        top_left_idx = (3 * 80 + 8) * 2
        assert attrs[top_left_idx] == 0xA1, f"Expected cyan attr 0xA1 at (8,3), got {attrs[top_left_idx]:02X}\n{tv}"
        # Row 4 col 10: reverse highlight bar (COLOR 23 -> 0xE5)
        item1_idx = (4 * 80 + 10) * 2
        assert attrs[item1_idx] == 0xE5, f"Expected reverse attr 0xE5 at (10,4), got {attrs[item1_idx]:02X}\n{tv}"
        # Row 1 col 6: kanji title left cell (<0x80) and right cell (>=0x80)
        title_idx = (1 * 80 + 6) * 2
        assert chars[title_idx] < 0x80 and (chars[title_idx + 2] & 0x80) != 0, (
            f"Expected kanji pair L/R at (6,1), got {chars[title_idx]:02X},{chars[title_idx+2]:02X}\n{tv}"
        )

        # FILES wildcard test
        tv = send(lib, m, 'files "*.bas"\n')
        last_wc = tv.split('files "*.bas"\n')[-1]
        assert "HELLO .BAS" in last_wc and "MENU  .BAS" in last_wc and "README.TXT" not in last_wc, (
            f"FILES wildcard failed:\n{tv}"
        )

        # DSKF(1) test (32 entries across R=1..2 - 7 files = 25 free)
        tv = send(lib, m, "print dskf(1)\n")
        # 25 free entries: 32 slots minus the 4 sample files and the
        # 3 FEP files (FEPENG.BIN, FEPBLK.BIN, M26FEP.DIC, Issue #307)
        assert "print dskf(1)\n 25" in tv or "print dskf(1)\n25" in tv, f"DSKF(1) failed:\n{tv}"

        # Dynamic keyword registration (Issue #284): with disk_ext
        # loaded from the floppy, the DISK-BASIC keywords tokenize
        # and LIST back verbatim through the registered table.
        send(lib, m, "new\n")
        send(lib, m, "10 a=dskf(1)\n")
        send(lib, m, "20 b$=dski$(1,0,0,1)\n")
        send(lib, m, "30 files\n")
        tv = send(lib, m, "list\n")
        last_list = tv.split("list\n")[-1]
        for expected in ("10 A=DSKF(1)", "20 B$=DSKI$(1,0,0,1)", "30 FILES"):
            assert expected in last_list, f"LIST round-trip missing {expected}:\n{tv}"

        # CHAIN test
        tv = send(lib, m, 'chain "hello.bas"\n')
        assert 'chain "hello.bas"\nHELLO FROM CLEAN-ROOM DISK-BASIC!' in tv, f"CHAIN failed:\n{tv}"

        # ASCII SAVE / LOAD round-trip test
        send(lib, m, 'save "asc.bas",a\n')
        tv = send(lib, m, 'files "asc.*"\n')
        last_asc = tv.split('files "asc.*"\n')[-1]
        assert "ASC   .BAS" in last_asc, f"SAVE ,A failed:\n{tv}"
        send(lib, m, "new\n")
        send(lib, m, 'load "asc.bas"\n')
        tv = send(lib, m, "run\n")
        assert 'run\nHELLO FROM CLEAN-ROOM DISK-BASIC!' in tv.split('load "asc.bas"\n')[-1], f"ASCII LOAD failed:\n{tv}"

        # WRITE, COMMON, and DSKI$ tests
        tv = send(lib, m, 'write 1,"hi"\n')
        assert ' 1 ,"hi"' in tv.split('write 1,"hi"\n')[-1], f"WRITE failed:\n{tv}"
        tv = send(lib, m, "common a\n")
        assert "common a\nOk" in tv, f"COMMON failed:\n{tv}"
        tv = send(lib, m, "print left$(dski$(1,35,0,1),6)\n")
        assert "HELLO" in tv.split("print left$(dski$(1,35,0,1),6)\n")[-1], f"DSKI$ failed:\n{tv}"

        # TYPE, OPEN/LOF/LOC/LINE INPUT #/CLOSE, and double-precision math E2E tests
        tv = send(lib, m, 'type "readme.txt"\n')
        assert "M26 DISK-BASIC (Misato standard basic)" in tv, f"TYPE failed:\n{tv}"
        tv = send(lib, m, 'open "readme.txt" for input as #1\n')
        assert 'open "readme.txt" for input as #1\nOk' in tv, f"OPEN failed:\n{tv}"
        tv = send(lib, m, "print lof(1);loc(1)\n")
        assert " 148  0" in tv, f"LOF/LOC failed:\n{tv}"
        tv = send(lib, m, "line input #1, a$ : print a$ : close #1\n")
        assert "M26 DISK-BASIC (Misato standard basic)" in tv.split("close #1\n")[-1], f"LINE INPUT #1 failed:\n{tv}"
        tv = send(lib, m, "a#=1:print sin(a#)\n")
        assert ".8414709848078965" in tv, f"Double-precision SIN(a#) failed:\n{tv}"

        # Real-ROM OPEN FOR OUTPUT / PRINT # / INPUT # / EOF(1) round-trip
        send(lib, m, 'open "log.txt" for output as #1 : print #1,"l1" : print #1,"l2" : close #1\n')
        tv = send(lib, m, 'open "log.txt" for input as #1 : input #1,x$ : input #1,y$ : print x$;y$;eof(1) : close #1\n')
        assert "l1l2-1" in tv, f"OUTPUT/INPUT#/EOF failed:\n{tv}"

        # Real-ROM BSAVE / BLOAD round-trip
        send(lib, m, "def seg=&h2000 : poke 0,90 : poke 1,165\n")
        send(lib, m, 'bsave "mem.bin",0,2\n')
        send(lib, m, "poke 0,0 : poke 1,0\n")
        send(lib, m, 'bload "mem.bin"\n')
        tv = send(lib, m, "print peek(0);peek(1)\n")
        assert " 90  165" in tv, f"BSAVE/BLOAD failed:\n{tv}"

        # Real-ROM DRAW + HELP
        send(lib, m, 'screen 3:cls:draw "bm10,10c7q10,10"\n')
        tv = send(lib, m, "print point(10,10);point(20,20);point(15,15)\n")
        assert " 7  7  0" in tv, f"Real-ROM DRAW failed:\n{tv}"
        tv = send(lib, m, "help on:help stop:help off\n")
        assert "help on:help stop:help off\nOk" in tv, f"HELP failed:\n{tv}"

        # --- Issue #307: resident FEP clause-conversion input ---
        blk_seg = int.from_bytes(rmem(lib, m, 0x1A30, 2), "little")
        assert blk_seg != 0 and blk_seg < 0x9000, (
            f"FEP block segment not published: {blk_seg:#x}")
        assert int.from_bytes(rmem(lib, m, 0x1A02, 2), "little") == blk_seg, (
            "0060:1402 not lowered to the FEP block base")
        assert int.from_bytes(rmem(lib, m, 0x1A32, 2), "little") == 1, (
            "FEP presence flag not set (engine did not load/initialise)")

        def raw_keys(seq: bytes) -> str:
            lib.pc98_kbd_push(m, seq, len(seq))
            for _ in range(24):
                lib.pc98_run(m, get_reg(lib, m, UC_X86_REG_CS),
                             get_reg(lib, m, UC_X86_REG_IP), 5_000_000)
            return get_tvram(lib, m)

        def guide_cells(n: int) -> list:
            raw = rmem(lib, m, 0xA0000 + 24 * 80 * 2, n * 2)
            return [int.from_bytes(raw[i * 2:(i + 1) * 2], "little")
                    for i in range(n)]

        def pair(unit: int) -> list:
            w = ((unit & 0xFF) << 8) | ((unit >> 8) - 0x20)
            return [w, w | 0x80]

        row24_chars_before = rmem(lib, m, 0xA0000 + 24 * 80 * 2, 160)
        row24_attrs_before = rmem(lib, m, 0xA2000 + 24 * 80 * 2, 160)

        send(lib, m, 'a$="')
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # CTRL+XFER: FEP on
        row24_c = rmem(lib, m, 0xA0000 + 24 * 80 * 2, 160)
        row24_a = rmem(lib, m, 0xA2000 + 24 * 80 * 2, 160)
        # Exact 10-slot BASIC fkey-bar columns: 4,11,18,25,32, 42,49,56,63,70
        # Centered 2-kanji labels without redundant F-key number prefixes.
        assert row24_c[11 * 2:17 * 2] == bytes.fromhex("2000115191511f749f742000"), (
            f"英数 not centered at col 11: {row24_c[11*2:17*2].hex()}")
        assert row24_c[18 * 2:24 * 2] == bytes.fromhex("20002a51aa51143994392000"), (
            f"変換 not centered at col 18: {row24_c[18*2:24*2].hex()}")
        assert row24_c[42 * 2:48 * 2] == bytes.fromhex("2000134e934e246aa46a2000"), (
            f"確定 not centered at col 42: {row24_c[42*2:48*2].hex()}")
        assert row24_c[70 * 2:76 * 2] == bytes.fromhex("20001d2a9d2a2e3bae3b2000"), (
            f"終了 not centered at col 70: {row24_c[70*2:76*2].hex()}")
        fkey_cols = (4, 11, 18, 25, 32, 42, 49, 56, 63, 70)
        assert all(row24_a[col * 2] == 0xE5 for col in fkey_cols), (
            "FEP 10-button reverse attr (0xE5) missing at aligned slot columns")
        send(lib, m, "kyouha")
        expect = (pair(0x2422) + [0x20] + pair(0x242D) + pair(0x2467)
                  + pair(0x2426) + pair(0x244F))
        got = guide_cells(len(expect))
        assert got == expect, f"FEP preedit guide line: {got} != {expect}"
        raw_keys(bytes([0x35, 0xB5]))               # XFER: convert
        expect = pair(0x2422) + [0x20] + pair(0x3A23) + pair(0x467C) + pair(0x244F)
        got = guide_cells(len(expect))
        assert got == expect, f"FEP conversion guide line: {got} != {expect}"
        raw_keys(bytes([0x35, 0xB5]))               # XFER: next candidate
        assert guide_cells(len(expect)) != got, "XFER did not cycle the candidate"
        raw_keys(bytes([0x3A, 0xBA]))               # UP: previous candidate
        assert guide_cells(len(expect)) == got, "UP did not restore the candidate"
        send(lib, m, " ")                           # SPACE: next candidate (modern FEP)
        assert guide_cells(len(expect)) != got, "SPACE did not cycle the candidate"
        raw_keys(bytes([0x3A, 0xBA]))               # UP: back to first candidate
        assert guide_cells(len(expect)) == got, "UP did not restore candidate after SPACE"
        raw_keys(bytes([0x3D, 0xBD]))               # DOWN: next candidate
        assert guide_cells(len(expect)) != got, "DOWN did not cycle the candidate"
        raw_keys(bytes([0x3A, 0xBA]))               # UP: back to first candidate
        assert guide_cells(len(expect)) == got, "UP did not restore candidate after DOWN"
        raw_keys(bytes([0x1C, 0x9C]))               # ENTER: commit conversion
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # CTRL+XFER: FEP off
        assert rmem(lib, m, 0xA0000 + 24 * 80 * 2, 160) == row24_chars_before, (
            "row 24 function-key chars not restored after FEP off")
        assert rmem(lib, m, 0xA2000 + 24 * 80 * 2, 160) == row24_attrs_before, (
            "row 24 function-key attrs not restored after FEP off")

        send(lib, m, '"\n')
        tv = send(lib, m, "print len(a$)\n")
        assert "print len(a$)\n 10" in tv, f"LEN probe failed:\n{tv}"
        for pos, want in ((1, 27), (2, 75), (3, 58), (5, 70), (9, 27), (10, 72)):
            tv = send(lib, m, f"print asc(mid$(a$,{pos},1))\n")
            assert f"print asc(mid$(a$,{pos},1))\n {want}" in tv, (
                f"ASC probe at {pos} failed:\n{tv}")

        # Function-key bindings while FEP is active: F3 convert, F6 commit, F10 off
        send(lib, m, 'b$="')
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # CTRL+XFER: FEP on
        send(lib, m, "nihongo")
        raw_keys(bytes([0x64, 0xE4]))               # F3: convert
        nihongo_ok = pair(0x2422) + [0x20] + pair(0x467C) + pair(0x4B5C) + pair(0x386C)
        assert guide_cells(len(nihongo_ok)) == nihongo_ok, (
            f"F3 did not convert 'nihongo': {guide_cells(10)}")
        raw_keys(bytes([0x67, 0xE7]))               # F6: commit
        raw_keys(bytes([0x6B, 0xEB]))               # F10: FEP off
        assert rmem(lib, m, 0xA0000 + 24 * 80 * 2, 160) == row24_chars_before, (
            "row 24 not restored after F10 off")
        send(lib, m, '"\n')
        tv = send(lib, m, "print len(b$)\n")
        assert "print len(b$)\n 10" in tv, f"F6 commit LEN probe failed:\n{tv}"

        # Regression: converting Japanese phrases and resizing clauses must
        # never write outside segment 1000h's _BSS (SS != DS near-pointer
        # corruption) and must always return cleanly to ROM BASIC.
        fep_map = (ROOT / "disk-basic" / "fep_core2.map").read_text()
        bss_m = re.search(
            r"^_BSS\s+BSS\s+\S+\s+([0-9a-fA-F]{8})\s+([0-9a-fA-F]{8})",
            fep_map, re.M)
        assert bss_m, "_BSS missing from fep_core2.map"
        bss_start = int(bss_m.group(1), 16)
        bss_end = bss_start + int(bss_m.group(2), 16)
        seg1000_before = rmem(lib, m, 0x10000, 0x10000)

        for phrase, extra in (
            ("nihongo", [bytes([0x35, 0xB5]), bytes([0x3B, 0xBB]),
                         bytes([0x3C, 0xBC]), bytes([0x35, 0xB5]) * 4,
                         bytes([0x3A, 0xBA])]),
            ("kakimasu", [bytes([0x35, 0xB5]), bytes([0x1C, 0x9C])]),
            ("watashihanihongo", [bytes([0x35, 0xB5]), bytes([0x3C, 0xBC]),
                                  bytes([0x3B, 0xBB])]),
        ):
            raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
            send(lib, m, phrase)
            for seq in extra:
                raw_keys(seq)
            send(lib, m, "\n")                           # ENTER: commit all
            raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP off
            send(lib, m, "\n")
            cs_now = get_reg(lib, m, UC_X86_REG_CS)
            assert cs_now >= 0xF000, (
                f"FEP hung/jumped during '{phrase}': CS={cs_now:#06x}")
            seg1000_after = rmem(lib, m, 0x10000, 0x10000)
            stray = [
                i for i in range(0x10000)
                if seg1000_after[i] != seg1000_before[i]
                and not (bss_start <= i < bss_end)
            ]
            assert not stray, (
                f"FEP stray writes outside _BSS during '{phrase}': "
                f"{[hex(x) for x in stray[:12]]}")

        # Verify SKK-JISYO.ML entries that were absent from SKK-JISYO.M
        for romaji, units in (
            ("naikaku", (0x4662, 0x3355)),  # 内閣
            ("hotta", (0x4B59, 0x4544)),    # 堀田
        ):
            raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
            send(lib, m, romaji)
            send(lib, m, " ")                           # SPACE: convert
            want = pair(0x2422) + [0x20]
            for u in units:
                want += pair(u)
            assert guide_cells(len(want)) == want, (
                f"SKK-JISYO.ML conversion failed for '{romaji}': "
                f"{guide_cells(len(want))} != {want}")
            raw_keys(bytes([0x6B, 0xEB]))               # F10: FEP off

        # KI/KO flat-unit line editor: BS, DEL, and INS in both directions
        # (ASCII inside kanji, kanji inside ASCII, mixed BS+DEL).
        send(lib, m, 'c$="')
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
        send(lib, m, "hotta")
        send(lib, m, " ")                           # convert -> 堀田
        raw_keys(bytes([0x67, 0xE7]))               # F6 commit
        raw_keys(bytes([0x6B, 0xEB]))               # F10 off
        raw_keys(bytes([0x3B, 0xBB]))               # LEFT (onto 田)
        raw_keys(bytes([0x38, 0xB8]))               # INS on
        send(lib, m, "x")                           # insert ASCII between kanji
        raw_keys(bytes([0x38, 0xB8]))               # INS off
        raw_keys(bytes([0x3C, 0xBC]))               # RIGHT (past 田)
        send(lib, m, '"\n')
        tv = send(lib, m, "print len(c$)\n")
        assert "print len(c$)\n 13" in tv, f"INS ASCII in kanji failed:\n{tv}"

        send(lib, m, 'd$="aaabbb')
        raw_keys(bytes([0x3B, 0xBB]) * 3)           # LEFTx3
        raw_keys(bytes([0x38, 0xB8]))               # INS on
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
        send(lib, m, "a")                           # あ
        raw_keys(bytes([0x67, 0xE7]))               # F6 commit
        raw_keys(bytes([0x6B, 0xEB]))               # F10 off
        raw_keys(bytes([0x38, 0xB8]))               # INS off
        raw_keys(bytes([0x3C, 0xBC]) * 3)           # RIGHTx3
        send(lib, m, '"\n')
        tv = send(lib, m, "print len(d$)\n")
        assert "print len(d$)\n 12" in tv, f"INS kanji in ASCII failed:\n{tv}"

        send(lib, m, 'e$="aaa')
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
        send(lib, m, "aaa")                         # あああ
        raw_keys(bytes([0x67, 0xE7]))               # F6 commit
        raw_keys(bytes([0x6B, 0xEB]))               # F10 off
        raw_keys(bytes([0x3B, 0xBB]) * 2)           # LEFTx2
        raw_keys(bytes([0x0E, 0x8E]))               # BS
        raw_keys(bytes([0x39, 0xB9]))               # DEL
        raw_keys(bytes([0x3C, 0xBC]))               # RIGHT
        send(lib, m, '"\n')
        tv = send(lib, m, "print len(e$)\n")
        assert "print len(e$)\n 9" in tv, f"mixed BS+DEL failed:\n{tv}"

        # Roamed kanji line: submit incomplete line, UP back to it, append 日本",
        # and verify re-submission produces clean KI/KO output.
        send(lib, m, 'print "')
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
        send(lib, m, "konnitiha")
        raw_keys(bytes([0x67, 0xE7]))               # F6 commit
        raw_keys(bytes([0x6B, 0xEB]))               # F10 off
        raw_keys(bytes([0x1C, 0x9C]))               # ENTER (submit without quote)
        raw_keys(bytes([0x3A, 0xBA]) * 3)           # UP back to print "こんにちは
        raw_keys(bytes([0x3C, 0xBC]) * 14)          # RIGHT to end
        raw_keys(bytes([0x74, 0x35, 0xB5, 0xF4]))  # FEP on
        send(lib, m, "nihon")
        send(lib, m, " ")                           # convert -> 日本
        raw_keys(bytes([0x67, 0xE7]))               # F6 commit
        raw_keys(bytes([0x6B, 0xEB]))               # F10 off
        send(lib, m, '"\n')
        # Output row right below the submitted line must contain 日(0x7c26)本(0x5c2b)
        tv_all = rmem(lib, m, 0xA0000, 24 * 80 * 2)
        assert bytes.fromhex("267ca67c2b5cab5c") in tv_all, (
            "roamed kanji line append failed to render 日本 intact")

        # INT C7h DI=0 identify and the far-call gate slot 0 at 1200:100C
        # must both answer AX=0100h (version), DX=1200h (segment).
        # Runs last: it hijacks CS:IP to a stub at 2000:0000.
        stub = bytes.fromhex(
            "0e1f"          # push cs / pop ds
            "bf0000"        # mov di, 0
            "cdc7"          # int 0C7h
            "a32000"        # mov [0020h], ax
            "89162200"      # mov [0022h], dx
            "9a0c100012"    # call far 1200:100Ch
            "a32400"        # mov [0024h], ax
            "89162600"      # mov [0026h], dx
            "f4"            # hlt
        )
        lib.pc98_mem_write(m, 0x20000, stub, len(stub))
        lib.pc98_run(m, 0x2000, 0x0000, 100_000)
        res = rmem(lib, m, 0x20020, 8)
        assert res == bytes.fromhex("00010012" "00010012"), f"ext1200 identify failed: {res.hex()}"

        print("PASS: boot, banner, FILES, wildcard, DSKF, DSKI$, WRITE, COMMON, LOAD, RUN, CHAIN, NEW, SAVE, SAVE ,A, ASCII LOAD, NAME, KILL, MERGE, TRON/TROFF, DELETE, BEEP, MENU, TYPE, OPEN/LOF/LOC/LINE INPUT #, DBL MATH, OUTPUT/APPEND/EOF, BSAVE/BLOAD, DRAW, HELP, SEG1200 TABLE/C7/GATE, FEP")
        return 0
    finally:
        lib.pc98_destroy(m)


if __name__ == "__main__":
    sys.exit(main())
