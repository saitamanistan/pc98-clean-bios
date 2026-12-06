#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assemble the bank container for the minimal BIOS.

Inputs:  src/bios/bios.bin (the flat E800h image, bank 5),
         basic/basic.bin (the in-tree BASIC, bank 2), and
         basic/basic_gfx_ext.bin (BASIC graphics helper, bank 6).
Output:  build/banks/ with both loader forms of the fork's
         firmware set: pc98bank0-7.bin and the split files
         pc98bios.bin (banks 5-7), pc98itf.bin (bank 4),
         pc98basic.bin (bank 2).

Bank 4 (the reset window) and bank 7 carry a far jump to
E800:0000 at offset 7FF0h - the reset vector reads bank 4
offset 7FF0h. Banks 0, 1 and 3 are empty in the minimal
set (no option-ROM banks). Every bank this script composes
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
# At F800:7FF0 (FFFF0h): switch F8000h window to bank 7 (port 043Dh = 12h)
# and far-jump to BIOS entry at F800:0000. Placed identically in bank 4 (ITF)
# and bank 7 (BIOS) so the transition across the bank switch is seamless.
RESET_JMP = bytes([
    0xB0, 0x12,                     # mov al, 0x12
    0xBA, 0x3D, 0x04,               # mov dx, 0x043D
    0xEE,                           # out dx, al
    0xEA, 0x00, 0x00, 0x00, 0xF8,   # ljmp F800:0000
])


def finish(b):
    b[BANK - 1] = 0
    b[BANK - 1] = (-sum(b)) & 0xFF
    assert sum(b) % 256 == 0
    return bytes(b)


def blank(with_reset=False):
    b = bytearray(BANK)
    if with_reset:
        b[0x7FF0:0x7FF0 + len(RESET_JMP)] = RESET_JMP
    return finish(b)


def write_atomic(path, data):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def main():
    bios = open(os.path.join(BIOS, "bios.bin"), "rb").read()
    if len(bios) > BANK:
        print("bios.bin is %d bytes; bank 5 holds %d" % (len(bios), BANK))
        return 1
    basic = open(os.path.join(ROOT, "basic", "basic.bin"), "rb").read()
    if len(basic) != 2 * BANK:
        print("basic.bin is %d bytes; banks 5-6 must be %d"
              % (len(basic), 2 * BANK))
        return 1

    b5 = bytearray(basic[:BANK])
    b6 = bytearray(basic[BANK:2 * BANK])
    b7 = bytearray(BANK)
    b7[:len(bios)] = bios
    cold_path = os.path.join(ROOT, "basic", "basic_cold.bin")
    if os.path.exists(cold_path):
        cold = open(cold_path, "rb").read()
        COLD_OFF = 0x4000
        if len(bios) > COLD_OFF:
            print("bios.bin (%d bytes) overlaps basic_cold.bin at 0x%x"
                  % (len(bios), COLD_OFF))
            return 1
        if COLD_OFF + len(cold) > 0x7FF0:
            print("basic_cold.bin (%d bytes) overlaps reset vector at 0x7FF0"
                  % len(cold))
            return 1
        b7[COLD_OFF:COLD_OFF + len(cold)] = cold
    if len(bios) > 0x7FF0:
        print("bios.bin overlaps reset vector at 0x7FF0")
        return 1
    b7[0x7FF0:0x7FF0 + len(RESET_JMP)] = RESET_JMP
    banks = [
        blank(),                    # 0: PCI window (absent)
        blank(),                    # 1: APIC window (absent)
        blank(),                    # 2: unused (BASIC in banks 5-6)
        blank(),                    # 3: IDE option ROM (absent)
        blank(with_reset=True),     # 4: ITF window / reset
        bytes(b5),                  # 5: BASIC lower 32 KiB (E8000h-EFFFFh)
        bytes(b6),                  # 6: BASIC upper 32 KiB (F0000h-F7FFFh)
        finish(b7),                 # 7: BIOS + reset vector (F8000h-FFFFFh)
    ]
    os.makedirs(OUT, exist_ok=True)
    for i, data in enumerate(banks):
        write_atomic(os.path.join(OUT, "pc98bank%d.bin" % i), data)
    write_atomic(os.path.join(OUT, "pc98bios.bin"),
                 banks[5] + banks[6] + banks[7])
    write_atomic(os.path.join(OUT, "pc98itf.bin"), banks[4])
    write_atomic(os.path.join(OUT, "pc98basic.bin"), banks[2])
    # NP21W naming convention
    write_atomic(os.path.join(OUT, "BIOS.ROM"),
                 banks[5] + banks[6] + banks[7])
    write_atomic(os.path.join(OUT, "ITF.ROM"), banks[4])
    print("banks written to %s (BASIC 64 KiB in E8000h-F7FFFh, BIOS %d bytes in F8000h-FFFFFh, %d bytes free before reset vector)"
          % (OUT, len(bios), 0x7FF0 - len(bios)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
