#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assemble the bank container for the minimal BIOS.

Inputs:  src/bios/bios.bin (the flat E800h image, bank 5) and
         basic/basic.bin (the in-tree BASIC, bank 2; built
         by basic/'s own make, with its own size/checksum
         gates - it is copied byte for byte).
Output:  build/banks/ with both loader forms of the fork's
         firmware set: pc98bank0-7.bin and the split files
         pc98bios.bin (banks 5-7), pc98itf.bin (bank 4),
         pc98basic.bin (bank 2).

Bank 4 (the reset window) and bank 7 carry a far jump to
E800:0000 at offset 7FF0h - the reset vector reads bank 4
offset 7FF0h.  Banks 0, 1, 3 and 6 are empty in the minimal
set (no option-ROM banks).  Every bank this script composes
gets its last byte adjusted so the bank's byte sum is
0 mod 256 - this project's own packaging gate (the same
convention basic/'s fixbank.py applies to bank 2).
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")
BIOS = os.path.join(SRC, "bios")
OUT = os.path.join(ROOT, "build", "banks")
BANK = 32768
RESET_JMP = bytes([0xEA, 0x00, 0x00, 0x00, 0xE8])  # ljmp E800:0000


def finish(b):
    b[BANK - 1] = 0
    b[BANK - 1] = (-sum(b)) & 0xFF
    assert sum(b) % 256 == 0
    return bytes(b)


def blank(with_reset=False):
    b = bytearray(BANK)
    if with_reset:
        b[0x7FF0:0x7FF5] = RESET_JMP
    return finish(b)


def main():
    bios = open(os.path.join(BIOS, "bios.bin"), "rb").read()
    if len(bios) > BANK:
        print("bios.bin is %d bytes; bank 5 holds %d" % (len(bios), BANK))
        return 1
    basic = open(os.path.join(ROOT, "basic", "basic.bin"), "rb").read()
    if len(basic) != BANK:
        print("basic.bin is %d bytes; bank 2 must be %d"
              % (len(basic), BANK))
        return 1

    b5 = bytearray(BANK)
    b5[:len(bios)] = bios
    banks = [
        blank(),                    # 0: PCI window (absent)
        blank(),                    # 1: APIC window (absent)
        basic,                      # 2: BASIC (verbatim)
        blank(),                    # 3: IDE option ROM (absent)
        blank(with_reset=True),     # 4: ITF window / reset
        finish(b5),                 # 5: the minimal BIOS
        blank(),                    # 6: BIOS window, unused
        blank(with_reset=True),     # 7: top BIOS bank
    ]
    os.makedirs(OUT, exist_ok=True)
    for i, data in enumerate(banks):
        with open(os.path.join(OUT, "pc98bank%d.bin" % i), "wb") as f:
            f.write(data)
    with open(os.path.join(OUT, "pc98bios.bin"), "wb") as f:
        f.write(banks[5] + banks[6] + banks[7])
    with open(os.path.join(OUT, "pc98itf.bin"), "wb") as f:
        f.write(banks[4])
    with open(os.path.join(OUT, "pc98basic.bin"), "wb") as f:
        f.write(banks[2])
    print("banks written to %s (BIOS image %d bytes in bank 5)"
          % (OUT, len(bios)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
