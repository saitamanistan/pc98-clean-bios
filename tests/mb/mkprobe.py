#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the floppy images used by the MB suite.

raw 2HD image: 77 cylinders x 2 heads x 8 sectors x 1024 bytes
(1,261,568 bytes), the format the census pair probes established.
The probe binary sits at offset 0 (cylinder 0, head 0, sector 1).

The IDE probe uses the same raw floppy layout and calls the project IDE BIOS
to read LBA 0 from a separate QEMU IDE hard disk.

For probe-ipl two sentinel bytes are planted: 0x5A at image offset
510 (inside a 512-byte load) and 0xA5 at offset 1022 (reached only
by a 1024-byte load), so the probe can report how much was loaded.

d88-probe image: a D88 with only track 0 populated - 8 sectors of
1024 bytes (N=3), sector 1 holding the probe (sentinels planted
the same way).  The D88 sector headers state N=3 explicitly, which
removes any raw-geometry guessing from the measurement.

The MB-4a image is a D88 whose track table is all zero (every
track unformatted): no medium class can read an IPL sector ID
from it, so a conforming BIOS must fall through to BASIC.
"""
import struct
import sys

RAW_SIZE = 77 * 2 * 8 * 1024


def raw_image(probe, sentinels):
    img = bytearray(RAW_SIZE)
    img[0:len(probe)] = probe
    if sentinels:
        img[510] = 0x5A
        img[1022] = 0xA5
    return bytes(img)


def d88_probe_image(probe, sentinels):
    sector = bytearray(1024)
    sector[0:len(probe)] = probe
    if sentinels:
        sector[510] = 0x5A
        sector[1022] = 0xA5
    track = bytearray()
    for r in range(1, 9):
        hdr = struct.pack("<BBBBHBBB", 0, 0, r, 3, 8, 0x00, 0, 0)
        hdr += bytes(5)
        hdr += struct.pack("<H", 1024)
        track += hdr
        track += sector if r == 1 else bytes(1024)
    hdr = bytearray(32 + 164 * 4)
    hdr[0:9] = b"MBPROBE  "
    hdr[0x1A] = 0x20  # media type: 2HD
    total = len(hdr) + len(track)
    struct.pack_into("<I", hdr, 0x1C, total)
    struct.pack_into("<I", hdr, 0x20, len(hdr))  # track 0 offset
    return bytes(hdr) + bytes(track)


def d88_empty():
    hdr = bytearray(32 + 164 * 4)
    hdr[0:8] = b"MBEMPTY "
    hdr[0x1A] = 0x20  # media type: 2HD
    struct.pack_into("<I", hdr, 0x1C, len(hdr))
    return bytes(hdr)  # all track offsets 0 = unformatted


def main():
    mode = sys.argv[1]
    if mode == "raw":
        probe = open(sys.argv[2], "rb").read()
        sentinels = len(sys.argv) > 4 and sys.argv[4] == "--sentinels"
        data = raw_image(probe, sentinels)
        out = sys.argv[3]
    elif mode == "d88-probe":
        probe = open(sys.argv[2], "rb").read()
        sentinels = len(sys.argv) > 4 and sys.argv[4] == "--sentinels"
        data = d88_probe_image(probe, sentinels)
        out = sys.argv[3]
    elif mode == "d88-empty":
        data = d88_empty()
        out = sys.argv[2]
    else:
        raise SystemExit("unknown mode: " + mode)
    open(out, "wb").write(data)


if __name__ == "__main__":
    main()
