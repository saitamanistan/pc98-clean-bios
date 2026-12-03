#!/usr/bin/env python3
"""Character chart check for a PC-98 font image (bench utility).

(c) @saitamanistan

Boots the Unicorn demo's machine model (tools/unicorn-demo),
overwrites text RAM with a character chart, renders one frame
with the demo's own Renderer, saves it as a PNG, and verifies
every cell's pixels against the font data read through the
demo's Font class.  This is the rendering check of
spec/font/font.md section 7.

This is a standalone bench utility, like the demo itself: it
is NOT part of the test suite and is not wired into `make
test`.

Charts:
  standard  ASCII, ANK graphics, halfwidth kana, JIS rows
            12ku (keisen) and 13ku (NEC special), level-1 and
            level-2 kanji samples.
  extended  ANK E0h..FFh, JIS rows 9ku..11ku and 88ku..92ku
            (the machine-dependent blocks).

Usage:
    font_chart.py --font IMAGE --out PNG [--chart standard|extended]
                  [--banks DIR] [--demo PATH]

--banks defaults to the repository's build/banks; --demo
defaults to the sibling tools/unicorn-demo/unicorn_demo.py.
Exits non-zero when any rendered cell disagrees with the font
data (font-blank cells are reported as coverage information,
not failures).
"""

import argparse
import importlib.util
import os
import sys
from collections import defaultdict

import numpy as np
import pygame


def jis(ku_idx, ten_idx):
    """Text-RAM kanji word for a JIS X 0208 ku/ten (1-based)."""
    return ((ku_idx + 0x20) << 8) | (ten_idx + 0x20)


