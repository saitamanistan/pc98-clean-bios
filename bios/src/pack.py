#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assemble the bank container for the minimal BIOS.

Inputs:  src/bios/bios.bin (the flat E800h image, bank 5),
         src/ide/ide.bin (the IDE option ROM, bank 3 head),
         basic/basic.bin (the in-tree BASIC, banks 5-6),
         basic/basic_num_ext.bin (the BASIC numeric extension
         module, bank 2 offset 0), and
         basic/basic_kanji_ext.bin (the BASIC kanji / DATA
         extension module, bank 2 offset 3000h).
Output:  build/banks/ with both loader forms of the fork's
         firmware set: pc98bank0-7.bin and the split files
         pc98bios.bin (banks 5-7), pc98itf.bin (bank 4),
         pc98basic.bin (bank 2).

Bank 2 carries the two BASIC extension modules: the
numeric module (basic_num_ext.bin, gated at F800:0000) at
offset 0 and the kanji / DATA module (basic_kanji_ext.bin,
gated at F800:3000) at offset 3000h, both paged into the
F8000h window through port 043Fh; the rest of the bank is
blank.  Both modules must end by offset 4000h: the BASIC
harness's flat model pre-maps bank 2 at F8000h with the
cold image at F800:4000 over it.  Bank 7 is shared four ways: the BIOS main image at
0000..3FFF, basic_cold.bin at 4000h, the INT 1Fh section
(int1f.o/int1fcopy.o, linked at 7700h), and the POST verbose
section (post_verbose.o, linked at 7A00h) in the tail; it
carries a far jump to the BIOS entry at offset 7FF0h.
Bank 4 is the ITF (src/itf/itf.bin, linked at bank
offset 4000h) with its own reset vector at 7FF0h - a far
jump to F800:4000; the reset vector reads bank 4 offset
7FF0h. Bank 3 carries the IDE option ROM
(src/ide/ide.bin) in its first 8 KiB -- the region the
emulator aliases at D8000h -- and pc98ide.bin is the
same 8 KiB as a standalone file, so the bank and split
loader forms agree byte for byte. Banks 0 and 1 are
empty in the minimal set. Every bank this script composes gets
its last byte adjusted so the bank's byte sum is
0 mod 256 - this project's own packaging gate (the same
convention basic/'s fixbank.py applies to bank 2) -
except bank 4, which closes under the even/odd checksum
convention of spec/itf/spec-itf.md section 9 instead.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BIOS_ROOT = os.path.join(ROOT, "bios")
SRC = os.path.join(BIOS_ROOT, "src")
BIOS = os.path.join(SRC, "bios")
OUT = os.path.join(ROOT, "dist", "banks")
ROMS_OUT = os.path.join(ROOT, "dist", "roms")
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

# The ITF bank's reset vector: a far jump to the ITF entry
# at F800:4000 (spec/itf/spec-itf.md section 1).
ITF_RESET_JMP = bytes([0xEA, 0x00, 0x40, 0x00, 0xF8])  # ljmp F800:4000
ITF_DIR = os.path.join(SRC, "itf")


def finish(b):
    b[BANK - 1] = 0
    b[BANK - 1] = (-sum(b)) & 0xFF
    assert sum(b) % 256 == 0
    return bytes(b)


