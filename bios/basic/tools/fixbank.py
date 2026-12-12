#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pad a raw BASIC image to exactly 64 KiB (banks 5-6) and fix the byte sum to
0 (mod 256) with the final byte."""
import sys
SIZE = 65536
data = bytearray(open(sys.argv[1], "rb").read())
assert data[0] == 0xEB and data[3] == 0xEB, "bank entry jumps missing"
assert data[0x40:0x48] == b"PC98BAS1", "bank signature missing"
assert len(data) <= SIZE, "BASIC overflow: %d bytes" % len(data)
data += bytes(SIZE - len(data))
data[SIZE - 1] = (-sum(data[:SIZE - 1])) & 0xFF
assert sum(data) % 256 == 0
open(sys.argv[2], "wb").write(data)
print("%s: code+data %d bytes, padded to %d, sum OK" % (sys.argv[2], len(open(sys.argv[1],'rb').read()), SIZE))
