#!/usr/bin/env python3
"""Build the project's own PC-98 font (kanji ROM) image.

(c) @saitamanistan

Implements spec/font/font.md:

  * layout of section 3 (one 0x46800-byte image, written under
    both loader names, pc98font.bin and font.rom),
  * base glyphs from the public-domain Shinonome 16-dot BDFs
    (section 2; provenance and the exact archive are recorded in
    NOTICE.md next to this file),
  * the generation rules of section 5 (ANK graphics, keisen,
    C0 mnemonics -- original drawings and pure geometry),
  * the placeholder policy of section 5.6 for required cells
    whose glyph is not made yet,
  * glyphs for the machine-dependent cells no public-domain
    source covers, from GNU Unifont (section 2.4, the secondary
    source approved by the project owner on 2026-12-05;
    provenance in NOTICE.md).

Mapping-first (kaz, 2026-12-04): where a code point's identity
is known and a glyph for that identity already exists in the
base font, the base glyph is reused (possibly narrowed to half
width) instead of generating a new shape.  This applies to the
keisen row 12ku (identities U+2500..U+254B, per the published
box-drawing tables), the two-byte halfwidth rows 9ku..11ku
(identities per the published PC-9800 machine-dependent
character tables), NEC special row 13ku cells whose identity is
a JIS X 0208 glyph, and the ANK E0h..FFh cells whose identity is
a JIS X 0208 glyph.  Everything else in those areas is drawn
originally, generated geometrically, or left as a placeholder,
exactly as recorded in NOTICE.md.

Usage:
    build_font.py --bdf-dir DIR --unifont-bdf FILE --out-dir DIR

--bdf-dir holds shnmk16.bdf and shnm8x16r.bdf from the recorded
Shinonome archive; --unifont-bdf is the recorded GNU Unifont
BDF (the Japanese variant; see NOTICE.md).  The build reads
nothing else and fails if the output size is not exactly
0x46800 bytes.
"""

import argparse
import json
import os
import re
import sys
import unicodedata

IMG_SIZE = 0x46800
ANK8_OFF = 0x00000
ANK16_OFF = 0x00800
KANJI_OFF = 0x01800
ROW_STRIDE = 0xC00


# ---------------------------------------------------------------- BDF input

def bdf_widths(path):
    """Map ENCODING -> BBX width for a BDF.

    The Unifont input mixes 8- and 16-wide glyphs; the builder
    needs each glyph's drawn width to convert it into the
    ROM's fixed cells.
    """
    widths = {}
    enc = None
    with open(path, encoding="ascii", errors="replace") as f:
        for line in f:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "ENCODING":
                enc = int(parts[1])
            elif parts[0] == "BBX" and enc is not None:
                widths[enc] = int(parts[1])
                enc = None
    return widths


def parse_bdf(path):
    """Parse a fixed-cell BDF.  Returns {encoding: [16 row ints]}.

    Row ints carry the cell's pixels with the most significant
    bit as the leftmost pixel (16-bit rows for a 16-wide cell,
    8-bit rows for an 8-wide cell).  Glyphs are placed into the
    cell through their BBX against the font ascent, so a glyph
    smaller than the cell lands where the font designer put it.
    """
    glyphs = {}
    cell_w = cell_h = ascent = None
    enc = bbx = None
    bitmap = []
    in_bitmap = False
    with open(path, encoding="ascii", errors="replace") as f:
        for line in f:
            parts = line.split()
            if not parts:
                continue
            key = parts[0]
            if key == "FONTBOUNDINGBOX":
                cell_w, cell_h = int(parts[1]), int(parts[2])
            elif key == "FONT_ASCENT":
                ascent = int(parts[1])
            elif key == "ENCODING":
                enc = int(parts[1])
            elif key == "BBX":
                bbx = tuple(int(p) for p in parts[1:5])
            elif key == "BITMAP":
                in_bitmap = True
                bitmap = []
            elif key == "ENDCHAR":
                if enc is not None and bbx is not None:
                    glyphs[enc] = _place(bitmap, bbx, cell_w, cell_h,
                                         ascent)
                enc = bbx = None
                in_bitmap = False
            elif in_bitmap:
                bitmap.append(parts[0])
    return glyphs


def _place(bitmap, bbx, cell_w, cell_h, ascent):
    w, h, xoff, yoff = bbx
    rows = [0] * cell_h
    top = ascent - (yoff + h)
    for j, hexrow in enumerate(bitmap):
        y = top + j
        if not 0 <= y < cell_h:
            continue
        value = int(hexrow, 16)
        nbits = len(hexrow) * 4
        bits = value >> (nbits - w) if nbits > w else value
        for i in range(w):
            if bits & (1 << (w - 1 - i)):
                x = xoff + i
                if 0 <= x < cell_w:
                    rows[y] |= 1 << (cell_w - 1 - x)
    return rows


# ---------------------------------------------------------------- glyph ops

def narrow16to8(rows):
    """OR-merge column pairs of a 16-wide glyph into 8-wide rows."""
    out = []
    for v in rows:
        b = 0
        for i in range(8):
            if (v >> (14 - 2 * i)) & 0x3:
                b |= 1 << (7 - i)
        out.append(b)
    return out


def widen8to16(rows):
    """Stretch an 8-wide glyph to the full 16-wide cell.

    The BDF parser places an 8-wide glyph in the left half of
    the 16-wide cell; this doubles each pixel column, the
    inverse of narrow16to8.  Used for the Unifont glyphs that
    are drawn on an 8-wide cell (some symbols, and the
    box-drawing cell of keisen ten 21).
    """
    out = []
    for v in rows:
        w = 0
        for i in range(8):
            if v & (1 << (15 - i)):
                w |= 0x3 << (14 - 2 * i)
        out.append(w)
    return out


def halfwidth_cell(rows16):
    """Place a 16-wide glyph, narrowed, in the left half of a cell."""
    left = narrow16to8(rows16)
    return [(b << 8) for b in left]


