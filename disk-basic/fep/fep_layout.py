#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Engine image layout for the DISK-BASIC FEP (Issue #307).
#
# The FEP core is one small-model link based at segment 1000h, but
# the resident frame's free space is fragmented: the segment-1000
# window is empty, while the 1200h and 1400h windows hold the
# resident, the M26X extension module and the M26D disk module.
# The core's near pointers are its flat link offsets, so segments
# cannot be relocated after the link; instead this tool computes
# a placement of the pass-1 segments into the free ranges (the
# "holes" left by the three resident modules), emits filler
# segments that push each segment to its hole in a second link,
# and finally overlays the three resident modules' own bytes onto
# the pass-2 image at their ranges.  The result, FEPENG.BIN, is
# the full 24 KiB window image: the resident loader streams it
# linearly over the window at start-up, rewriting the resident
# modules with their own identical bytes and landing every engine
# segment in its hole.  FEPBLK.BIN is the reserved-block image
# (fepblk.asm/fep_tables.c) padded with its zero-filled BSS.
#
# Pass 1 works from the first link's map and the resident modules'
# sizes (the resident already carries the loader, so its size is
# final); pass 2 verifies the second link's map against the holes
# and writes the two files.
#
# wlink notes: this build's ORDER accepts each CLNAME only once
# (a repeated class crashes it), so every segment carries a
# unique class (see CLASS_OF; the C modules compile with -nc).
# _DATA/CONST/CONST2 stay in the shared DATA class and are packed
# as one span.
import argparse
import sys

SEG_RE = __import__("re").compile(
    r"^(\S+)\s+(\S+)\s+\S+\s+([0-9a-fA-F]{8})\s+([0-9a-fA-F]{8})")

CLASS_OF = {
    "FEPHDR": "HDRC",
    "FEP_TEXT": "FEPC",
    "ROM_TEXT": "ROMC",
    "GRM_TEXT": "GRMC",
    "GRMK_TEXT": "GRMKC",
    "CNV_TEXT": "CNVC",
    "GATE_TEXT": "GATEC",
    "ADP_TEXT": "ADPC",
    "LIB_TEXT": "LIBC",
    "LIB2_TEXT": "LIB2C",
    "_TEXT": "DISKC",
    "_DATA": "DATA",
    "CONST": "DATA",
    "CONST2": "DATA",
    "_BSS": "BSS",
}

SPAN_OF = {"_DATA": "DATA_SPAN", "CONST": "DATA_SPAN",
           "CONST2": "DATA_SPAN"}

# DGROUP segments are word-aligned by wlink; every other segment
# here is byte-aligned.  Packing charges the worst-case pad.
ALIGN2 = {"_DATA", "CONST", "CONST2", "_BSS"}
PIECE_PAD = {"DATA_SPAN": 3, "_BSS": 1}


def read_segments(map_path):
    segs = []
    seen = set()
    for line in open(map_path):
        m = SEG_RE.match(line)
        if m:
            name, cls, addr, length = m.groups()
            key = (name, cls, addr, length)
            if key in seen:
                continue
            seen.add(key)
            segs.append((name, cls, int(addr, 16), int(length, 16)))
    return segs


def holes(resident, ext1200, disk_ext):
    """Free ranges of the segment-1000 window, as (start, end)."""
    return [
        (0x0000, 0x2000),                    # segment-1000 window
        (0x2000 + resident, 0x3000),         # after the resident
        (0x3000 + ext1200, 0x4000),          # after the M26X module
        (0x4000 + disk_ext, 0x6000),         # after the M26D module
    ]


