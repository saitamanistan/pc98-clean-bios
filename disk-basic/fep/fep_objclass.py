#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# OMF class fix-up for the FEP core objects (Issue #307).
#
# The engine image layout (fep_layout.py) orders segments with
# wlink's ORDER directive, but this wlink build only accepts a
# monotonic class sequence (each CLNAME once; repeating a class
# crashes it).  The C modules therefore compile with a unique
# class per code segment (-nc), and this tool gives the CONST and
# CONST2 segments of every core object their own name as class,
# separating them from _DATA's DATA class so all three can be
# ordered independently.  Only the class-index field of the
# CONST/CONST2 SEGDEF records changes (to the segment's own name
# index); record lengths are unchanged.
import struct
import sys


def get_index(buf, pos):
    b = buf[pos]
    if b < 0x80:
        return b, pos + 1
    return ((b & 0x7F) << 8) | buf[pos + 1], pos + 2


def fix_object(path):
    data = bytearray(open(path, "rb").read())
    lnames = []  # index 1-based
    pos = 0
    changed = 0
    while pos < len(data):
        rtype = data[pos]
        if rtype == 0x00:
            break
        (rlen,) = struct.unpack_from("<H", data, pos + 1)
        rec_end = pos + 3 + rlen
        body = pos + 3
        body_end = rec_end - 1  # last byte is the checksum
        if rtype == 0x96:  # LNAMES
            p = body
            while p < body_end:
                n = data[p]
                lnames.append(bytes(data[p + 1:p + 1 + n]).decode())
                p += 1 + n
        elif rtype in (0x98, 0x99):  # SEGDEF / SEGDEF32
            p = body
            attr = data[p]
            p += 1
            if attr & 0xE0 == 0:  # absolute segment: frame+offset
                p += 3
            p += 2 if rtype == 0x98 else 4  # segment length
            name_idx, p2 = get_index(data, p)
            class_pos = p2
            class_idx, p3 = get_index(data, p2)
            name = lnames[name_idx - 1] if 0 < name_idx <= len(lnames) else ""
            if name in ("CONST", "CONST2") and class_idx != name_idx:
                if name_idx >= 0x80 or class_idx >= 0x80:
                    raise SystemExit(
                        f"{path}: index too wide to rewrite in place")
                data[class_pos] = name_idx
                # fix the record checksum
                s = (-sum(data[pos:rec_end - 1])) & 0xFF
                data[rec_end - 1] = s
                changed += 1
        pos = rec_end
    if changed:
        open(path, "wb").write(data)
    return changed


def main():
    total = 0
    for path in sys.argv[1:]:
        n = fix_object(path)
        total += n
        print(f"{path}: {n} SEGDEF class fix(es)")
    print(f"total: {total}")


if __name__ == "__main__":
    main()