def scale_to(rows, tw, th):
    """OR-group a 16x16 glyph down to tw x th rows of 16-bit ints,
    centred in the 16-wide cell (used inside drawn composites)."""
    bands = []
    for ty in range(th):
        y0 = ty * 16 // th
        y1 = max(y0 + 1, (ty + 1) * 16 // th)
        bands.append((y0, y1))
    xoff = (16 - tw) // 2
    yoff = (16 - th) // 2
    out = [0] * 16
    for ty, (y0, y1) in enumerate(bands):
        v = 0
        for tx in range(tw):
            x0 = tx * 16 // tw
            x1 = max(x0 + 1, (tx + 1) * 16 // tw)
            hit = any((rows[y] >> (15 - x)) & 1
                      for y in range(y0, y1) for x in range(x0, x1))
            if hit:
                v |= 1 << (15 - (xoff + tx))
        out[yoff + ty] = v
    return out


def placeholder(width):
    """The section 5.6 placeholder: two diagonals across the cell."""
    rows = []
    for y in range(16):
        if width == 16:
            rows.append((1 << (15 - y)) | (1 << y))
        else:
            x = round(y * 7 / 15)
            rows.append((1 << (7 - x)) | (1 << x))
    return rows


# ------------------------------------------------------- tiny 3x5 alphabet
# Original 3x5 letterforms, drawn for this project (the technique
# and the two-letter label texts are the prior art of spec 5.4;
# the letter shapes here are our own drawing).

TINY = {
    "A": ("010", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("011", "100", "100", "100", "011"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("011", "100", "101", "101", "011"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "010"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("101", "111", "111", "101", "101"),
    "O": ("010", "101", "101", "101", "010"),
    "P": ("110", "101", "110", "100", "100"),
    "Q": ("010", "101", "101", "010", "001"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("011", "100", "010", "001", "110"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("110", "001", "010", "100", "111"),
    "3": ("110", "001", "010", "001", "110"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "110", "001", "110"),
    "6": ("011", "100", "110", "101", "010"),
    "7": ("111", "001", "001", "010", "010"),
    "8": ("010", "101", "010", "101", "010"),
    "9": ("010", "101", "011", "001", "110"),
    "o": ("000", "000", "010", "101", "010"),
}


def tiny_text(text, cell_w):
    """Render a short string in the tiny alphabet into cell rows.

    Returns 16 rows of cell_w-bit ints, the text centred.  Each
    character is 3 px wide with a 1 px gap, 5 px tall, placed at
    rows 5..9.
    """
    width = 4 * len(text) - 1
    x0 = (cell_w - width) // 2
    rows = [0] * 16
    for ci, ch in enumerate(text):
        glyph = TINY[ch]
        for r in range(5):
            v = 0
            for i, px in enumerate(glyph[r]):
                if px == "1":
                    v |= 1 << (cell_w - 1 - (x0 + ci * 4 + i))
            rows[5 + r] |= v
    return rows


# Labels for C0 controls 01h..1Bh (spec 5.4; VT is labelled HM
# and FF is labelled CL, following the established table).
C0_LABELS = [
    "SH", "SX", "EX", "ET", "EQ", "AK", "BL", "BS", "HT", "LF",
    "HM", "CL", "CR", "SO", "SI", "DE", "D1", "D2", "D3", "D4",
    "NK", "SN", "EB", "CN", "EM", "SB", "EC",
]


def arrow_glyph(code):
    """Geometric arrows for 1Ch..1Fh: ->, <-, up, down (spec 5.4)."""
    rows = [0] * 16
    if code in (0x1C, 0x1D):                    # horizontal arrows
        rows[7] = rows[8] = 0xFF
        for i, bits in enumerate((0x01, 0x03, 0x07)):
            rows[4 + i] |= bits                 # head above the shaft
            rows[11 - i] |= bits                # head below the shaft
        if code == 0x1D:                        # mirror for left
            rows = [_mirror8(v) for v in rows]
    else:                                       # vertical arrows
        for r in range(16):
            rows[r] = 0x18
        if code == 0x1E:                        # up
            tip = (0x18, 0x3C, 0x7E, 0xFF)
            for i, bits in enumerate(tip):
                rows[i] = bits
        else:                                   # down
            tip = (0xFF, 0x7E, 0x3C, 0x18)
            for i, bits in enumerate(tip):
                rows[15 - i] = bits
    return rows


def _mirror8(v):
    out = 0
    for i in range(8):
        if v & (1 << i):
            out |= 1 << (7 - i)
    return out


# ------------------------------------------------------------ ANK graphics
# Identities (published ANK table, with three placements
# corrected by the measured genuine layout, 2026-12-09 --
# bar positions and counts only, no bitmap data):
# 80h..87h lower blocks of growing height, 88h..8Eh left bars
# of ASCENDING width (88h = one eighth, 8Eh = seven eighths),
# 8Fh..9Bh line junctions on a spine (vertical column 4,
# horizontal row 8), 94h a horizontal rule on the top row
# alone, 95h the horizontal rule at the spine, 96h the
# vertical spine alone, 97h the right edge, 9Ch..9Fh rounded
# corners.  Pure segment geometry (spec 5.1).  The table as
# first recorded had 94h/95h exchanged and the 88h..8Eh
# ramp running the other way.

_VBAR = 0x08
_STUB_RIGHT = 0xF8        # spine row, left edge to spine column
_STUB_LEFT = 0x0F         # spine row, spine column to right edge

_JUNCTIONS = {
    0x8F: (True, True, True, True),       # cross
    0x90: (True, False, True, True),      # T, stem up
    0x91: (False, True, True, True),      # T, stem down
    0x92: (True, True, False, True),      # T, stem right
    0x93: (True, True, True, False),      # T, stem left
    0x98: (False, True, True, False),     # corner down+right
    0x99: (False, True, False, True),     # corner down+left
    0x9A: (True, False, True, False),     # corner up+right
    0x9B: (True, False, False, True),     # corner up+left
}

_ARCS = {
    0x9C: (8, (0x01, 0x02, 0x04, 0x04, 0x08, 0x08, 0x08, 0x08)),
    0x9D: (8, (0xC0, 0x20, 0x10, 0x10, 0x08, 0x08, 0x08, 0x08)),
    0x9E: (0, (0x08, 0x08, 0x08, 0x08, 0x08, 0x04, 0x04, 0x02, 0x01)),
    0x9F: (0, (0x08, 0x08, 0x08, 0x08, 0x08, 0x10, 0x10, 0x20, 0xC0)),
}


def ank_graphic(code):
    rows = [0] * 16
    if 0x80 <= code <= 0x87:
        filled = (code - 0x80 + 1) * 2
        for r in range(16 - filled, 16):
            rows[r] = 0xFF
    elif 0x88 <= code <= 0x8E:
        # left bars of ASCENDING width: 88h is the one-eighth
        # block, 8Eh the seven-eighths (measured genuine
        # layout, 2026-12-09).  Width in pixels = code - 0x87.
        w = code - 0x87
        rows = [(0xFF << (8 - w)) & 0xFF] * 16
    elif code in _JUNCTIONS:
        up, down, left, right = _JUNCTIONS[code]
        for r in range(16):
            if r < 8:
                rows[r] = _VBAR if up else 0
            elif r > 8:
                rows[r] = _VBAR if down else 0
        if left and right:
            rows[8] = 0xFF
        elif right:
            rows[8] = _STUB_RIGHT
        elif left:
            rows[8] = _STUB_LEFT
    elif code == 0x94:
        rows[0] = 0xFF            # horizontal rule, top row
    elif code == 0x95:
        rows[8] = 0xFF            # horizontal rule at the spine
    elif code == 0x96:
        rows = [_VBAR] * 16
    elif code == 0x97:
        rows = [0x01] * 16
    elif code in _ARCS:
        start, pattern = _ARCS[code]
        for i, bits in enumerate(pattern):
            rows[start + i] = bits
    return rows


# ------------------------------------------------------------- box drawing
# Keisen geometry calibrated against the base font's own JIS
# X 0208 row 0x28 glyphs (measured): the light spine is index
# 7, a heavy line extends one more index (7..8).

def _box_glyph(cp):
    """Rasterise U+2500..U+254B from its Unicode name.

    Returns 16 rows of 16-bit ints, or None outside the range.
    """
    if not 0x2500 <= cp <= 0x254B:
        return None
    name = unicodedata.name(chr(cp))
    s = name[len("BOX DRAWINGS "):]
    dash = 0
    if "TRIPLE DASH" in s:
        dash = 3
        s = s.replace("TRIPLE DASH ", "").replace(" DASH", "")
    elif "QUADRUPLE DASH" in s:
        dash = 4
        s = s.replace("QUADRUPLE DASH ", "").replace(" DASH", "")
    arms = {}
    cur = "LIGHT"
    for part in s.split(" AND "):
        toks = part.split()
        weight = None
        dirs = []
        for t in toks:
            if t in ("LIGHT", "HEAVY"):
                weight = t
            elif t in ("UP", "DOWN", "LEFT", "RIGHT",
                       "HORIZONTAL", "VERTICAL"):
                dirs.append(t)
        if weight:
            cur = weight
        for d in dirs:
            if d == "HORIZONTAL":
                arms["LEFT"] = arms["RIGHT"] = cur
            elif d == "VERTICAL":
                arms["UP"] = arms["DOWN"] = cur
            else:
                arms[d] = cur
    if not arms:
        return None
    rows = [0] * 16

    def hbar(weight, cols):
        rs = (7,) if weight == "LIGHT" else (7, 8)
        for r in rs:
            for c in cols:
                rows[r] |= 1 << (15 - c)

    def vbar(weight, rws):
        cs = (7,) if weight == "LIGHT" else (7, 8)
        for c in cs:
            for r in rws:
                rows[r] |= 1 << (15 - c)

    if dash:
        if dash == 3:
            segs = [(0, 3), (6, 9), (12, 15)]
        else:
            segs = [(0, 2), (4, 6), (9, 11), (13, 15)]
        if "LEFT" in arms or "RIGHT" in arms:
            w = arms.get("LEFT", arms.get("RIGHT"))
            for a, b in segs:
                hbar(w, range(a, b + 1))
        if "UP" in arms or "DOWN" in arms:
            w = arms.get("UP", arms.get("DOWN"))
            cs = (7,) if w == "LIGHT" else (7, 8)
            for a, b in segs:
                for r in range(a, b + 1):
                    for c in cs:
                        rows[r] |= 1 << (15 - c)
        return rows
    if "LEFT" in arms:
        hbar(arms["LEFT"], range(0, 9))
    if "RIGHT" in arms:
        hbar(arms["RIGHT"], range(7, 16))
    if "UP" in arms:
        vbar(arms["UP"], range(0, 9))
    if "DOWN" in arms:
        vbar(arms["DOWN"], range(7, 16))
    return rows


# JIS X 0208 row 0x28 (keisen) cell -> Unicode identity.  This is
# the published JIS assignment (see the box-drawing element
# tables); it is the mapping route for row 12ku below.
JIS28_UNICODE = {
    0x21: 0x2500, 0x22: 0x2502, 0x23: 0x250C, 0x24: 0x2510,
    0x25: 0x2518, 0x26: 0x2514, 0x27: 0x251C, 0x28: 0x252C,
    0x29: 0x2524, 0x2A: 0x2534, 0x2B: 0x253C, 0x2C: 0x2501,
    0x2D: 0x2503, 0x2E: 0x250F, 0x2F: 0x2513, 0x30: 0x251B,
    0x31: 0x2517, 0x32: 0x2523, 0x33: 0x2533, 0x34: 0x252B,
    0x35: 0x253B, 0x36: 0x254B, 0x37: 0x2520, 0x38: 0x252F,
    0x39: 0x2528, 0x3A: 0x2537, 0x3B: 0x253F, 0x3C: 0x251D,
    0x3D: 0x2530, 0x3E: 0x2525, 0x3F: 0x2538, 0x40: 0x2542,
}
UNICODE_JIS28 = {v: k for k, v in JIS28_UNICODE.items()}


# ------------------------------------------------- supersampled shape draw
# Original constructions for the ANK E0h..FFh identities that no
# base glyph covers: suits, triangles and double-line pieces,
# drawn as continuous shapes and supersampled 4x4 per pixel.

def _raster(width, inside):
    rows = []
    for y in range(16):
        v = 0
        for x in range(width):
            hit = 0
            for sy in range(4):
                for sx in range(4):
                    if inside(x + (sx + 0.5) / 4, y + (sy + 0.5) / 4):
                        hit += 1
            if hit >= 8:
                v |= 1 << (width - 1 - x)
        rows.append(v)
    return rows


def _disc(cx, cy, r):
    return lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _poly(points):
    def inside(x, y):
        # even-odd point in polygon
        c = False
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 > y) != (y2 > y):
                xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                if x < xin:
                    c = not c
        return c
    return inside


def _any(*preds):
    return lambda x, y: any(p(x, y) for p in preds)


def _dist_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy)
                     / (dx * dx + dy * dy)))
    cx, cy = ax + t * dx, ay + t * dy
    return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5


def ank_e0_ff(code, kanji):
    """Glyph for ANK E0h..F7h/FCh, or None to leave the default.

    kanji maps a JIS X 0208 code to its 16-wide base glyph.
    Returns (rows, source-tag).
    """
    if code == 0xE0:      # double horizontal rule
        rows = [0] * 16
        rows[6] = rows[9] = 0xFF
        return rows, "generated"
    if code in (0xE1, 0xE3):   # vertical + double arm
        rows = [0x08] * 16
        cols = range(4, 8) if code == 0xE1 else range(0, 5)
        for r in (6, 9):
            for c in cols:
                rows[r] |= 1 << (7 - c)
        return rows, "generated"
    if code == 0xE2:      # vertical single + horizontal double
        # (the PC-98 tables' double-arm family; the PC-8001
        # table's vertical-double reading is not followed)
        rows = [0x08] * 16
        rows[6] = rows[9] = 0xFF
        return rows, "generated"
    if code == 0xE7:      # DISPUTED identity (see NOTICE.md)
        return placeholder(8), "placeholder"
    if 0xE4 <= code <= 0xE6:   # filled diagonal half-triangles
        if code == 0xE4:       # lower right
            pred = lambda x, y: x >= 7 - 7 * y / 15
        elif code == 0xE5:     # lower left
            pred = lambda x, y: x <= 7 * y / 15
        elif code == 0xE6:     # upper right
            pred = lambda x, y: x >= 7 * y / 15
        else:                  # upper left
            pred = lambda x, y: x <= 7 - 7 * y / 15
        return _raster(8, pred), "drawn"
    if code in (0xE8, 0xE9, 0xEA, 0xEB):   # suits, kaz's order
        stem = _poly([(2.9, 15.4), (5.1, 15.4), (4.35, 11.6),
                      (3.65, 11.6)])
        if code == 0xE8:       # spade
            pred = _any(_disc(2.2, 6.4, 2.4), _disc(5.8, 6.4, 2.4),
                        _poly([(0.3, 7.8), (7.7, 7.8), (4, 13.4)]),
                        stem)
        elif code == 0xE9:     # heart
            pred = _any(_disc(2.2, 5.6, 2.4), _disc(5.8, 5.6, 2.4),
                        _poly([(0.3, 7.0), (7.7, 7.0), (4, 14.8)]))
        elif code == 0xEA:     # diamond
            pred = _poly([(4, 1.2), (6.9, 8), (4, 14.8), (1.1, 8)])
        else:                  # club
            pred = _any(_disc(4, 4.2, 2.3), _disc(2.0, 8.4, 2.3),
                        _disc(6.0, 8.4, 2.3), stem)
        return _raster(8, pred), "drawn"
    if code == 0xEC:      # full circle, identity is JIS (0x21,0x7C)
        return narrow16to8(kanji[0x217C]), "derived"
    if code == 0xED:      # open circle, identity is JIS (0x21,0x7B)
        return narrow16to8(kanji[0x217B]), "derived"
    if code in (0xEE, 0xEF):   # diagonal lines
        if code == 0xEE:
            pred = lambda x, y: _dist_seg(x, y, 0, 16, 8, 0) <= 0.95
        else:
            pred = lambda x, y: _dist_seg(x, y, 0, 0, 8, 16) <= 0.95
        return _raster(8, pred), "generated"
    if code == 0xF0:      # diagonal cross
        pred = _any(lambda x, y: _dist_seg(x, y, 0, 0, 8, 16) <= 0.95,
                    lambda x, y: _dist_seg(x, y, 0, 16, 8, 0) <= 0.95)
        return _raster(8, pred), "generated"
    if 0xF1 <= code <= 0xF7:   # unit kanji, narrowed base glyphs
        jis = {0xF1: 0x315F, 0xF2: 0x472F, 0xF3: 0x376E,
               0xF4: 0x467C, 0xF5: 0x3B7E, 0xF6: 0x4A2C,
               0xF7: 0x4943}[code]
        return narrow16to8(kanji[jis]), "derived"
    return None


def keisen_cp(ten):
    """Unicode code point of the keisen at a ten of rows 11/12,
    or None where the sequence has no cell.

    Corrected alignment (identity investigation, 2026-12-04):
    the run is ten 4..79 = U+2500..U+254B in order; the
    published tables SKIP ten 21.  The 2026-12-05 re-check
    identified the ten-21 cell itself, at identity level, as
    U+2511 -- exactly the code point the sequence skips -- so
    ten 21 maps there and the run is continuous.
    """
    if ten == 21:
        return 0x2511
    if 4 <= ten <= 20:
        return 0x2500 + (ten - 4)
    if 22 <= ten <= 79:
        return 0x2512 + (ten - 22)
    return None


# ------------------------------------------------------------ NEC row data
# Two-byte halfwidth rows 9ku..11ku: identities from the
# published PC-9800 machine-dependent character tables (ku-ten
# -> Unicode).  Glyphs are the base font's glyph for the same
# identity, narrowed where the identity is fullwidth, placed in
# the left half of the cell.

# 10ku extra kana (ten 64..94) -> JIS X 0208 code of the
# fullwidth katakana of the same identity.
KU10_EXTRA_JIS = [
    0x2570, 0x2571, 0x256E, 0x2575, 0x2576, 0x2574, 0x252C,
    0x252E, 0x2530, 0x2532, 0x2534, 0x2536, 0x2538, 0x253A,
    0x253C, 0x253E, 0x2540, 0x2542, 0x2545, 0x2547, 0x2549,
    0x2550, 0x2551, 0x2553, 0x2554, 0x2556, 0x2557, 0x2559,
    0x255A, 0x255C, 0x255D,
]

# 11ku punctuation (ten 80..94) -> JIS X 0208 code.
KU11_PUNCT_JIS = {
    80: 0x212D, 81: 0x212F, 82: 0x2146, 83: 0x2148, 84: 0x214C,
    85: 0x214D, 86: 0x2152, 87: 0x2153, 88: 0x2154, 89: 0x2155,
    90: 0x2158, 91: 0x2159, 92: 0x215A, 93: 0x215B, 94: 0x213E,
}

# 13ku cells whose identity is a JIS X 0208 glyph (ten -> JIS).
KU13_JIS = {
    81: 0x2262, 82: 0x2261, 83: 0x2269, 86: 0x2265, 87: 0x225D,
    88: 0x225C, 91: 0x2268, 92: 0x2241, 93: 0x2240,
}

# 13ku circled-kanji composites (ten -> JIS code of the kanji).
KU13_CIRCLED_KANJI = {
    70: 0x3E65, 71: 0x4366, 72: 0x323C, 73: 0x3A38, 74: 0x3126,
}

# 13ku positions with no assigned character: the published
# mapping leaves them out, and the measured genuine ROM is
# blank there too.  Left blank (not placeholders -- they are
# not code points).  Ten 64 is NOT in this set: it is unmapped
# in the published table but carries ink in the genuine ROM,
# so it takes a placeholder like the other unidentified cells.
KU13_UNASSIGNED = {31, 55, 56, 57, 58, 59, 60, 61, 62}

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII",
         "IX", "X"]


def _circle16():
    return _raster(16, lambda x, y:
                   6.1 <= ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
                   <= 7.9)


def _overlay(a, b):
    return [x | y for x, y in zip(a, b)]


def _double_quote16(width, rising):
    """〝/〟 drawn as two parallel diagonal strokes (spec 5.5:
    original drawing; the published tables describe the shapes
    as // and \\\\ forms)."""
    if rising:
        pred = _any(
            lambda x, y: _dist_seg(x, y, 0.15 * width, 13,
                                   0.45 * width, 3) <= width * 0.07,
            lambda x, y: _dist_seg(x, y, 0.55 * width, 13,
                                   0.85 * width, 3) <= width * 0.07)
    else:
        pred = _any(
            lambda x, y: _dist_seg(x, y, 0.15 * width, 3,
                                   0.45 * width, 13) <= width * 0.07,
            lambda x, y: _dist_seg(x, y, 0.55 * width, 3,
                                   0.85 * width, 13) <= width * 0.07)
    return _raster(width, pred)


# ------------------------------------------------------------------- build

class Font:
    def __init__(self):
        self.img = bytearray(IMG_SIZE)
        self.counts = {}

    def tally(self, area, source):
        self.counts[(area, source)] = \
            self.counts.get((area, source), 0) + 1

    def put_ank16(self, code, rows, area, source):
        off = ANK16_OFF + code * 16
        self.img[off:off + 16] = bytes(rows)
        self.tally(area, source)

    def put_kanji(self, row, cell, rows, area, source):
        off = KANJI_OFF + (row - 0x21) * ROW_STRIDE \
            + (cell - 0x20) * 32
        data = bytearray()
        for v in rows:
            data.append((v >> 8) & 0xFF)
        for v in rows:
            data.append(v & 0xFF)
        self.img[off:off + 32] = bytes(data)
        self.tally(area, source)


# Rows 89ku..92ku (JIS rows 0x79..0x7C) -> Unicode identity
# per cell; the list is indexed by ten - 1 and 0 means the
# cell is unassigned (left blank).  Identities: the
# machine-dependent character investigation of 2026-12-04
# (CP932 cross-checked with the WHATWG index; the full table
# is font/missing-glyphs.md).  92ku tens 79/80 are unassigned
# in the mapping and blank in the genuine ROM: 0 here.
KU89_92_UNICODE = {
    0x79: [
        0x7E8A, 0x891C, 0x9348, 0x9288, 0x84DC, 0x4FC9,
        0x70BB, 0x6631, 0x68C8, 0x92F9, 0x66FB, 0x5F45,
        0x4E28, 0x4EE1, 0x4EFC, 0x4F00, 0x4F03, 0x4F39,
        0x4F56, 0x4F92, 0x4F8A, 0x4F9A, 0x4F94, 0x4FCD,
        0x5040, 0x5022, 0x4FFF, 0x501E, 0x5046, 0x5070,
        0x5042, 0x5094, 0x50F4, 0x50D8, 0x514A, 0x5164,
        0x519D, 0x51BE, 0x51EC, 0x5215, 0x529C, 0x52A6,
        0x52C0, 0x52DB, 0x5300, 0x5307, 0x5324, 0x5372,
        0x5393, 0x53B2, 0x53DD, 0xFA0E, 0x549C, 0x548A,
        0x54A9, 0x54FF, 0x5586, 0x5759, 0x5765, 0x57AC,
        0x57C8, 0x57C7, 0xFA0F, 0xFA10, 0x589E, 0x58B2,
        0x590B, 0x5953, 0x595B, 0x595D, 0x5963, 0x59A4,
        0x59BA, 0x5B56, 0x5BC0, 0x752F, 0x5BD8, 0x5BEC,
        0x5C1E, 0x5CA6, 0x5CBA, 0x5CF5, 0x5D27, 0x5D53,
        0xFA11, 0x5D42, 0x5D6D, 0x5DB8, 0x5DB9, 0x5DD0,
        0x5F21, 0x5F34, 0x5F67, 0x5FB7,
    ],
    0x7A: [
        0x5FDE, 0x605D, 0x6085, 0x608A, 0x60DE, 0x60D5,
        0x6120, 0x60F2, 0x6111, 0x6137, 0x6130, 0x6198,
        0x6213, 0x62A6, 0x63F5, 0x6460, 0x649D, 0x64CE,
        0x654E, 0x6600, 0x6615, 0x663B, 0x6609, 0x662E,
        0x661E, 0x6624, 0x6665, 0x6657, 0x6659, 0xFA12,
        0x6673, 0x6699, 0x66A0, 0x66B2, 0x66BF, 0x66FA,
        0x670E, 0xF929, 0x6766, 0x67BB, 0x6852, 0x67C0,
        0x6801, 0x6844, 0x68CF, 0xFA13, 0x6968, 0xFA14,
        0x6998, 0x69E2, 0x6A30, 0x6A6B, 0x6A46, 0x6A73,
        0x6A7E, 0x6AE2, 0x6AE4, 0x6BD6, 0x6C3F, 0x6C5C,
        0x6C86, 0x6C6F, 0x6CDA, 0x6D04, 0x6D87, 0x6D6F,
        0x6D96, 0x6DAC, 0x6DCF, 0x6DF8, 0x6DF2, 0x6DFC,
        0x6E39, 0x6E5C, 0x6E27, 0x6E3C, 0x6EBF, 0x6F88,
        0x6FB5, 0x6FF5, 0x7005, 0x7007, 0x7028, 0x7085,
        0x70AB, 0x710F, 0x7104, 0x715C, 0x7146, 0x7147,
        0xFA15, 0x71C1, 0x71FE, 0x72B1,
    ],
    0x7B: [
        0x72BE, 0x7324, 0xFA16, 0x7377, 0x73BD, 0x73C9,
        0x73D6, 0x73E3, 0x73D2, 0x7407, 0x73F5, 0x7426,
        0x742A, 0x7429, 0x742E, 0x7462, 0x7489, 0x749F,
        0x7501, 0x756F, 0x7682, 0x769C, 0x769E, 0x769B,
        0x76A6, 0xFA17, 0x7746, 0x52AF, 0x7821, 0x784E,
        0x7864, 0x787A, 0x7930, 0xFA18, 0xFA19, 0xFA1A,
        0x7994, 0xFA1B, 0x799B, 0x7AD1, 0x7AE7, 0xFA1C,
        0x7AEB, 0x7B9E, 0xFA1D, 0x7D48, 0x7D5C, 0x7DB7,
        0x7DA0, 0x7DD6, 0x7E52, 0x7F47, 0x7FA1, 0xFA1E,
        0x8301, 0x8362, 0x837F, 0x83C7, 0x83F6, 0x8448,
        0x84B4, 0x8553, 0x8559, 0x856B, 0xFA1F, 0x85B0,
        0xFA20, 0xFA21, 0x8807, 0x88F5, 0x8A12, 0x8A37,
        0x8A79, 0x8AA7, 0x8ABE, 0x8ADF, 0xFA22, 0x8AF6,
        0x8B53, 0x8B7F, 0x8CF0, 0x8CF4, 0x8D12, 0x8D76,
        0xFA23, 0x8ECF, 0xFA24, 0xFA25, 0x9067, 0x90DE,
        0xFA26, 0x9115, 0x9127, 0x91DA,
    ],
    0x7C: [
        0x91D7, 0x91DE, 0x91ED, 0x91EE, 0x91E4, 0x91E5,
        0x9206, 0x9210, 0x920A, 0x923A, 0x9240, 0x923C,
        0x924E, 0x9259, 0x9251, 0x9239, 0x9267, 0x92A7,
        0x9277, 0x9278, 0x92E7, 0x92D7, 0x92D9, 0x92D0,
        0xFA27, 0x92D5, 0x92E0, 0x92D3, 0x9325, 0x9321,
        0x92FB, 0xFA28, 0x931E, 0x92FF, 0x931D, 0x9302,
        0x9370, 0x9357, 0x93A4, 0x93C6, 0x93DE, 0x93F8,
        0x9431, 0x9445, 0x9448, 0x9592, 0xF9DC, 0xFA29,
        0x969D, 0x96AF, 0x9733, 0x973B, 0x9743, 0x974D,
        0x974F, 0x9751, 0x9755, 0x9857, 0x9865, 0xFA2A,
        0xFA2B, 0x9927, 0xFA2C, 0x999E, 0x9A4E, 0x9AD9,
        0x9ADC, 0x9B75, 0x9B72, 0x9B8F, 0x9BB1, 0x9BBB,
        0x9C00, 0x9D70, 0x9D6B, 0xFA2D, 0x9E19, 0x9ED1,
        0x0000, 0x0000, 0x2170, 0x2171, 0x2172, 0x2173,
        0x2174, 0x2175, 0x2176, 0x2177, 0x2178, 0x2179,
        0xFFE2, 0xFFE4, 0xFF07, 0xFF02,
    ],
}

KU13_UNIFONT = {
    32: 0x3349, 33: 0x3314, 34: 0x3322, 35: 0x334D,
    36: 0x3318, 37: 0x3327, 38: 0x3303, 39: 0x3336,
    40: 0x3351, 41: 0x3357, 42: 0x330D, 43: 0x3326,
    44: 0x3323, 45: 0x332B, 46: 0x334A, 47: 0x333B,
    48: 0x339C, 49: 0x339D, 50: 0x339E, 51: 0x338E,
    52: 0x338F, 53: 0x33C4, 54: 0x33A1, 63: 0x337B,
    64: 0x301D, 68: 0x2121, 75: 0x3232, 76: 0x3239,
    77: 0x337E, 78: 0x337D, 79: 0x337C, 80: 0x2252,
    84: 0x2211, 85: 0x221A, 89: 0x22BF, 90: 0x2235,
}

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII",
         "IX", "X"]


def _circle16():
    return _raster(16, lambda x, y:
                   6.1 <= ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
                   <= 7.9)


def _overlay(a, b):
    return [x | y for x, y in zip(a, b)]


def _double_quote16(width, rising):
    """〝/〟 drawn as two parallel diagonal strokes (spec 5.5:
    original drawing; the published tables describe the shapes
    as // and \\\\ forms)."""
    if rising:
        pred = _any(
            lambda x, y: _dist_seg(x, y, 0.15 * width, 13,
                                   0.45 * width, 3) <= width * 0.07,
            lambda x, y: _dist_seg(x, y, 0.55 * width, 13,
                                   0.85 * width, 3) <= width * 0.07)
    else:
        pred = _any(
            lambda x, y: _dist_seg(x, y, 0.15 * width, 3,
                                   0.45 * width, 13) <= width * 0.07,
            lambda x, y: _dist_seg(x, y, 0.55 * width, 3,
                                   0.85 * width, 13) <= width * 0.07)
    return _raster(width, pred)


# ------------------------------------------------------------------- build

class Font:
    def __init__(self):
        self.img = bytearray(IMG_SIZE)
        self.counts = {}

    def tally(self, area, source):
        self.counts[(area, source)] = \
            self.counts.get((area, source), 0) + 1

    def put_ank16(self, code, rows, area, source):
        off = ANK16_OFF + code * 16
        self.img[off:off + 16] = bytes(rows)
        self.tally(area, source)

    def put_kanji(self, row, cell, rows, area, source):
        off = KANJI_OFF + (row - 0x21) * ROW_STRIDE \
            + (cell - 0x20) * 32
        data = bytearray()
        for v in rows:
            data.append((v >> 8) & 0xFF)
        for v in rows:
            data.append(v & 0xFF)
        self.img[off:off + 32] = bytes(data)
        self.tally(area, source)


def parse_font8x8(path):
    """Parse dhepper/font8x8 font8x8_basic.h and bit-reverse LSB-left rows
    to the PC-98 MSB-left 8x8 row convention."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    glyphs = []
    pat = re.compile(r"\{\s*(0x[0-9A-Fa-f]{2}(?:\s*,\s*0x[0-9A-Fa-f]{2}){7})\s*\}")
    for m in pat.finditer(text):
        rows = []
        for hx in m.group(1).split(","):
            b = int(hx, 16)
            rev = 0
            for bit in range(8):
                if (b >> bit) & 1:
                    rev |= 1 << (7 - bit)
            rows.append(rev)
        glyphs.append(rows)
    if len(glyphs) < 128:
        raise SystemExit("font8x8_basic.h parsed only %d glyphs" % len(glyphs))
    return glyphs


def build(bdf_dir, unifont_bdf, font8x8_path=None):
    kanji = parse_bdf(os.path.join(bdf_dir, "shnmk16.bdf"))
    hankaku = parse_bdf(os.path.join(bdf_dir, "shnm8x16r.bdf"))
    if not kanji or not hankaku:
        raise SystemExit("BDF inputs missing or empty in " + bdf_dir)
    font8x8 = parse_font8x8(font8x8_path) if font8x8_path else None

    unifont = parse_bdf(unifont_bdf)
    uwidth = bdf_widths(unifont_bdf)
    if not unifont:
        raise SystemExit("Unifont BDF missing or empty: "
                         + unifont_bdf)
    needed = {cp for tab in KU89_92_UNICODE.values()
              for cp in tab if cp}
    needed |= set(KU13_UNIFONT.values())
    needed |= {0x2511, 0x2572}
    missing = sorted(cp for cp in needed
                     if cp not in unifont or not any(unifont[cp]))
    if missing:
        raise SystemExit("Unifont BDF lacks glyphs for: "
                         + ", ".join("U+%04X" % cp
                                     for cp in missing))

    def unifont16(cp):
        """The Unifont glyph of a code point as 16-wide rows,
        widened from its 8-wide cell where Unifont draws the
        glyph narrow."""
        rows = unifont[cp]
        if uwidth[cp] == 8:
            return widen8to16(rows)
        return rows
    f = Font()
    ank16 = {}                     # code -> 8-bit rows (for 8x8)

    # ---- ANK 8x16: C0 controls (drawn, spec 5.4)
    for i, label in enumerate(C0_LABELS):
        rows = tiny_text(label, 8)
        ank16[0x01 + i] = rows
        f.put_ank16(0x01 + i, rows, "ank_c0", "drawn")
    for code in (0x1C, 0x1D, 0x1E, 0x1F):
        rows = arrow_glyph(code)
        ank16[code] = rows
        f.put_ank16(code, rows, "ank_c0", "drawn")

    # ---- ANK 8x16: ASCII and halfwidth kana (base)
    for code in list(range(0x20, 0x7F)) + list(range(0xA1, 0xE0)):
        rows = hankaku[code]
        ank16[code] = rows
        area = "ank_ascii" if code < 0x7F else "ank_kana"
        f.put_ank16(code, rows, area, "base")

    # ---- ANK 8x16: graphics 80h..9Fh (generated, spec 5.1)
    for code in range(0x80, 0xA0):
        rows = ank_graphic(code)
        ank16[code] = rows
        f.put_ank16(code, rows, "ank_graphics", "generated")

    # ---- ANK 8x16: E0h..FFh (mapping-first, then drawn/generated)
    for code in range(0xE0, 0x100):
        got = ank_e0_ff(code, kanji)
        if got is not None:
            rows, source = got
            ank16[code] = rows
            f.put_ank16(code, rows, "ank_e0_ff", source)
        elif code == 0xFC:
            # U+2572, identified at identity level on
            # 2026-12-05 (see NOTICE.md).  Unifont draws it on
            # an 8-wide cell -- this area's own width -- so the
            # placed rows' high bytes are the glyph as-is.
            if uwidth[0x2572] != 8:
                raise SystemExit("Unifont U+2572 is not 8-wide")
            rows = [(v >> 8) & 0xFF for v in unifont[0x2572]]
            ank16[code] = rows
            f.put_ank16(code, rows, "ank_e0_ff", "unifont")
        else:
            f.tally("ank_e0_ff", "blank")

    # ---- ANK 8x8: printable ASCII from native 8x8 (spec 5.3),
    # all other codes derived from the finished 8x16 set
    for code in range(0x100):
        if font8x8 is not None and 0x20 <= code <= 0x7E:
            rows8 = font8x8[code]
        else:
            rows16 = ank16.get(code)
            if rows16 is None:
                continue
            rows8 = [rows16[2 * i] | rows16[2 * i + 1] for i in range(8)]
        off = ANK8_OFF + code * 8
        f.img[off:off + 8] = bytes(rows8)
    f.tally("ank_8x8", "derived")

    # ---- kanji area: base rows from the JIS X 0208 BDF
    for code, rows in sorted(kanji.items()):
        row, cell = code >> 8, code & 0xFF
        if 0x21 <= row <= 0x7C and 0x21 <= cell <= 0x7E:
            f.put_kanji(row, cell, rows, "kanji_jis", "base")

    # ---- keisen identities U+2500..U+254B, built once
    keisen = {}
    for cp in range(0x2500, 0x254C):
        if cp in UNICODE_JIS28:
            keisen[cp] = (kanji[(0x28 << 8) | UNICODE_JIS28[cp]],
                          "base")
        elif cp == 0x2511:
            # The ten-21 cell: no JIS glyph carries this
            # identity, so the secondary source supplies it
            # (section 2.4) instead of the geometric route.
            keisen[cp] = (unifont16(cp), "unifont")
        else:
            keisen[cp] = (_box_glyph(cp), "generated")

    # ---- row 12ku (0x2C): fullwidth keisen, ten 4..79 (ten
    # 21 = U+2511 via keisen_cp, from the secondary source).
    for ten in range(4, 80):
        cp = keisen_cp(ten)
        if cp is None:
            f.put_kanji(0x2C, ten + 0x20, placeholder(16),
                        "ku12_keisen", "placeholder")
            continue
        rows, source = keisen[cp]
        f.put_kanji(0x2C, ten + 0x20, rows, "ku12_keisen", source)

    # ---- row 9ku (0x29): two-byte halfwidth alphanumerics
    ku9_jis = {2: 0x2149, 3: 0x2274, 7: 0x2147}   # ", #, ' shapes
    for ten in range(1, 95):
        if ten in ku9_jis:
            rows = halfwidth_cell(kanji[ku9_jis[ten]])
            f.put_kanji(0x29, ten + 0x20, rows, "ku9", "derived")
        else:
            h = hankaku[0x20 + ten]
            rows = [(b << 8) for b in h]
            f.put_kanji(0x29, ten + 0x20, rows, "ku9", "base")

    # ---- row 10ku (0x2A): two-byte halfwidth kana
    for ten in range(1, 95):
        if ten <= 63:
            h = hankaku[0xA0 + ten]
            rows = [(b << 8) for b in h]
            f.put_kanji(0x2A, ten + 0x20, rows, "ku10", "base")
        else:
            jis = KU10_EXTRA_JIS[ten - 64]
            rows = halfwidth_cell(kanji[jis])
            f.put_kanji(0x2A, ten + 0x20, rows, "ku10", "derived")

    # ---- row 11ku (0x2B): two-byte halfwidth keisen + punctuation
    for ten in range(2, 95):
        if ten <= 3:
            rows = _double_quote16(8, rising=(ten == 2))
            rows = [(b << 8) for b in rows]
            f.put_kanji(0x2B, ten + 0x20, rows, "ku11", "drawn")
        elif ten <= 79:
            cp = keisen_cp(ten)
            if cp is None:
                f.put_kanji(0x2B, ten + 0x20, placeholder(16),
                            "ku11", "placeholder")
                continue
            rows = halfwidth_cell(keisen[cp][0])
            f.put_kanji(0x2B, ten + 0x20, rows, "ku11", "derived")
        else:
            rows = halfwidth_cell(kanji[KU11_PUNCT_JIS[ten]])
            f.put_kanji(0x2B, ten + 0x20, rows, "ku11", "derived")

    # ---- row 13ku (0x2D): NEC special characters
    circle = _circle16()
    for ten in range(1, 94):
        cell = ten + 0x20
        if ten in KU13_JIS:
            f.put_kanji(0x2D, cell, kanji[KU13_JIS[ten]],
                        "ku13", "base")
        elif 1 <= ten <= 20:                       # circled numbers
            n = ten
            text = str(n)
            digits = tiny_text(text, 16)
            f.put_kanji(0x2D, cell, _overlay(circle, digits),
                        "ku13", "drawn")
        elif 21 <= ten <= 30:                      # roman numerals
            rows = tiny_text(ROMAN[ten - 21], 16)
            f.put_kanji(0x2D, cell, rows, "ku13", "drawn")
        elif ten in (65, 66):                      # fullwidth quotes
            rows = _double_quote16(16, rising=(ten == 65))
            f.put_kanji(0x2D, cell, rows, "ku13", "drawn")
        elif ten == 67:                            # No. sign
            rows = tiny_text("No", 16)
            for c in range(3, 13):
                rows[11] |= 1 << (15 - c)
            f.put_kanji(0x2D, cell, rows, "ku13", "drawn")
        elif ten == 69:                            # TEL sign
            rows = tiny_text("TEL", 16)
            f.put_kanji(0x2D, cell, rows, "ku13", "drawn")
        elif ten in KU13_CIRCLED_KANJI:            # circled kanji
            inner = scale_to(kanji[KU13_CIRCLED_KANJI[ten]], 10, 10)
            f.put_kanji(0x2D, cell, _overlay(circle, inner),
                        "ku13", "drawn")
        elif ten in KU13_UNIFONT:            # secondary source
            f.put_kanji(0x2D, cell,
                        unifont16(KU13_UNIFONT[ten]),
                        "ku13", "unifont")
        elif ten in KU13_UNASSIGNED:
            f.tally("ku13", "blank")
        else:
            f.put_kanji(0x2D, cell, placeholder(16),
                        "ku13", "placeholder")

    # ---- rows 88ku..92ku (0x78..0x7C).  88ku is unassigned
    # in the PC-98 character set and its genuine ROM area is
    # unprogrammed: blank, never a placeholder (the owner's
    # rule, 2026-12-05).  Rows 89ku..92ku are the NEC-selected
    # IBM extension characters: every identified cell takes
    # the Unifont glyph of its recorded code point (secondary
    # source, section 2.4); the unassigned cells (92ku tens
    # 79/80) are blank, as in the genuine ROM.
    for ten in range(1, 95):
        f.tally("ku88_92", "blank")
    for row in (0x79, 0x7A, 0x7B, 0x7C):
        for ten in range(1, 95):
            cp = KU89_92_UNICODE[row][ten - 1]
            if cp == 0:
                f.tally("ku88_92", "blank")
                continue
            f.put_kanji(row, ten + 0x20, unifont16(cp),
                        "ku88_92", "unifont")


    if len(f.img) != IMG_SIZE:
        raise SystemExit("size mismatch: %d != %d"
                         % (len(f.img), IMG_SIZE))
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bdf-dir", required=True)
    ap.add_argument("--font8x8")
    ap.add_argument("--unifont-bdf", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    f = build(args.bdf_dir, args.unifont_bdf, args.font8x8)
    os.makedirs(args.out_dir, exist_ok=True)
    for name in ("pc98font.bin", "font.rom"):
        with open(os.path.join(args.out_dir, name), "wb") as out:
            out.write(f.img)
    manifest = {("%s/%s" % k): v for k, v in
                sorted(f.counts.items())}
    with open(os.path.join(args.out_dir, "manifest.json"), "w") as m:
        json.dump(manifest, m, indent=1, sort_keys=True)
    print("built %d bytes -> %s/{pc98font.bin,font.rom}"
          % (len(f.img), args.out_dir))
    for (area, source), n in sorted(f.counts.items()):
        print("  %-14s %-11s %d" % (area, source, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
