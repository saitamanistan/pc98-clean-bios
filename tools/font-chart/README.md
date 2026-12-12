# tools/font-chart/ — character chart check (bench utility)

Renders a character chart through the PC-98 BASIC tool
([tools/pc98-basic/](../pc98-basic/)) with a chosen font
image and verifies every rendered cell against the font data
itself.  This is the rendering check of spec/font/font.md
section 7, made reproducible from the repository (the check
originally lived as bench scripts outside the repo).

This is a standalone bench utility: it is not
part of the test suite and is not wired into `make test`.

    python3 font_chart.py --font build/font/pc98font.bin \
        --out chart-standard.png --chart standard
    python3 font_chart.py --font build/font/pc98font.bin \
        --out chart-extended.png --chart extended

- `--font` — the font image to check (required).
- `--out` — where to save the rendered chart PNG (required).
- `--chart standard` — ASCII, ANK graphics, halfwidth kana,
  JIS rows 12ku/13ku, level-1/level-2 samples.
- `--chart extended` — ANK E0h..FFh and JIS rows 9ku..11ku,
  88ku..92ku (the machine-dependent blocks).
- `--banks` — BIOS banks directory (default: the repo's
  `build/banks`); `--runner` — path to `pc98_basic.py`
  (default: the sibling tool).

The script boots the PC-98 BASIC tool's machine model, writes the chart
into text RAM, renders one frame, and compares each cell's
pixels with the font data read through the tool's Font class.
Font-blank cells are reported per class as coverage
information; any cell that renders differently from the font
data is a problem and makes the script exit non-zero.
Requires the PC-98 BASIC tool's environment (Unicorn, pygame, numpy) and a
display (or Xvfb).
