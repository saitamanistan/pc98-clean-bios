#!/usr/bin/env python3
"""Fast Unicorn-based differential runner: genuine bios.rom vs clean-room BASIC.

Uses Unicorn (UC_ARCH_X86 / UC_MODE_16) with the C hot-loop engine
(basic/tests/genuine_diff/libgenuine_run_c.so) and reliable BIOS keyboard-buffer
injection (0000:0502-0528) to boot a local genuine bios.rom to the Ok prompt,
load/run BASIC programs from basic/tests/genuine_diff/corpus/, and compare
TVRAM/stdout outputs and execution times against clean-room BASIC
(basic/tools/run_basic.py).
"""

from __future__ import annotations

import argparse
import ctypes
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_GENUINE_DIFF_DIR = _REPO / "bios" / "basic" / "tests" / "genuine_diff"
_BASIC_DIR = _REPO / "bios" / "basic"
_RUN_BASIC = _REPO / "unicorn-harness" / "basic" / "run_basic.py"
_LOCAL_LIB = Path(__file__).resolve().parent / "libunicorn_pc98.so"


def load_genuine_mod(genuine_dir: Path):
    os.environ["PC98_GENUINE_DIR"] = str(genuine_dir)
    if str(_GENUINE_DIFF_DIR) not in sys.path:
        sys.path.insert(0, str(_GENUINE_DIFF_DIR))
    import genuine_run as gr  # noqa: E402

    if _LOCAL_LIB.exists():
        orig = gr.lib()
        lib = ctypes.CDLL(str(_LOCAL_LIB))
        for fn_name in dir(orig):
            if fn_name.startswith("gr_"):
                src_fn = getattr(orig, fn_name, None)
                dst_fn = getattr(lib, fn_name, None)
                if src_fn is not None and dst_fn is not None:
                    dst_fn.argtypes = src_fn.argtypes
                    dst_fn.restype = src_fn.restype
        lib.gr_set_com_rx.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        lib.gr_get_com_tx.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        lib.gr_get_com_tx.restype = ctypes.c_uint32
        lib.gr_clear_com_tx.argtypes = [ctypes.c_void_p]
        lib.gr_read_gvram.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        lib.gr_read_gvram.restype = ctypes.c_uint32
        lib.gr_read_palette.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.gr_text_start.argtypes = [ctypes.c_void_p]
        lib.gr_text_start.restype = ctypes.c_uint16
        lib.gr_set_80col.argtypes = [ctypes.c_void_p, ctypes.c_int]
        if hasattr(lib, "gr_set_window"):
            lib.gr_set_window.argtypes = [ctypes.c_void_p, ctypes.c_int]
        gr._LIB = lib
    return gr


def inject_keys(r, text: str, max_idle_iters: int = 80) -> None:
    """Inject ASCII text one character at a time into the PC-98 BIOS keyboard buffer."""
    for ch in text:
        for _ in range(max_idle_iters):
            if r.mem_read(0x0528, 1)[0] == 0:
                break
            r.idle(5)
        wptr = int.from_bytes(r.mem_read(0x0526, 2), "little")
        asc = 0x0D if ch == "\n" else ord(ch)
        sc = 0x1C if asc == 0x0D else 0x00
        r.mem_write(wptr, bytes([asc, sc]))
        wptr += 2
        if wptr >= 0x0522:
            wptr = 0x0502
        r.mem_write(0x0526, wptr.to_bytes(2, "little"))
        r.mem_write(0x0528, b"\x01")
        for _ in range(max_idle_iters):
            if r.mem_read(0x0528, 1)[0] == 0:
                break
            r.idle(5)
    r.idle(20)


def boot_genuine(gr_mod) -> object:
    r = gr_mod.GenuineRun()
    r.boot()
    inject_keys(r, "\r")
    if not r.wait_screen("Ok", cap=200):
        raise RuntimeError("Ok prompt never appeared\n" + r.screen_text())
    return r


