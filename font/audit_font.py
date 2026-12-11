#!/usr/bin/env python3
"""Coverage audit for the project's own PC-98 font image.

(c) @saitamanistan

Implements the self-audit of spec/font/font.md section 7:

  * the image is exactly 0x46800 bytes;
  * every required cell (spec section 4) carries a glyph --
    non-blank and not the section 5.6 placeholder;
  * every blank-by-design cell is blank;
  * the 8x8 ANK area is the row-pair OR-merge of the 8x16 area
    (spec 5.3);
  * with --bdf-dir, the JIS X 0208 base area matches the base
    BDF's glyph inventory exactly (which cells carry glyphs;
    shapes are the build's business, rendering is the chart
    tool's);
  * with --genuine, an existence-only comparison against a
    reference font image: cells non-blank there but blank or
    placeholder here are reported.  Bitmaps are never compared
    (clean-room rule, spec section 1).

Placeholder cells are counted and reported as UNIMPLEMENTED:
the audit exits non-zero while any required cell is blank or a
placeholder, so a finished image is the one that passes.

Usage:
    audit_font.py IMAGE [--bdf-dir DIR] [--genuine IMAGE]
"""

import argparse
import os
import sys

IMG_SIZE = 0x46800
ANK8_OFF = 0x00000
ANK16_OFF = 0x00800
KANJI_OFF = 0x01800
ROW_STRIDE = 0xC00


def placeholder16():
    return [((1 << (15 - y)) | (1 << y)) for y in range(16)]


def placeholder8():
    rows = []
    for y in range(16):
        x = round(y * 7 / 15)
        rows.append((1 << (7 - x)) | (1 << x))
    return rows


PH16 = placeholder16()
PH8 = placeholder8()


class Image:
    def __init__(self, data):
        self.data = data

    def ank16(self, code):
        off = ANK16_OFF + code * 16
        return list(self.data[off:off + 16])

    def ank8(self, code):
        off = ANK8_OFF + code * 8
        return list(self.data[off:off + 8])

    def kanji(self, row, cell):
        off = KANJI_OFF + (row - 0x21) * ROW_STRIDE \
            + (cell - 0x20) * 32
        return list(self.data[off:off + 32])

    @staticmethod
    def blank(cell_bytes):
        return not any(cell_bytes)

    def kanji_is_placeholder(self, row, cell):
        b = self.kanji(row, cell)
        left = [b[i] for i in range(16)]
        right = [b[16 + i] for i in range(16)]
        ph_left = [(v >> 8) & 0xFF for v in PH16]
        ph_right = [v & 0xFF for v in PH16]
        return left == ph_left and right == ph_right