def finish_itf(b):
    """Close the ITF bank under the even/odd checksum
    convention (spec/itf/spec-itf.md section 9): the byte
    sum over even offsets and the sum over odd offsets are
    each 0 mod 256.  The last two bytes are the adjusters
    (7FFEh even, 7FFFh odd); they sit past the ITF image
    and past the reset vector, so both stay intact.  The
    convention implies the plain byte-sum gate too."""
    b[0x7FFE] = 0
    b[0x7FFF] = 0
    even = sum(b[i] for i in range(0, BANK, 2)) % 256
    odd = sum(b[i] for i in range(1, BANK, 2)) % 256
    b[0x7FFE] = (-even) % 256
    b[0x7FFF] = (-odd) % 256
    data = bytes(b)
    assert sum(data[0::2]) % 256 == 0 and sum(data[1::2]) % 256 == 0
    assert sum(data) % 256 == 0
    return data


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
    itf = open(os.path.join(ITF_DIR, "itf.bin"), "rb").read()
    if len(itf) > 0x3FF0:
        print("itf.bin is %d bytes; it must end before the reset vector"
              " at bank offset 0x7FF0" % len(itf))
        return 1
    ide = open(os.path.join(SRC, "ide", "ide.bin"), "rb").read()
    if len(ide) > 0x2000:
        print("ide.bin is %d bytes; the D8000h window holds 8192" % len(ide))
        return 1
    sasi = open(os.path.join(SRC, "sasi", "sasi.bin"), "rb").read()
    if len(sasi) > 0x2000:
        print("sasi.bin is %d bytes; the D0000h window holds 8192" % len(sasi))
        return 1
    basic = open(os.path.join(BIOS_ROOT, "basic", "basic.bin"), "rb").read()
    if len(basic) != 2 * BANK:
        print("basic.bin is %d bytes; banks 5-6 must be %d"
              % (len(basic), 2 * BANK))
        return 1
    KANJI_EXT_OFF = 0x3000
    num_ext = open(os.path.join(BIOS_ROOT, "basic", "basic_num_ext.bin"),
                   "rb").read()
    if len(num_ext) > KANJI_EXT_OFF:
        print("basic_num_ext.bin is %d bytes; bank 2 gives it %d"
              " before the kanji / DATA module at 0x%x"
              % (len(num_ext), KANJI_EXT_OFF, KANJI_EXT_OFF))
        return 1
    kanji_ext = open(os.path.join(BIOS_ROOT, "basic",
                                  "basic_kanji_ext.bin"), "rb").read()
    if KANJI_EXT_OFF + len(kanji_ext) > BANK:
        print("basic_kanji_ext.bin is %d bytes; bank 2 holds %d"
              " from offset 0x%x" % (len(kanji_ext), BANK, KANJI_EXT_OFF))
        return 1
    b2 = bytearray(BANK)
    b2[:len(num_ext)] = num_ext
    b2[KANJI_EXT_OFF:KANJI_EXT_OFF + len(kanji_ext)] = kanji_ext

    b5 = bytearray(basic[:BANK])
    b6 = bytearray(basic[BANK:2 * BANK])
    b7 = bytearray(BANK)
    b7[:len(bios)] = bios
    cold_path = os.path.join(BIOS_ROOT, "basic", "basic_cold.bin")
    cold = open(cold_path, "rb").read()
    COLD_OFF = 0x4000
    INT1F_OFF = 0x7700
    VERBOSE_OFF = 0x7A00
    if len(bios) > 0x7FF0:
        print("bios.bin spans %d bytes; the bank 7 image must end by 0x7FF0"
              % len(bios))
        return 1
    LIO_OFF = 0x6180
    if COLD_OFF + len(cold) > LIO_OFF:
        print("basic_cold.bin (%d bytes) overruns the graph-LIO "
              "section at 0x%x" % (len(cold), LIO_OFF))
        return 1
    b7[COLD_OFF:COLD_OFF + len(cold)] = cold
    b7[0x7FF0:0x7FF0 + len(RESET_JMP)] = RESET_JMP
    b4 = bytearray(BANK)
    b4[0x4000:0x4000 + len(itf)] = itf
    b4[0x7FF0:0x7FF0 + len(ITF_RESET_JMP)] = ITF_RESET_JMP
    ide_img = bytearray([0xFF] * 8192)
    ide_img[:len(ide)] = ide
    sasi_img = bytearray([0xFF] * 8192)
    sasi_img[:len(sasi)] = sasi
    b3 = bytearray(BANK)
    b3[:8192] = ide_img
    banks = [
        blank(),                    # 0: PCI window (absent)
        blank(),                    # 1: APIC window (absent)
        finish(b2),                 # 2: BASIC extension modules (numeric + kanji / DATA)
        finish(b3),                 # 3: IDE option ROM (head 8 KiB)
        finish_itf(b4),             # 4: ITF (F8000h window / reset)
        bytes(b5),                  # 5: BASIC lower 32 KiB (E8000h-EFFFFh)
        bytes(b6),                  # 6: BASIC upper 32 KiB (F0000h-F7FFFh)
        finish(b7),                 # 7: BIOS + reset vector (F8000h-FFFFFh)
    ]
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(ROMS_OUT, exist_ok=True)
    outputs = {}
    for i, data in enumerate(banks):
        outputs["pc98bank%d.bin" % i] = data
    outputs["pc98bios.bin"] = banks[5] + banks[6] + banks[7]
    outputs["pc98itf.bin"] = banks[4]
    outputs["pc98ide.bin"] = bytes(ide_img)
    outputs["pc98sasi.bin"] = bytes(sasi_img)
    outputs["pc98basic.bin"] = banks[2]
    # NP21W naming convention
    outputs["BIOS.ROM"] = banks[5] + banks[6] + banks[7]
    outputs["ITF.ROM"] = banks[4]
    for name, data in outputs.items():
        write_atomic(os.path.join(OUT, name), data)
        write_atomic(os.path.join(ROMS_OUT, name), data)
    print("banks written to %s and %s (BASIC 64 KiB, BIOS %d bytes, BASIC cold code %d bytes,"
          " %d bytes free in bank 7 before reset vector, ITF %d bytes, IDE ROM %d bytes,"
          " BASIC numeric module %d bytes and kanji/DATA module %d bytes in bank 2)"
          % (OUT, ROMS_OUT, len(bios), len(cold), 0x7FF0 - COLD_OFF - len(cold), len(itf), len(ide),
             len(num_ext), len(kanji_ext)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