class CleanRun:
    """CLEAN-ROM session running on the same C Unicorn harness as GenuineRun."""

    def __init__(self, gr_mod, banks_dir: Path):
        import struct

        self._lib = gr_mod.lib()
        banks = b"".join(
            (banks_dir / f"pc98bank{i}.bin").read_bytes() for i in range(8)
        )
        writes = struct.pack("<I", 0xFFFFFFFF)
        self._sess = self._lib.gr_create(banks, writes, len(writes))
        if not self._sess:
            raise RuntimeError("unicorn_pc98_c: gr_create failed")
        if hasattr(self._lib, "gr_set_80col"):
            self._lib.gr_set_80col(self._sess, 1)

    def close(self):
        if getattr(self, "_sess", None):
            self._lib.gr_destroy(self._sess)
            self._sess = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def boot(self):
        self._lib.gr_boot_regs(self._sess)
        if hasattr(self._lib, "gr_set_window"):
            self._lib.gr_set_window(self._sess, 4)
        self._lib.gr_run_at(self._sess, 0xFFFF, 0x0000, 200000)
        if not self.wait_screen("How many files", cap=5000):
            raise RuntimeError("files prompt never appeared\n" + self.screen_text())
        inject_keys(self, "\r")
        if not self.wait_screen("Ok", cap=600):
            raise RuntimeError("Ok prompt never appeared\n" + self.screen_text())

    def mem_read(self, addr, n):
        buf = ctypes.create_string_buffer(n)
        self._lib.gr_mem_read(self._sess, addr, buf, n)
        return buf.raw

    def mem_write(self, addr, data):
        self._lib.gr_mem_write(self._sess, addr, data, len(data))

    def idle(self, slices):
        self._lib.gr_idle(self._sess, slices)

    def screen_text(self):
        buf = ctypes.create_string_buffer(4096)
        n = self._lib.gr_screen_text(self._sess, buf, 4096)
        return buf.raw[:n].decode("ascii", "replace")

    def wait_screen(self, needle, cap=600):
        return bool(self._lib.gr_wait_screen(self._sess, needle.encode("ascii"), cap))

    def wait_stable(self, cap=500):
        return bool(self._lib.gr_wait_stable(self._sess, cap))


def boot_clean(gr_mod, banks_dir: Path | None = None) -> CleanRun:
    r = CleanRun(gr_mod, banks_dir or (_REPO / "dist" / "banks"))
    r.boot()
    return r


def extract_run_output(lines: list[str]) -> list[str]:
    start = 0
    for i, line in enumerate(lines):
        if line.strip() == "RUN":
            start = i + 1
    out: list[str] = []
    for line in lines[start:]:
        if line.strip() == "Ok":
            break
        out.append(line.rstrip())
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    return out


def wrap_for_serial(source: str) -> str:
    """Rewrite PRINT statements (outside quotes/REM) to PRINT #1, and wrap with COM1 open/close."""
    if 'OPEN "COM1:"' in source.upper():
        return source

    out_lines: list[str] = ['5 OPEN "COM1:" AS #1']
    for raw_line in source.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.match(r"^\d+\s+REM\b", line, re.IGNORECASE):
            out_lines.append(line)
            continue

        res: list[str] = []
        i = 0
        in_str = False
        n = len(line)
        while i < n:
            ch = line[i]
            if ch == '"':
                in_str = not in_str
                res.append(ch)
                i += 1
                continue
            if not in_str:
                if line[i : i + 5].upper() == "PRINT" and (i == 0 or not line[i - 1].isalnum()) and (i + 5 == n or not line[i + 5].isalnum()):
                    rest = line[i + 5 :].lstrip()
                    if not rest.startswith("#"):
                        res.append("PRINT #1,")
                        i += 5
                        if i < n and line[i] == " ":
                            i += 1
                        continue
                if line[i : i + 3].upper() == "END" and (i == 0 or not line[i - 1].isalnum()) and (i + 3 == n or not line[i + 3].isalnum()):
                    res.append("GOTO 30000")
                    i += 3
                    continue
            res.append(ch)
            i += 1
        out_lines.append("".join(res))

    out_lines.append('30000 PRINT #1,"__END__"')
    out_lines.append("30010 CLOSE #1")
    out_lines.append("30020 END")
    return "\n".join(out_lines)