def chart_entries(chart):
    entries = []
    if chart == "standard":
        for c in range(0x20, 0x7F):
            entries.append(("ascii", c))
        for c in range(0x80, 0xA0):
            entries.append(("ankgfx", c))
        for c in range(0xA1, 0xE0):
            entries.append(("kana", c))
        for t in range(1, 95):
            entries.append(("keisen", jis(12, t)))
        for t in range(1, 95):
            entries.append(("necspecial", jis(13, t)))
        for ku in (16, 20, 25, 30, 35, 40, 45, 47):
            for t in (1, 30, 60, 90):
                entries.append(("level1", jis(ku, t)))
        for ku in (50, 55, 60, 65, 70, 75, 80, 84):
            for t in (1, 30, 60, 90):
                entries.append(("level2", jis(ku, t)))
    else:
        for c in range(0xE0, 0x100):
            entries.append(("ank_e0_ff", c))
        for ku in (9, 10, 11):
            for t in range(1, 95):
                entries.append(("ku%d" % ku, jis(ku, t)))
        for ku in (88, 89, 90, 91, 92):
            for t in range(1, 95):
                entries.append(("ku%d" % ku, jis(ku, t)))
    return entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--chart", choices=("standard", "extended"),
                    default="standard")
    ap.add_argument("--banks")
    ap.add_argument("--demo")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(os.path.dirname(here))
    demo_path = args.demo or os.path.join(
        repo, "tools", "unicorn-demo", "unicorn_demo.py")
    banks_dir = args.banks or os.path.join(repo, "build", "banks")

    spec = importlib.util.spec_from_file_location("unicorn_demo",
                                                  demo_path)
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)

    pygame.init()
    pygame.display.set_mode((64, 64))

    banks = demo.load_banks(banks_dir)
    with open(args.font, "rb") as f:
        font = demo.Font(f.read())

    machine = demo.Machine(banks)
    machine.start()
    print("booted; guest exceptions:", machine.errors)

    # ------------------------------------------------------------ chart
    ATTR = 0xE1                  # colour 7 (white) + ST display enable
    region = bytearray(0x4000)
    entries = chart_entries(args.chart)
    manifest = []                # (row, col, kind, value)
    row = col = 0
    for kind, val in entries:
        width = 1 if kind in ("ascii", "ankgfx", "kana",
                              "ank_e0_ff") else 2
        if col + width > 80:
            row += 1
            col = 0
        i = row * 80 + col
        region[i * 2] = val & 0xFF
        region[i * 2 + 1] = (val >> 8) & 0xFF
        region[0x2000 + i * 2] = ATTR
        if width == 2:
            j = i + 1
            region[j * 2] = 0x20
            region[j * 2 + 1] = 0x00
            region[0x2000 + j * 2] = ATTR
        manifest.append((row, col, kind, val))
        col += width
    print("chart: %d entries, rows 0..%d" % (len(manifest), row))

    machine.uc.mem_write(0xA0000, bytes(region))
    renderer = demo.Renderer(pygame, font)
    surf = renderer.render_text(machine.text_region())
    pygame.image.save(surf, args.out)
    print("saved", args.out, surf.get_size())

    # ------------------------------------------------------------ verify
    arr = pygame.surfarray.array3d(surf)      # [x][y][rgb]
    ink = np.any(arr != 0, axis=2)            # [x][y] bool

    def rendered_bits(x, y, w):
        return np.array([[ink[x + px, y + r] for px in range(w)]
                         for r in range(16)])

    def font_bits_ank(code):
        rows = font.ank_rows(code)
        return np.array([[((rows[r] >> (7 - i)) & 1) == 1
                          for i in range(8)] for r in range(16)])

    def font_bits_kanji(word):
        rows = font.kanji_rows(word)
        if rows is None:
            return None
        bits = np.zeros((16, 16), dtype=bool)
        for r in range(16):
            pair = (rows[2 * r] << 8) | rows[2 * r + 1]
            for i in range(16):
                bits[r, i] = ((pair >> (15 - i)) & 1) == 1
        return bits

    stats = defaultdict(lambda: defaultdict(int))
    problems = defaultdict(list)
    order = []
    for (_, _, kind, _) in manifest:
        if kind not in order:
            order.append(kind)

    for (r, c, kind, val) in manifest:
        x, y = c * 8, r * 16
        if kind in ("ascii", "ankgfx", "kana", "ank_e0_ff"):
            exp = font_bits_ank(val)
            got = rendered_bits(x, y, 8)
            label = "%02X" % val
        else:
            exp = font_bits_kanji(val)
            got = rendered_bits(x, y, 16)
            label = "JIS %d-%d" % (((val >> 8) & 0x7F) - 0x20,
                                   (val & 0x7F) - 0x20)
            if exp is None:
                stats[kind]["font_none"] += 1
                problems[kind].append(label + " (kanji_rows None)")
                continue
            if exp[:, 8:].any() and not got[:, 8:].any():
                stats[kind]["broken_pair"] += 1
                problems[kind].append(label + " (right half lost)")
                continue
            if exp[:, :8].any() and not got[:, :8].any():
                stats[kind]["broken_pair"] += 1
                problems[kind].append(label + " (left half lost)")
                continue
        if not exp.any():
            stats[kind]["font_blank"] += 1
            if got.any():
                stats[kind]["blank_but_rendered"] += 1
                problems[kind].append(
                    label + " (font blank, ink rendered)")
            continue
        if not got.any():
            stats[kind]["render_blank"] += 1
            problems[kind].append(
                label + " (font has ink, render blank)")
        elif not (got == exp).all():
            stats[kind]["mismatch"] += 1
            problems[kind].append(
                label + " (pixels differ: font ink %d, rendered "
                "ink %d)" % (int(exp.sum()), int(got.sum())))
        else:
            stats[kind]["ok"] += 1

    print("\n%-12s %6s %6s %7s %7s %9s %8s" %
          ("class", "total", "ok", "fontblk", "rendblk",
           "mismatch", "broken"))
    n_bad = 0
    for kind in order:
        s = stats[kind]
        total = sum(1 for m in manifest if m[2] == kind)
        print("%-12s %6d %6d %7d %7d %9d %8d" %
              (kind, total, s["ok"], s["font_blank"],
               s["render_blank"], s["mismatch"], s["broken_pair"]))
        n_bad += (s["render_blank"] + s["mismatch"]
                  + s["broken_pair"] + s["blank_but_rendered"]
                  + s["font_none"])
    for kind in order:
        if problems[kind]:
            print("\n[%s] %d problem(s):" % (kind,
                                             len(problems[kind])))
            for p in problems[kind]:
                print("  -", p)
    print("\ndone: %d rendering problem(s)" % n_bad)
    return 1 if n_bad else 0


if __name__ == "__main__":
    sys.exit(main())