def pack(segs, ranges):
    """Assign segments (with the DATA span merged) to holes.
    FEPHDR and FEP_TEXT are pinned to hole 0.  Returns
    {piece_name: hole_index} or None."""
    lens = {}
    for (n, c, a, l) in segs:
        if l > 0:
            key = SPAN_OF.get(n, n)
            lens[key] = lens.get(key, 0) + l
    for key in lens:
        lens[key] += PIECE_PAD.get(key, 0)
    pieces = sorted(lens.items(), key=lambda p: -p[1])
    caps = [e - s for (s, e) in ranges]
    used = [0] * 4
    assign = {}
    for name in ("FEPHDR", "FEP_TEXT"):
        if name in lens:
            assign[name] = 0
            used[0] += lens[name]
    rest = [(n, l) for (n, l) in pieces if n not in assign]

    def dfs(i):
        if i == len(rest):
            return True
        name, length = rest[i]
        for h in range(4):
            if used[h] + length <= caps[h]:
                used[h] += length
                assign[name] = h
                if dfs(i + 1):
                    return True
                del assign[name]
                used[h] -= length
        return False

    if not dfs(0):
        return None, lens
    return assign, lens


def pass1(args):
    segs = read_segments(args.map)
    ranges = holes(args.resident, args.ext1200, args.disk_ext)
    assign, lens = pack(segs, ranges)
    if assign is None:
        print("fep_layout: NO feasible packing", file=sys.stderr)
        for n, l in sorted(lens.items(), key=lambda p: -p[1]):
            print(f"  {n:12s} {l}", file=sys.stderr)
        for i, (s, e) in enumerate(ranges):
            print(f"  hole {i}: {e - s} bytes", file=sys.stderr)
        return 1
    seg_index = {n: i for i, (n, c, a, l) in enumerate(segs)}
    seg_len = {n: l for (n, c, a, l) in segs}
    # Expand pieces to segments, hole by hole, in pass-1 order,
    # simulating wlink addresses exactly (word pads on ALIGN2).
    order = []  # (segment name, class)
    fills = {}
    addr = 0
    for h, (start, end) in enumerate(ranges):
        members = []
        for piece, hh in assign.items():
            if hh != h:
                continue
            if piece == "DATA_SPAN":
                members += [n for n in ("_DATA", "CONST", "CONST2")
                            if seg_len.get(n, 0) > 0]
            else:
                members.append(piece)
        if h == 0:
            # The block header's far slots target 1000:0006/000A, so
            # FEPHDR must sit at the very start of hole 0 (window
            # offset 0), with FEP_TEXT right behind it -- the pass-1
            # order alone would put the DATA span first.
            pin = {"FEPHDR": 0, "FEP_TEXT": 1}
            members.sort(key=lambda n: (pin.get(n, 2), seg_index[n]))
        else:
            members.sort(key=lambda n: seg_index[n])
        prev_cls = None
        for n in members:
            if n in ALIGN2 and addr & 1:
                addr += 1
            addr += seg_len[n]
            prev_cls = CLASS_OF[n]
            order.append((n, prev_cls))
        if h < 3:
            fill = ranges[h + 1][0] - addr
            if fill < 0:
                print("fep_layout: segment drift past hole end",
                      file=sys.stderr)
                return 1
            fills[f"FILL_{h}"] = (fill, prev_cls)
            order.append((f"FILL_{h}", prev_cls))
            addr = ranges[h + 1][0]
    with open(args.fill_asm, "w") as f:
        f.write("; generated by fep_layout.py - do not edit\n")
        f.write(".8086\n.model small\n")
        for name in ("FILL_0", "FILL_1", "FILL_2"):
            size, cls = fills[name]
            f.write(f"{name} segment byte public '{cls}'\n")
            if size:
                f.write(f"    db {size} dup(0)\n")
            f.write(f"{name} ends\n")
        f.write("end\n")
    with open(args.order_out, "w") as f:
        cur_cls = None
        for name, cls in order:
            if cls != cur_cls:
                f.write(f"  CLNAME {cls}\n")
                cur_cls = cls
            f.write(f"    SEGMENT {name}\n")
    used = [0] * 4
    for piece, h in assign.items():
        used[h] += lens[piece]
    print("packing (hole: used/capacity):")
    for i, (s, e) in enumerate(ranges):
        print(f"  hole {i} [{s:#06x},{e:#06x}): {used[i]}/{e - s}"
              f"  remainder {e - s - used[i]}")
    print(f"core total: {sum(lens.values())}; frame free total: "
          f"{sum(e - s for s, e in ranges)}")
    return 0


