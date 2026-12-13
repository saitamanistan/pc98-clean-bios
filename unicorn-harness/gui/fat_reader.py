#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only FAT12 floppy image inspector for Disk Explorer & File View."""

import os
import struct


def _read_fdi_sectors(data):
    if len(data) < 0x20:
        return None
    hdr_size, _fdd_type, bps, spt, heads, cyls = struct.unpack_from("<IIIIII", data, 8)
    if bps not in (128, 256, 512, 1024) or spt == 0 or heads == 0 or hdr_size > len(data):
        return None
    payload = data[hdr_size:]
    sectors = []
    for off in range(0, len(payload), bps):
        sectors.append(payload[off:off + bps])
    return bps, sectors


def _read_d88_sectors(data):
    if len(data) < 0x2B0:
        return None
    tracks = []
    for i in range(164):
        toff = struct.unpack_from("<I", data, 0x20 + i * 4)[0]
        if toff == 0 or toff + 16 > len(data):
            continue
        n_sec = struct.unpack_from("<H", data, toff + 4)[0]
        off = toff
        t_secs = []
        for _ in range(n_sec):
            if off + 16 > len(data):
                break
            c, h, r, n = data[off], data[off + 1], data[off + 2], data[off + 3]
            sz = struct.unpack_from("<H", data, off + 14)[0]
            if off + 16 + sz > len(data):
                break
            t_secs.append((c, h, r, data[off + 16:off + 16 + sz]))
            off += 16 + sz
        if t_secs:
            tracks.append(t_secs)
    if not tracks:
        return None
    # Sort by (C, H, R) for linear LBA order
    flat = [s for t in tracks for s in t]
    flat.sort(key=lambda x: (x[0], x[1], x[2]))
    bps = len(flat[0][3])
    return bps, [x[3] for x in flat]


def _read_nfd_sectors(data):
    if len(data) < 0x120:
        return None
    if data[:14] == b"T98FDDIMAGE.R0":
        hdr_size = struct.unpack_from("<I", data, 0x110)[0]
        if hdr_size < 0x120 or hdr_size > len(data):
            return None
        off = hdr_size
        secs = []
        for i in range((hdr_size - 0x120) // 16):
            ent = data[0x120 + i * 16:0x120 + (i + 1) * 16]
            c, h, r, n = ent[0], ent[1], ent[2], ent[3]
            if c == 0xFF:
                continue
            sz = 128 << (n & 7)
            if off + sz > len(data):
                break
            secs.append((c, h, r, data[off:off + sz]))
            off += sz
        if not secs:
            return None
        secs.sort(key=lambda x: (x[0], x[1], x[2]))
        return len(secs[0][3]), [x[3] for x in secs]
    return None


def load_image_sectors(path):
    """Return (bps, list_of_sector_bytes) for raw/.fdi/.d88/.nfd images."""
    if not path or not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        data = fh.read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".fdi":
        res = _read_fdi_sectors(data)
        if res:
            return res
    elif ext == ".d88":
        res = _read_d88_sectors(data)
        if res:
            return res
    elif ext == ".nfd":
        res = _read_nfd_sectors(data)
        if res:
            return res
    # Raw fallback via BPB bytes_per_sector
    if len(data) < 512:
        return None
    bps = struct.unpack_from("<H", data, 0x0B)[0]
    if bps not in (128, 256, 512, 1024):
        bps = 1024 if (len(data) % 1024 == 0) else 512
    return bps, [data[i:i + bps] for i in range(0, len(data), bps)]


def parse_fat12_root(path):
    """Parse FAT12 BPB and root directory entries from a floppy image."""
    loaded = load_image_sectors(path)
    if not loaded:
        return None
    bps, sectors = loaded
    if not sectors or len(sectors[0]) < 32:
        return None
    bpb = sectors[0]
    bpb_bps = struct.unpack_from("<H", bpb, 0x0B)[0]
    if bpb_bps not in (128, 256, 512, 1024):
        bpb_bps = bps
    spc = max(1, bpb[0x0D])
    res_secs = struct.unpack_from("<H", bpb, 0x0E)[0]
    n_fats = max(1, bpb[0x10])
    root_ents = struct.unpack_from("<H", bpb, 0x11)[0]
    spf = struct.unpack_from("<H", bpb, 0x16)[0]
    if res_secs == 0 or spf == 0 or root_ents == 0:
        return None

    fat_start = res_secs
    fat_bytes = b"".join(sectors[fat_start:fat_start + spf])
    root_start = res_secs + n_fats * spf
    root_secs = (root_ents * 32 + bpb_bps - 1) // bpb_bps
    data_start = root_start + root_secs
    root_raw = b"".join(sectors[root_start:root_start + root_secs])

    entries = []
    for off in range(0, min(len(root_raw), root_ents * 32), 32):
        ent = root_raw[off:off + 32]
        if ent[0] == 0x00:
            break
        if ent[0] == 0xE5 or ent[11] == 0x0F:
            continue
        attr = ent[11]
        if attr & 0x08:  # volume label
            continue
        name = ent[0:8].decode("ascii", errors="replace").rstrip()
        ext = ent[8:11].decode("ascii", errors="replace").rstrip()
        full = f"{name}.{ext}" if ext else name
        clus = struct.unpack_from("<H", ent, 26)[0]
        size = struct.unpack_from("<I", ent, 28)[0]
        entries.append({
            "name": full,
            "is_dir": bool(attr & 0x10),
            "attr": attr,
            "cluster": clus,
            "size": size,
        })

    return {
        "bps": bpb_bps,
        "spc": spc,
        "fat": fat_bytes,
        "data_start": data_start,
        "sectors": sectors,
        "entries": entries,
    }


def read_fat12_file(fat_info, entry, max_bytes=262144):
    """Read file bytes following the FAT12 cluster chain."""
    if not fat_info or entry["is_dir"] or entry["cluster"] < 2:
        return b""
    fat = fat_info["fat"]
    sectors = fat_info["sectors"]
    spc = fat_info["spc"]
    data_start = fat_info["data_start"]
    out = bytearray()
    clus = entry["cluster"]
    seen = set()
    while 2 <= clus < 0xFF8 and clus not in seen and len(out) < max_bytes:
        seen.add(clus)
        first_sec = data_start + (clus - 2) * spc
        for s in range(spc):
            if first_sec + s < len(sectors):
                out.extend(sectors[first_sec + s])
        boff = (clus * 3) // 2
        if boff + 1 >= len(fat):
            break
        val = struct.unpack_from("<H", fat, boff)[0]
        clus = (val >> 4) if (clus & 1) else (val & 0x0FFF)
    return bytes(out[:entry["size"]])