def _split_serial_output(raw_bytes: bytes) -> tuple[list[str], bool]:
    text = raw_bytes.decode("ascii", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    ended = False
    for ln in text.split("\n"):
        if ln.strip() == "__END__":
            ended = True
            break
        lines.append(ln.rstrip())
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines, ended


def run_genuine_serial(gr_mod, source: str) -> tuple[list[str], float]:
    t0 = time.perf_counter()
    lib = gr_mod.lib()
    wrapped = wrap_for_serial(source)
    r = boot_genuine(gr_mod)
    try:
        prog = wrapped.strip().replace("\r\n", "\n").replace("\n", "\r").encode("ascii") + b"\r\x1a\r"
        lib.gr_set_com_rx(r._sess, prog, len(prog))
        lib.gr_clear_com_tx(r._sess)
        inject_keys(r, 'LOAD "COM:"\r')
        r.wait_stable(300)
        inject_keys(r, "RUN\r")
        r.wait_stable(600)
        ser_bytes = get_com_tx(gr_mod, r)
        lines, ended = _split_serial_output(ser_bytes)
        if not ended:
            tv_lines = extract_run_output(r.logical_lines())
            for ln in tv_lines:
                if ln not in lines:
                    lines.append(ln)
        return lines, time.perf_counter() - t0
    finally:
        r.close()


def run_genuine_program(gr_mod, source: str) -> tuple[list[str], float]:
    t0 = time.perf_counter()
    lib = gr_mod.lib()
    r = boot_genuine(gr_mod)
    try:
        prog = source.strip().replace("\r\n", "\n").replace("\n", "\r").encode("ascii") + b"\r\x1a\r"
        lib.gr_set_com_rx(r._sess, prog, len(prog))
        inject_keys(r, 'LOAD "COM:"\r')
        r.wait_stable(300)
        inject_keys(r, "CLS\r")
        r.idle(20)
        inject_keys(r, "RUN\r")
        r.wait_stable(600)
        lines = r.logical_lines()
        out = extract_run_output(lines)
        return out, time.perf_counter() - t0
    finally:
        r.close()


def get_com_tx(gr_mod, r) -> bytes:
    lib = gr_mod.lib()
    n = lib.gr_get_com_tx(r._sess, None, 0)
    if n == 0:
        return b""
    buf = ctypes.create_string_buffer(n)
    lib.gr_get_com_tx(r._sess, buf, n)
    return buf.raw


def run_serial_check(gr_mod) -> None:
    lib = gr_mod.lib()
    print("[serial-check] booting genuine...", flush=True)
    t0 = time.perf_counter()
    r = boot_genuine(gr_mod)
    print(f"[serial-check] booted in {time.perf_counter()-t0:.2f}s", flush=True)
    try:
        # 1. OPEN "COM1:" AS #1 + PRINT #1
        lib.gr_clear_com_tx(r._sess)
        inject_keys(r, '10 OPEN "COM1:" AS #1\r')
        inject_keys(r, '20 PRINT #1,"SERIAL_OK=";2+3\r')
        inject_keys(r, "30 CLOSE #1\r")
        inject_keys(r, "RUN\r")
        r.wait_stable(300)
        ser_out = get_com_tx(gr_mod, r)
        print(f"1. OPEN \"COM1:\" + PRINT #1 captured ({len(ser_out)}B): {ser_out!r}")

        # 2. SAVE "COM:"
        lib.gr_clear_com_tx(r._sess)
        inject_keys(r, 'SAVE "COM:"\r')
        r.wait_stable(300)
        saved_bytes = get_com_tx(gr_mod, r)
        print(f"2. SAVE \"COM:\" captured ({len(saved_bytes)}B): {saved_bytes!r}")

        # 3. LOAD "COM:"
        inject_keys(r, "NEW\r")
        r.idle(10)
        prog = b'10 PRINT "COM_LOAD_OK:";1+2\r\x1a\r'
        lib.gr_set_com_rx(r._sess, prog, len(prog))
        print("[serial-check] typing LOAD COM:...", flush=True)
        inject_keys(r, 'LOAD "COM:"\r')
        r.wait_stable(300)
        print("[serial-check] after LOAD:\n" + r.screen_text(), flush=True)
        inject_keys(r, "CLS\r")
        r.idle(20)
        inject_keys(r, "RUN\r")
        r.wait_stable(300)
        load_out = extract_run_output(r.logical_lines())
        print(f"3. LOAD \"COM:\" + RUN output ({time.perf_counter()-t0:.2f}s): {load_out}")
    finally:
        r.close()

    # 4. Compare PRINT #1 against clean-room BASIC (run_basic.py --serial-output)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        bas_p = Path(td) / "ser.bas"
        out_p = Path(td) / "ser.out"
        bas_p.write_text('10 OPEN "COM1:" AS #1\n20 PRINT #1,"SERIAL_OK=";2+3\n30 CLOSE #1\n40 END\n', encoding="ascii")
        subprocess.run(
            [sys.executable, str(_RUN_BASIC), "--serial-output", str(out_p), str(bas_p)],
            check=True,
            cwd=str(_BASIC_DIR),
            capture_output=True,
        )
        clean_ser = out_p.read_bytes()
    print(f"4. clean BASIC --serial-output ({len(clean_ser)}B): {clean_ser!r}")


def run_clean_serial(source: str) -> tuple[int, list[str], float]:
    t0 = time.perf_counter()
    wrapped = wrap_for_serial(source)
    with tempfile.TemporaryDirectory() as td:
        bas_p = Path(td) / "prog.bas"
        out_p = Path(td) / "ser.out"
        bas_p.write_text(wrapped + "\n", encoding="ascii")
        proc = subprocess.run(
            [sys.executable, str(_RUN_BASIC), "--serial-output", str(out_p), str(bas_p)],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            cwd=str(_BASIC_DIR),
        )
        dt = time.perf_counter() - t0
        ser_bytes = out_p.read_bytes() if out_p.exists() else b""
    lines, ended = _split_serial_output(ser_bytes)
    if not ended and proc.stdout.strip():
        for ln in normalise(proc.stdout):
            if ln not in lines:
                lines.append(ln)
    return proc.returncode, lines, dt


def run_clean_program(listing_path: Path) -> tuple[int, list[str], float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(_RUN_BASIC), str(listing_path)],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        cwd=str(_BASIC_DIR),
    )
    dt = time.perf_counter() - t0
    lines = normalise(proc.stdout)
    return proc.returncode, lines, dt