def bdf_inventory(path):
    """Set of ENCODING values present in a BDF (audit-side,
    deliberately independent of the builder's parser)."""
    encs = set()
    with open(path, encoding="ascii", errors="replace") as f:
        for line in f:
            if line.startswith("ENCODING "):
                encs.add(int(line.split()[1]))
    return encs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--bdf-dir")
    ap.add_argument("--genuine")
    args = ap.parse_args()

    data = open(args.image, "rb").read()
    img = Image(data)
    hard_fail = []
    unimplemented = []          # (where, label)

    def fail(msg):
        hard_fail.append(msg)

    # ---- size
    if len(data) != IMG_SIZE:
        fail("size %d != %d" % (len(data), IMG_SIZE))
        print("FAIL size: %d != %d" % (len(data), IMG_SIZE))
        return 1
    print("size: OK (%d bytes)" % len(data))

    # ---- ANK 8x16 coverage
    required = (list(range(0x01, 0x20)) + list(range(0x21, 0x7F))
                + list(range(0x80, 0xA0)) + list(range(0xA1, 0xE0))
                + list(range(0xE0, 0xF0)) + list(range(0xF0, 0xF8))
                + [0xFC])
    blank_design = [0x00, 0x20, 0x7F, 0xA0] \
        + list(range(0xF8, 0xFC)) + list(range(0xFD, 0x100))
    n_ph = 0
    for code in required:
        cell = img.ank16(code)
        if Image.blank(cell):
            fail("ANK %02Xh required but blank" % code)
        elif cell == PH8:
            unimplemented.append(("ank", "%02Xh" % code))
            n_ph += 1
    for code in blank_design:
        if not Image.blank(img.ank16(code)):
            fail("ANK %02Xh blank-by-design but has ink" % code)
    print("ANK 8x16: %d required cells, %d placeholder"
          % (len(required), n_ph))

    # ---- ANK 8x8 derivation consistency (spec 5.3)
    # 0x20..0x7E come from native 8x8 ASCII (font8x8_basic.h);
    # all other codes are row-pair OR-merged from 8x16.
    bad = 0
    for code in range(0x100):
        if 0x20 <= code <= 0x7E:
            if code >= 0x21 and not any(img.ank8(code)):
                bad += 1
            continue
        rows = img.ank16(code)
        expect = [rows[2 * i] | rows[2 * i + 1] for i in range(8)]
        if img.ank8(code) != expect:
            bad += 1
    if bad:
        fail("ANK 8x8 derivation mismatch on %d codes" % bad)
    print("ANK 8x8 derivation: %s" % ("OK" if not bad else
                                      "%d mismatch" % bad))

    # ---- kanji boundaries and blank rows
    for row in range(0x21, 0x7D):
        for cell in (0x20, 0x7F):
            if not Image.blank(img.kanji(row, cell)):
                fail("kanji row %02Xh boundary cell %02Xh has ink"
                     % (row, cell))
    for row in (0x2E, 0x2F, 0x75, 0x76, 0x77, 0x78):
        for ten in range(1, 95):
            if not Image.blank(img.kanji(row, ten + 0x20)):
                fail("kanji row %02Xh must be blank (ten %d)"
                     % (row, ten))
    print("kanji boundaries + blank rows: checked")

    # ---- JIS X 0208 base area vs the BDF inventory
    if args.bdf_dir:
        inv = bdf_inventory(os.path.join(args.bdf_dir,
                                         "shnmk16.bdf"))
        # (0x21, 0x21) is the ideographic space: its glyph is
        # legitimately blank, so it is not part of the
        # non-blank inventory.
        want = {(c >> 8, c & 0xFF) for c in inv
                if 0x21 <= (c >> 8) <= 0x74
                and 0x21 <= (c & 0xFF) <= 0x7E} - {(0x21, 0x21)}
        have = set()
        for row in list(range(0x21, 0x29)) + list(range(0x30, 0x75)):
            for ten in range(1, 95):
                if not Image.blank(img.kanji(row, ten + 0x20)):
                    have.add((row, ten + 0x20))
        missing = want - have
        extra = have - want
        if missing:
            fail("base area: %d BDF glyphs missing, e.g. %s"
                 % (len(missing), sorted(missing)[:5]))
        if extra:
            fail("base area: %d unexpected non-blank cells, e.g. %s"
                 % (len(extra), sorted(extra)[:5]))
        print("JIS base area: %d glyphs, %d missing, %d extra"
              % (len(want), len(missing), len(extra)))

    # ---- NEC rows (published inventories)
    nec_spec = [
        # (row, blank tens, required tens, label)
        (0x29, [], list(range(1, 95)), "9ku"),
        (0x2A, [], list(range(1, 95)), "10ku"),
        (0x2B, [1], list(range(2, 95)), "11ku"),
        (0x2C, list(range(1, 4)) + list(range(80, 95)),
         list(range(4, 80)), "12ku"),
        (0x79, [], list(range(1, 95)), "89ku"),
        (0x7A, [], list(range(1, 95)), "90ku"),
        (0x7B, [], list(range(1, 95)), "91ku"),
        (0x7C, [79, 80],
         [t for t in range(1, 95) if t not in (79, 80)], "92ku"),
    ]
    for row, blanks, reqs, label in nec_spec:
        ph = 0
        for ten in blanks:
            if not Image.blank(img.kanji(row, ten + 0x20)):
                fail("%s ten %d must be blank" % (label, ten))
        for ten in reqs:
            cell = img.kanji(row, ten + 0x20)
            if Image.blank(cell):
                fail("%s ten %d required but blank" % (label, ten))
            elif img.kanji_is_placeholder(row, ten + 0x20):
                unimplemented.append((label, "ten %d" % ten))
                ph += 1
        print("%s (row %02Xh): %d required, %d placeholder"
              % (label, row, len(reqs), ph))

    # ---- 13ku: inventory report only (the spec records the
    # genuine inventory as not yet verified)
    ph = nb = bl = 0
    for ten in range(1, 95):
        cell = img.kanji(0x2D, ten + 0x20)
        if Image.blank(cell):
            bl += 1
        elif img.kanji_is_placeholder(0x2D, ten + 0x20):
            ph += 1
            unimplemented.append(("13ku", "ten %d" % ten))
        else:
            nb += 1
    print("13ku (row 2Dh): %d glyphs, %d placeholder, %d blank "
          "(inventory report only)" % (nb, ph, bl))

    # ---- genuine comparison (existence only)
    if args.genuine:
        g = Image(open(args.genuine, "rb").read())
        cov_fail = []
        cov_unimp = []
        extra_ink = []
        for code in range(0x100):
            gb = not Image.blank(g.ank16(code))
            ob = not Image.blank(img.ank16(code))
            if gb and not ob:
                cov_fail.append("ANK %02Xh" % code)
            elif gb and img.ank16(code) == PH8:
                cov_unimp.append("ANK %02Xh" % code)
        for row in range(0x21, 0x7D):
            for ten in range(1, 95):
                cell = ten + 0x20
                gb = not Image.blank(g.kanji(row, cell))
                ob = not Image.blank(img.kanji(row, cell))
                if gb and not ob:
                    cov_fail.append("row %02Xh ten %d" % (row, ten))
                elif gb and img.kanji_is_placeholder(row, cell):
                    cov_unimp.append("row %02Xh ten %d" % (row, ten))
                elif ob and not gb:
                    extra_ink.append("row %02Xh ten %d" % (row, ten))
        print("genuine comparison (existence only):")
        print("  genuine non-blank, ours blank: %d" % len(cov_fail))
        for s in cov_fail[:20]:
            print("    -", s)
        print("  genuine non-blank, ours placeholder: %d"
              % len(cov_unimp))
        print("  ours non-blank, genuine blank (info): %d"
              % len(extra_ink))

    # ---- verdict
    print("\nUNIMPLEMENTED (placeholder) cells: %d"
          % len(unimplemented))
    from collections import Counter
    for where, n in sorted(Counter(w for w, _ in
                                   unimplemented).items()):
        print("  %-8s %d" % (where, n))
    if hard_fail:
        print("\nHARD FAILURES: %d" % len(hard_fail))
        for msg in hard_fail[:30]:
            print("  -", msg)
    if hard_fail or unimplemented:
        print("\nAUDIT: FAIL (font not finished)" if hard_fail
              else "\nAUDIT: INCOMPLETE (placeholders remain)")
        return 1
    print("\nAUDIT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
