#!/usr/bin/env python3
"""Render and compare FFT001-FFT009 screen PNGs on Clean-ROM vs genuine ROM."""

import argparse
import ctypes
import os
import struct
import sys
import time
import zlib
from pathlib import Path

_REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_REPO / "unicorn-harness" / "diff"))
sys.path.insert(0, str(_REPO / "unicorn-harness" / "basic"))
sys.path.insert(0, str(_REPO / "tools" / "pc98-basic"))

import run_unicorn_diff as ud
from pc98_basic import _CUnicornAdapter, key_bytes
from rom_serial_test import frame_cas2


def decode_png_rgb(path: Path) -> bytes:
    """Decode an RGB PNG into packed 24-bit pixel bytes."""
    data = path.read_bytes()
    pos = 8
    idat = bytearray()
    w = h = 0
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            w, h = struct.unpack(">II", payload[:8])
        elif tag == b"IDAT":
            idat.extend(payload)
        elif tag == b"IEND":
            break
    raw = zlib.decompress(bytes(idat))
    stride = w * 3 + 1
    out = bytearray(w * h * 3)
    for y in range(h):
        out[y * w * 3:(y + 1) * w * 3] = raw[y * stride + 1:(y + 1) * stride]
    return bytes(out)


def compare_pair(gen_png: Path, clean_png: Path) -> tuple[float, float, int, int]:
    """Return (full_exact_pct, fg_iou_pct, fg_same, fg_gen)."""
    rgbg = decode_png_rgb(gen_png)
    rgbc = decode_png_rgb(clean_png)
    exact = fg_g = fg_c = fg_both = fg_same = 0
    for p in range(0, len(rgbg), 3):
        g = rgbg[p:p + 3]
        c = rgbc[p:p + 3]
        if g == c:
            exact += 1
        gnz = g != b"\x00\x00\x00"
        cnz = c != b"\x00\x00\x00"
        if gnz:
            fg_g += 1
        if cnz:
            fg_c += 1
        if gnz and cnz:
            fg_both += 1
            if g == c:
                fg_same += 1
    total_px = len(rgbg) // 3
    iou = fg_both / (fg_g + fg_c - fg_both) if (fg_g + fg_c - fg_both) else 1.0
    return 100.0 * exact / total_px, 100.0 * iou, fg_same, fg_g


def run_demo(gr, banks_dir: Path, demos_dir: Path, out_dir: Path, name: str,
             *, graphics_only: bool = False) -> None:
    """Run one FFT demo on Clean-ROM and genuine ROM, save PNGs, and print metrics."""
    lib = gr.lib()
    raw_bytes = (demos_dir / f"{name}.BAS").read_bytes().replace(
        b"\x81\x60", b"\x1bK\x21\x41\x1bH"
    )
    src = raw_bytes.decode("latin-1")

    # Clean-ROM via CAS2: cassette image
    t0 = time.perf_counter()
    tape = frame_cas2(src, name=name)
    m = _CUnicornAdapter("clean", banks_dir=banks_dir)
    m.start()
    for _ in range(20):
        m.run_slice(60000)
    m._lib.gr_set_tape.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    m._lib.gr_set_tape.restype = None
    m._lib.gr_set_tape(m._r._sess, tape, len(tape))
    type_queue = bytearray()
    for ch in f'CLS\rLOAD "CAS2:{name}",R\r':
        type_queue.extend(key_bytes(ch))
    while type_queue:
        m.kbd_rx += type_queue[:16]
        del type_queue[:16]
        m.inject_irq1()
        m.run_slice(60000)
    if not m._r.wait_screen("SPECTRUM", cap=5000):
        raise RuntimeError(f"{name}: SPECTRUM prompt did not appear\n{m.screen_text()}")
    ok_c = False
    for _ in range(20000):
        m.run_slice(60000)
        if m.screen_text().rstrip().endswith("Ok"):
            ok_c = True
            break
    clean_png = out_dir / f"{name}_clean.png"
    ud.save_screen_png(gr, m._r, clean_png, include_tvram=not graphics_only)
    dt_c = time.perf_counter() - t0
    m._r.close()

    # Genuine ROM via COM: serial load
    t0 = time.perf_counter()
    rg = ud.boot_genuine(gr)
    prog = raw_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r") + b"\r\x1a\r"
    lib.gr_set_com_rx(rg._sess, prog, len(prog))
    ud.inject_keys(rg, 'LOAD "COM:"\r')
    rg.wait_stable(1500)
    ud.inject_keys(rg, "CLS\r")
    rg.idle(20)
    ud.inject_keys(rg, "RUN\r")
    ok_g = rg.wait_screen("Ok", cap=15000)
    gen_png = out_dir / f"{name}_genuine.png"
    ud.save_screen_png(gr, rg, gen_png, include_tvram=not graphics_only)
    dt_g = time.perf_counter() - t0
    rg.close()

    full_exact, fg_iou, fg_same, fg_g = compare_pair(gen_png, clean_png)
    print(
        f"{name}: clean({dt_c:.1f}s,ok={ok_c}) genuine({dt_g:.1f}s,ok={ok_g}) | "
        f"full_exact={full_exact:.2f}% | diff={round((100 - full_exact) * 640 * 400 / 100)}px | "
        f"fg_IoU={fg_iou:.2f}% (same={fg_same}/{fg_g})",
        flush=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphics-only", action="store_true",
                        help="Compare GVRAM without text or font differences")
    parser.add_argument(
        "--demos-dir", type=Path, required=True,
        help="Directory containing FFT001.BAS..FFT009.BAS",
    )
    env_genuine = os.environ.get("PC98_GENUINE_DIR")
    parser.add_argument(
        "--genuine-dir", type=Path,
        default=Path(env_genuine) if env_genuine else None,
        required=not env_genuine,
        help="Directory containing genuine BIOS/FONT ROMs (or set PC98_GENUINE_DIR)",
    )
    parser.add_argument(
        "--banks-dir", type=Path, default=_REPO / "dist" / "banks",
        help="Directory containing built Clean-ROM banks",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=Path(__file__).resolve().parent / "fft_compare",
        help="Output directory for *_clean.png and *_genuine.png",
    )
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    gr = ud.load_genuine_mod(args.genuine_dir.resolve())
    for idx in range(1, 10):
        run_demo(gr, args.banks_dir, args.demos_dir, args.out_dir, f"FFT{idx:03d}",
                 graphics_only=args.graphics_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