def normalise(text: str) -> list[str]:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def save_gvram_png(gr_mod, r, out_path: Path) -> dict[str, int]:
    """Read 4 GVRAM planes (B/R/G/E) and write a 640x400 8-color PNG."""
    import struct
    import zlib

    lib = gr_mod.lib()
    planes: list[bytes] = []
    counts: dict[str, int] = {}
    for p, name in enumerate(("B", "R", "G", "E")):
        buf = ctypes.create_string_buffer(0x8000)
        n = lib.gr_read_gvram(r._sess, p, buf, 0x8000)
        raw = buf.raw[:n]
        planes.append(raw)
        counts[name] = sum(1 for b in raw if b != 0)

    rgb_lut = [
        (0, 0, 0),       # 0: Black
        (0, 0, 255),     # 1: Blue
        (255, 0, 0),     # 2: Red
        (255, 0, 255),   # 3: Magenta
        (0, 255, 0),     # 4: Green
        (0, 255, 255),   # 5: Cyan
        (255, 255, 0),   # 6: Yellow
        (255, 255, 255), # 7: White
    ]
    rows = bytearray()
    for y in range(400):
        rows.append(0)
        base = y * 80
        for xb in range(80):
            b0 = planes[0][base + xb]
            b1 = planes[1][base + xb]
            b2 = planes[2][base + xb]
            for bit in range(7, -1, -1):
                c = ((b0 >> bit) & 1) | (((b1 >> bit) & 1) << 1) | (((b2 >> bit) & 1) << 2)
                r_c, g_c, b_c = rgb_lut[c]
                rows.extend((r_c, g_c, b_c))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 640, 400, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(png)
    return counts