def pass2(args):
    segs = read_segments(args.map)
    ranges = holes(args.resident, args.ext1200, args.disk_ext)
    occupied = [(0x2000, 0x2000 + args.resident),
                (0x3000, 0x3000 + args.ext1200),
                (0x4000, 0x4000 + args.disk_ext)]
    for (n, c, a, l) in segs:
        if l == 0 or n.startswith("FILL"):
            continue
        for (os_, oe) in occupied:
            if a < oe and a + l > os_:
                print(f"fep_layout: segment {n} [{a:#x},{a + l:#x}) "
                      f"overlaps occupied [{os_:#x},{oe:#x})",
                      file=sys.stderr)
                return 1
        if a + l > 0x6000:
            print(f"fep_layout: segment {n} ends past the window",
                  file=sys.stderr)
            return 1
    img = bytearray(0x6000)
    core = open(args.bin, "rb").read()
    img[:len(core)] = core
    for path, off in ((args.resident_bin, 0x2000),
                      (args.ext1200_bin, 0x3000),
                      (args.disk_ext_bin, 0x4000)):
        data = open(path, "rb").read()
        img[off:off + len(data)] = data
    with open(args.out, "wb") as f:
        f.write(img)
    blk = open(args.blk_bin, "rb").read()
    blk_segs = read_segments(args.blk_map)
    blk_total = max(a + l for (_, _, a, l) in blk_segs)
    if blk_total > args.blk_cap:
        print(f"fep_layout: block total {blk_total} exceeds the "
              f"reservation ({args.blk_cap})", file=sys.stderr)
        return 1
    # The resident loader streams the block cluster by cluster and
    # copies the final cluster at sector granularity, so the bytes
    # actually written into the reservation are the image size
    # rounded up: full 4 KiB clusters, then whole 1 KiB sectors.
    # The reservation must cover the STREAM, not just the image --
    # a 5,368-byte image streams 6,144 bytes and overruns a
    # 5,632-byte reservation into the interpreter's bank copy.
    full, last = divmod(blk_total, 4096)
    stream = full * 4096 + ((last + 1023) // 1024) * 1024 if last \
        else blk_total
    if stream > args.blk_cap:
        print(f"fep_layout: block stream {stream} exceeds the "
              f"reservation ({args.blk_cap})", file=sys.stderr)
        return 1
    blk_img = bytearray(blk_total)
    blk_img[:len(blk)] = blk
    with open(args.blk_out, "wb") as f:
        f.write(blk_img)
    print(f"FEPENG.BIN: {len(img)} bytes (full window image)")
    print(f"FEPBLK.BIN: {blk_total} bytes (block image, stream {stream}, cap {args.blk_cap})")
    for (n, c, a, l) in segs:
        if l:
            print(f"  {n:12s} [{a:#06x},{a + l:#06x})")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass1", action="store_true")
    ap.add_argument("--pass2", action="store_true")
    ap.add_argument("--map", required=True)
    ap.add_argument("--bin")
    ap.add_argument("--blk-cap", type=int, default=5120)
    ap.add_argument("--blk-map")
    ap.add_argument("--blk-bin")
    ap.add_argument("--resident", type=int, required=True)
    ap.add_argument("--ext1200", type=int, required=True)
    ap.add_argument("--disk-ext", type=int, required=True)
    ap.add_argument("--resident-bin")
    ap.add_argument("--ext1200-bin")
    ap.add_argument("--disk-ext-bin")
    ap.add_argument("--fill-asm")
    ap.add_argument("--order-out")
    ap.add_argument("--out")
    ap.add_argument("--blk-out")
    args = ap.parse_args()
    if args.pass1:
        return pass1(args)
    return pass2(args)


if __name__ == "__main__":
    raise SystemExit(main())
