#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pad a raw bank image to exactly 32 KiB and fix the byte sum to
0 (mod 256) with the final byte.  Gate checks from spec section 6.5."""
import sys
data = bytearray(open(sys.argv[1], "rb").read())
assert data[0] == 0xEB and data[3] == 0xEB, "bank entry jumps missing"
assert data[0x40:0x48] == b"PC98BAS1", "bank signature missing"
assert len(data) <= 32768, "bank overflow: %d bytes" % len(data)
data += bytes(32768 - len(data))
data[32767] = (-sum(data[:32767])) & 0xFF
assert sum(data) % 256 == 0
open(sys.argv[2], "wb").write(data)
print("%s: code+data %d bytes, padded to 32768, sum OK" % (sys.argv[2], len(open(sys.argv[1],'rb').read())))