def save_screen_png(
    gr_mod,
    r,
    out_path: Path,
    font_path: Path | None = None,
    include_gvram: bool = True,
    include_tvram: bool = True,
) -> dict[str, int]:
    """Render GVRAM and/or TVRAM (using pc98font.bin) to a 640x400 PNG."""
    import struct
    import zlib

    lib = gr_mod.lib()
    counts: dict[str, int] = {}
    rgb_lut = [
        (0, 0, 0),       # 0: Black
        (0, 0, 255),     # 1: Blue
        (255, 0, 0),     # 2: Red
        (255, 0, 255),   # 3: Magenta
        (0, 255, 0),     # 4: Green
        (0, 255, 255),   # 5: Cyan
        (255, 255, 0),   # 6: Yellow
        (255, 255, 255), # 7: White
    ]
    fb = bytearray(640 * 400 * 3)

    if include_gvram:
        planes: list[bytes] = []
        for p, name in enumerate(("B", "R", "G", "E")):
            buf = ctypes.create_string_buffer(0x8000)
            n = lib.gr_read_gvram(r._sess, p, buf, 0x8000)
            raw = buf.raw[:n]
            planes.append(raw)
            counts[name] = sum(1 for b in raw if b != 0)
        for y in range(400):
            base = y * 80
            row_off = y * 640 * 3
            for xb in range(80):
                b0 = planes[0][base + xb]
                b1 = planes[1][base + xb]
                b2 = planes[2][base + xb]
                for bit in range(7, -1, -1):
                    c = ((b0 >> bit) & 1) | (((b1 >> bit) & 1) << 1) | (((b2 >> bit) & 1) << 2)
                    if c:
                        px = row_off + (xb * 8 + (7 - bit)) * 3
                        fb[px:px + 3] = bytes(rgb_lut[c])

    if include_tvram:
        if font_path is not None:
            fpath = font_path
        elif not isinstance(r, CleanRun) and hasattr(gr_mod, "ROM_DIR"):
            fpath = Path(gr_mod.ROM_DIR) / "font.rom"
        else:
            fpath = _REPO / "dist" / "font" / "pc98font.bin"
        font_data = Path(fpath).read_bytes()
        tvram = r.mem_read(0xA0000, 0x4000)
        wide = not isinstance(r, CleanRun) and (int.from_bytes(r.mem_read(0x0A74, 2), "little") & 2) == 0
        sad1 = lib.gr_text_start(r._sess)
        tv_chars = 0
        for row in range(25):
            prev_kanji = None
            for col in range(80):
                off = ((sad1 * 2 + row * 160 + col * 2) * (2 if wide else 1)) & 0x1FFF
                lo = tvram[off]
                hi = tvram[off + 1]
                attr = tvram[0x2000 + off]
                if not (attr & 1):  # secret
                    prev_kanji = None
                    continue
                rev = bool(attr & 4)
                # PC-98 attr bits 7..5 are G, R, B -> rgb_lut index uses B=1, R=2, G=4
                fg_rgb = rgb_lut[((attr >> 5) & 1) | (((attr >> 6) & 1) << 1) | (((attr >> 7) & 1) << 2)]
                if prev_kanji is not None:
                    ku, ten = prev_kanji
                    prev_kanji = None
                    slot = (ku - 0x21) * 96 + (ten - 0x20)
                    glyph_off = 0x1800 + slot * 32
                    glyph = font_data[glyph_off:glyph_off + 32]
                    tv_chars += 1
                    for gy in range(16):
                        bits = glyph[16 + gy] ^ (0xFF if rev else 0)
                        if not bits:
                            continue
                        py = row * 16 + gy
                        for gx in range(8):
                            if (bits >> (7 - gx)) & 1:
                                px = (py * 640 + col * 8 + gx) * 3
                                fb[px:px + 3] = bytes(fg_rgb)
                elif hi == 0:
                    if lo in (0, 0x20) and not rev:
                        continue
                    glyph_off = 0x800 + lo * 16
                    glyph = font_data[glyph_off:glyph_off + 16]
                    tv_chars += 1
                    for gy in range(16):
                        bits = glyph[gy] ^ (0xFF if rev else 0)
                        if not bits:
                            continue
                        py = row * 16 + gy
                        for gx in range(8):
                            if (bits >> (7 - gx)) & 1:
                                px = (py * 640 + col * 8 + gx) * 3
                                fb[px:px + 3] = bytes(fg_rgb)
                else:
                    ku = (lo & 0x7F) + 0x20
                    ten = hi & 0x7F
                    if 0x21 <= ku <= 0x7E and 0x21 <= ten <= 0x7E:
                        slot = (ku - 0x21) * 96 + (ten - 0x20)
                        glyph_off = 0x1800 + slot * 32
                        glyph = font_data[glyph_off:glyph_off + 32]
                        tv_chars += 1
                        prev_kanji = (ku, ten)
                        for gy in range(16):
                            bits = glyph[gy] ^ (0xFF if rev else 0)
                            if not bits:
                                continue
                            py = row * 16 + gy
                            for gx in range(8):
                                if (bits >> (7 - gx)) & 1:
                                    px = (py * 640 + col * 8 + gx) * 3
                                    fb[px:px + 3] = bytes(fg_rgb)
        counts["TVRAM_cells"] = tv_chars

    rows = bytearray()
    for y in range(400):
        rows.append(0)
        rows.extend(fb[y * 640 * 3:(y + 1) * 640 * 3])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 640, 400, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b"")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(png)
    return counts


