#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
#
# This file is part of the pc98-clean-bios project and is released
# under the terms of the GNU General Public License, version 2 or
# (at your option) any later version.  See the LICENSE file in the
# repository root.

"""Build the minimal FreeDOS(98) boot floppy used by the boot test.

Usage: make_image.py SOURCE_IMAGE OUTPUT_IMAGE

SOURCE_IMAGE is the FreeDOS(98) 2HD floppy image from the public
distribution (fd98_2hd.img, FreeDOS(98) 20220123 set, distributed via
http://bauxite.sakura.ne.jp/software/dos/freedos.htm and the fdkernel
project).  From it this script takes, byte for byte:

  * the boot sector (FreeDOS(98) boot code + BPB),
  * KERNEL.SYS   -- the FreeDOS kernel, PC-98 port (GPLv2),
  * COMMAND.COM  -- FreeCOM, the FreeDOS command shell (GPLv2),
  * COPYING      -- the GPLv2 text as shipped on the distribution disk.

Everything else on the distribution disk (XMS/EMS drivers, font
drivers, utilities, documentation) is deliberately NOT carried over:
the boot test needs only a kernel and a shell, and some of the other
components have separate or less clear licensing.  FDCONFIG.SYS and
AUTOEXEC.BAT in the built image are minimal files written for this
test (no DEVICE lines, no external programs).

The geometry is identical to the source image (1024 bytes/sector,
8 sectors/track, 2 heads, 77 cylinders, FAT12), so the result boots
anywhere fd98_2hd.img boots.  Directory timestamps are fixed to the
distribution date so rebuilds are byte-identical.
"""

import struct
import sys

BPS = 1024          # bytes per sector
SPC = 1             # sectors per cluster
RSVD = 1            # reserved sectors
NFATS = 2
ROOTN = 192         # root directory entries
SPF = 2             # sectors per FAT
TOTSEC = 1232       # total sectors (77 cyl * 2 heads * 8 spt)

WANTED = ("KERNEL.SYS", "COMMAND.COM", "COPYING")

FDCONFIG = b"REM Minimal config for the pc98-clean-bios FreeDOS boot test.\r\n" \
           b"FILES=20\r\nBUFFERS=6\r\n\x1a"
AUTOEXEC = b"@ECHO OFF\r\n\x1a"

# DOS date/time fields for 2022-01-23 00:00:00 (distribution date).
DOS_TIME = 0
DOS_DATE = ((2022 - 1980) << 9) | (1 << 5) | 23


def parse_bpb(img):
    bps = struct.unpack_from("<H", img, 11)[0]
    rsvd = struct.unpack_from("<H", img, 14)[0]
    nfats = img[16]
    rootn = struct.unpack_from("<H", img, 17)[0]
    spf = struct.unpack_from("<H", img, 22)[0]
    return bps, rsvd, nfats, rootn, spf


def extract(img, name):
    """Return the bytes of root-directory file NAME (8.3) from a FAT12 image."""
    bps, rsvd, nfats, rootn, spf = parse_bpb(img)
    fat = img[rsvd * bps: rsvd * bps + spf * bps]
    root_off = (rsvd + nfats * spf) * bps
    data_off = root_off + rootn * 32

    def chain(start):
        out, c = [], start
        while 2 <= c < 0xFF8:
            out.append(c)
            i = c + c // 2
            v = fat[i] | (fat[i + 1] << 8)
            c = (v >> 4) if c & 1 else (v & 0xFFF)
        return out

    stem, _, ext = name.partition(".")
    want = stem.encode().ljust(8, b" ") + ext.encode().ljust(3, b" ")
    for i in range(rootn):
        e = img[root_off + i * 32: root_off + i * 32 + 32]
        if e[0] == 0x00:
            break
        if e[0] == 0xE5 or e[11] == 0x0F:
            continue
        if e[0:11] == want:
            cl = struct.unpack_from("<H", e, 26)[0]
            size = struct.unpack_from("<I", e, 28)[0]
            data = b"".join(
                img[data_off + (c - 2) * bps: data_off + (c - 1) * bps]
                for c in chain(cl))
            return data[:size]
    raise ValueError("file not found in source image: %s" % name)


def build(boot_sector, files):
    """files: list of (name, bytes) in root-directory order."""
    img = bytearray(TOTSEC * BPS)
    img[0:BPS] = boot_sector
    fat = bytearray(SPF * BPS)
    fat[0] = 0xFE   # media descriptor (matches the source BPB)
    fat[1] = 0xFF
    fat[2] = 0xFF   # end-of-chain mark in entry 1

    def set_fat(c, v):
        i = c + c // 2
        if c & 1:
            fat[i] = (fat[i] & 0x0F) | ((v << 4) & 0xF0)
            fat[i + 1] = (v >> 4) & 0xFF
        else:
            fat[i] = v & 0xFF
            fat[i + 1] = (fat[i + 1] & 0xF0) | ((v >> 8) & 0x0F)

    root_off = (RSVD + NFATS * SPF) * BPS
    data_off = root_off + ROOTN * 32
    next_cl = 2
    for idx, (name, data) in enumerate(files):
        ncl = max(1, (len(data) + BPS - 1) // BPS)
        start = next_cl
        for k in range(ncl):
            set_fat(start + k, 0xFFF if k == ncl - 1 else start + k + 1)
            off = data_off + (start + k - 2) * BPS
            img[off:off + BPS] = data[k * BPS:(k + 1) * BPS].ljust(BPS, b"\0")
        next_cl += ncl
        stem, _, ext = name.partition(".")
        e = bytearray(32)
        e[0:8] = stem.encode().ljust(8, b" ")
        e[8:11] = ext.encode().ljust(3, b" ")
        e[11] = 0x20  # archive
        struct.pack_into("<H", e, 14, DOS_TIME)
        struct.pack_into("<H", e, 16, DOS_DATE)
        struct.pack_into("<H", e, 18, DOS_DATE)
        struct.pack_into("<H", e, 22, DOS_TIME)
        struct.pack_into("<H", e, 24, DOS_DATE)
        struct.pack_into("<H", e, 26, start)
        struct.pack_into("<I", e, 28, len(data))
        img[root_off + idx * 32: root_off + (idx + 1) * 32] = e
    for n in range(NFATS):
        off = (RSVD + n * SPF) * BPS
        img[off:off + SPF * BPS] = fat
    return bytes(img)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    src = open(sys.argv[1], "rb").read()
    sbps, srsvd, snfats, srootn, sspf = parse_bpb(src)
    if (sbps, srsvd, snfats, srootn, sspf) != (BPS, RSVD, NFATS, ROOTN, SPF) \
            or len(src) != TOTSEC * BPS:
        raise SystemExit("source image geometry differs from the expected "
                         "fd98_2hd.img layout; refusing to build")
    try:
        files = [(name, extract(src, name)) for name in WANTED]
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    files.append(("FDCONFIG.SYS", FDCONFIG))
    files.append(("AUTOEXEC.BAT", AUTOEXEC))
    # KERNEL.SYS must be the first root entry (boot-sector convention).
    files.sort(key=lambda kv: 0 if kv[0] == "KERNEL.SYS" else 1)
    out = build(src[0:BPS], files)
    open(sys.argv[2], "wb").write(out)
    for name, data in files:
        print("%-12s %6d bytes" % (name, len(data)))
    print("wrote %s (%d bytes)" % (sys.argv[2], len(out)))


if __name__ == "__main__":
    main()