def save_tvram_png(gr_mod, r, out_path: Path, font_path: Path | None = None) -> dict[str, int]:
    """Render TVRAM only to a 640x400 PNG."""
    return save_screen_png(gr_mod, r, out_path, font_path=font_path, include_gvram=False, include_tvram=True)


def run_gfx_check(gr_mod, png_path: Path | None) -> None:
    r = boot_genuine(gr_mod)
    try:
        inject_keys(
            r,
            '10 SCREEN 3\r'
            '20 CLS 2\r'
            '30 LINE (0,0)-(100,100),7\r'
            '40 PSET (10,20),5\r'
            '50 CIRCLE (50,50),20,3\r'
            '60 LINE (120,10)-(140,30),6,BF\r'
            '70 PRINT "GFX_OK:";POINT(50,50);POINT(10,20);POINT(130,20);POINT(70,50)\r'
            'RUN\r',
        )
        r.wait_stable(300)
        print(r.screen_text())
        if png_path is not None:
            counts = save_gvram_png(gr_mod, r, png_path)
            print(f"Saved {png_path} (nonzero bytes: {counts})")
    finally:
        r.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Unicorn genuine bios.rom vs clean-room BASIC runner")
    ap.add_argument("--genuine-dir", required=True, type=Path, help="Directory containing genuine bios.rom (and itf.rom)")
    ap.add_argument("--boot-check", action="store_true", help="Boot genuine bios.rom to Ok and run PRINT 1+2")
    ap.add_argument("--serial-check", action="store_true", help="Test LOAD/SAVE/PRINT #1 over COM1 in Unicorn")
    ap.add_argument("--gfx-check", action="store_true", help="Test SCREEN 3/LINE/PSET/CIRCLE/PAINT on genuine bios.rom")
    ap.add_argument("--gfx-png", type=Path, default=None, help="Output PNG path when using --gfx-check")
    ap.add_argument("--filter", default="", help="Substring filter for corpus/*.bas")
    ap.add_argument("--limit", type=int, default=0, help="Max number of corpus cases to run (0 = all)")
    ap.add_argument("--tvram", action="store_true", help="Compare TVRAM instead of COM1 serial output")
    args = ap.parse_args()

    gr = load_genuine_mod(args.genuine_dir.resolve())

    if args.serial_check:
        run_serial_check(gr)
        return

    if args.gfx_check:
        run_gfx_check(gr, args.gfx_png)
        return

    if args.boot_check:
        t0 = time.perf_counter()
        r = boot_genuine(gr)
        t_boot = time.perf_counter() - t0
        inject_keys(r, "PRINT 1+2\r")
        r.wait_stable(100)
        scr = r.screen_text()
        r.close()
        print(f"Booted to Ok in {t_boot:.3f}s")
        print(scr)
        if " 3" not in scr:
            raise SystemExit("BOOT CHECK FAILED: expected ' 3' in TVRAM")
        print("BOOT CHECK OK: PRINT 1+2 -> ' 3'")
        return

    corpus_dir = _GENUINE_DIFF_DIR / "corpus"
    cases = sorted(corpus_dir.rglob("*.bas"))
    if args.filter:
        cases = [p for p in cases if args.filter in str(p.relative_to(corpus_dir))]
    if args.limit > 0:
        cases = cases[: args.limit]
    if not cases:
        raise SystemExit("No matching corpus cases")

    matches = mismatches = errors = 0
    t_all0 = time.perf_counter()
    for p in cases:
        rel = str(p.relative_to(corpus_dir))
        src = p.read_text(encoding="ascii")
        if args.tvram:
            rc_c, out_c, dt_c = run_clean_program(p)
        else:
            rc_c, out_c, dt_c = run_clean_serial(src)
        try:
            if args.tvram:
                out_g_raw, dt_g = run_genuine_program(gr, src)
            else:
                out_g_raw, dt_g = run_genuine_serial(gr, src)
            out_g = normalise("\n".join(out_g_raw))
            err_g = None
        except Exception as exc:
            out_g = []
            dt_g = 0.0
            err_g = str(exc)

        if rc_c != 0 or err_g is not None:
            errors += 1
            print(f"ERROR    {rel:32s} clean={dt_c:.2f}s | genuine={dt_g:.2f}s ({err_g or f'rc={rc_c}'})", flush=True)
            continue

        if out_c == out_g:
            matches += 1
            print(f"MATCH    {rel:32s} clean={dt_c:.2f}s | genuine={dt_g:.2f}s", flush=True)
        else:
            mismatches += 1
            print(f"MISMATCH {rel:32s} clean={dt_c:.2f}s | genuine={dt_g:.2f}s", flush=True)
            diff_idx = next(
                (i for i in range(max(len(out_c), len(out_g)))
                 if (out_c[i] if i < len(out_c) else None) != (out_g[i] if i < len(out_g) else None)),
                0,
            )
            print(
                f"  first diff @ line {diff_idx} (len clean={len(out_c)}, genuine={len(out_g)}): "
                f"clean={out_c[diff_idx] if diff_idx < len(out_c) else '<EOF>'!r} | "
                f"genuine={out_g[diff_idx] if diff_idx < len(out_g) else '<EOF>'!r}",
                flush=True,
            )

    total_s = time.perf_counter() - t_all0
    print(
        f"\nSummary: {len(cases)} cases, {matches} match, {mismatches} mismatch, {errors} error "
        f"in {total_s:.2f}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
