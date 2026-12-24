"""Pure-Python FAT12 (2HD FDD) and FAT16 (HDI HDD) image builder for archives."""

from __future__ import annotations

import math
import os
import struct


def _to_83_name(name: str, used: set[bytes]) -> bytes:
    """Convert *name* to an uppercase 11-byte 8.3 FAT directory name."""
    base, ext = os.path.splitext(name.upper())
    bad = set(' "+,./:;<=>?[\\]|')
    clean_b = "".join(c if (32 < ord(c) < 127 and c not in bad) else "_" for c in base)
    clean_e = "".join(c if (32 < ord(c) < 127 and c not in bad) else "_" for c in ext.lstrip("."))
    b8 = (clean_b or "FILE")[:8]
    e3 = clean_e[:3]
    cand = b8.ljust(8).encode("ascii") + e3.ljust(3).encode("ascii")
    if cand not in used:
        used.add(cand)
        return cand
    for idx in range(1, 1000):
        suf = f"~{idx}"
        tb = b8[: max(1, 8 - len(suf))] + suf
        cand = tb.ljust(8).encode("ascii") + e3.ljust(3).encode("ascii")
        if cand not in used:
            used.add(cand)
            return cand
    raise RuntimeError(f"Too many colliding 8.3 names for {name}")


def _dir_entry(name11: bytes, attr: int, cluster: int, size: int) -> bytes:
    return struct.pack(
        "<11sBBBHHHHHHHI",
        name11,
        attr,
        0,
        0,
        0,
        0x5421,  # 2022-01-01
        0x5421,
        0,
        0,
        0x5421,
        cluster & 0xFFFF,
        size & 0xFFFFFFFF,
    )


def _pack_fat_filesystem(
    src_dir: str,
    bps: int,
    spc: int,
    total_sectors: int,
    root_entries: int,
    fat16: bool,
    media_desc: int,
    hidden_sectors: int = 0,
    spt: int = 8,
    heads: int = 2,
) -> bytearray:
    cluster_bytes = bps * spc
    root_sectors = (root_entries * 32 + bps - 1) // bps
    reserved = 1
    # Estimate FAT sectors
    est_clusters = max(1, (total_sectors - reserved - root_sectors) // spc)
    if fat16:
        fat_secs = max(1, (est_clusters * 2 + 4 + bps - 1) // bps)
    else:
        fat_secs = max(1, ((est_clusters * 3 + 1) // 2 + 3 + bps - 1) // bps)

    data_start = reserved + 2 * fat_secs + root_sectors
    max_clusters = (total_sectors - data_start) // spc
    if max_clusters < 2:
        raise ValueError("Image too small for FAT filesystem")

    img = bytearray(total_sectors * bps)

    # Boot sector / BPB
    bpb = bytearray(bps)
    bpb[0:3] = b"\xEB\x3C\x90"
    bpb[3:11] = b"PC98ARCH"
    struct.pack_into(
        "<HBHBHHBHHHII",
        bpb,
        11,
        bps,
        spc,
        reserved,
        2,
        root_entries,
        total_sectors if total_sectors < 0x10000 else 0,
        media_desc,
        fat_secs,
        spt,
        heads,
        hidden_sectors,
        total_sectors if total_sectors >= 0x10000 else 0,
    )
    bpb[0x26] = 0x29  # Extended boot signature
    struct.pack_into("<I", bpb, 0x27, 0x20261224)
    bpb[0x2B:0x36] = b"ARCHIVE    "
    bpb[0x36:0x3E] = b"FAT16   " if fat16 else b"FAT12   "
    bpb[510] = 0x55
    bpb[511] = 0xAA
    img[0:bps] = bpb

    fat = [0] * (max_clusters + 2)
    fat[0] = (0xFF00 | media_desc) if fat16 else (0xF00 | media_desc)
    fat[1] = 0xFFFF if fat16 else 0xFFF
    next_cluster = 2

    def alloc_chain(data: bytes) -> int:
        nonlocal next_cluster
        if not data:
            return 0
        n_clus = (len(data) + cluster_bytes - 1) // cluster_bytes
        if next_cluster + n_clus - 1 > max_clusters + 1:
            raise ValueError("Archive contents exceed virtual disk capacity")
        first = next_cluster
        for i in range(n_clus):
            c = first + i
            chunk = data[i * cluster_bytes : (i + 1) * cluster_bytes]
            off = (data_start + (c - 2) * spc) * bps
            img[off : off + len(chunk)] = chunk
            fat[c] = (c + 1) if i + 1 < n_clus else (0xFFFF if fat16 else 0xFFF)
        next_cluster += n_clus
        return first

    def build_dir(dir_path: str, parent_cluster: int | None) -> bytearray:
        buf = bytearray()
        used: set[bytes] = set()
        if parent_cluster is not None:
            buf += _dir_entry(b".          ", 0x10, 0, 0)
            buf += _dir_entry(b"..         ", 0x10, parent_cluster, 0)
        for entry in sorted(os.listdir(dir_path), key=str.lower):
            full = os.path.join(dir_path, entry)
            name11 = _to_83_name(entry, used)
            if os.path.isdir(full):
                sub_bytes = build_dir(full, 0)
                c = alloc_chain(bytes(sub_bytes))
                # Patch '.' cluster
                if c:
                    struct.pack_into("<H", img, (data_start + (c - 2) * spc) * bps + 26, c)
                buf += _dir_entry(name11, 0x10, c, 0)
            elif os.path.isfile(full):
                with open(full, "rb") as f:
                    data = f.read()
                c = alloc_chain(data)
                buf += _dir_entry(name11, 0x20, c, len(data))
        return buf

    root_bytes = build_dir(src_dir, None)
    max_root = root_entries * 32
    if len(root_bytes) > max_root:
        raise ValueError("Too many root directory entries for FAT image")
    root_off = (reserved + 2 * fat_secs) * bps
    img[root_off : root_off + len(root_bytes)] = root_bytes

    # Write FAT1 and FAT2
    fat_bytes = bytearray(fat_secs * bps)
    if fat16:
        for i, val in enumerate(fat):
            if i * 2 + 1 < len(fat_bytes):
                struct.pack_into("<H", fat_bytes, i * 2, val & 0xFFFF)
    else:
        for i in range(0, len(fat), 2):
            v0 = fat[i] & 0xFFF
            v1 = (fat[i + 1] & 0xFFF) if i + 1 < len(fat) else 0
            packed = v0 | (v1 << 12)
            off = (i // 2) * 3
            if off + 2 < len(fat_bytes):
                fat_bytes[off] = packed & 0xFF
                fat_bytes[off + 1] = (packed >> 8) & 0xFF
                fat_bytes[off + 2] = (packed >> 16) & 0xFF

    for fidx in range(2):
        foff = (reserved + fidx * fat_secs) * bps
        img[foff : foff + len(fat_bytes)] = fat_bytes

    return img


def pack_dir_to_fdd(src_dir: str, out_hdm_path: str) -> None:
    """Pack *src_dir* into a PC-98 2HD 1.25 MB (.hdm) FAT12 floppy image."""
    img = _pack_fat_filesystem(
        src_dir=src_dir,
        bps=1024,
        spc=1,
        total_sectors=77 * 2 * 8,
        root_entries=192,
        fat16=False,
        media_desc=0xFE,
        hidden_sectors=0,
        spt=8,
        heads=2,
    )
    with open(out_hdm_path, "wb") as f:
        f.write(img)


def pack_dir_to_hdd(src_dir: str, out_hdi_path: str) -> None:
    """Pack *src_dir* into a PC-98 .hdi FAT16 hard disk image."""
    total_bytes = 0
    for root, _dirs, files in os.walk(src_dir):
        for fn in files:
            total_bytes += os.path.getsize(os.path.join(root, fn))

    spt = 17
    heads = 8
    cyl_bytes = spt * heads * 512
    min_cyls = max(300, math.ceil((total_bytes * 1.25 + 2 * 1024 * 1024) / cyl_bytes))
    total_lbas = min_cyls * heads * spt
    # Start partition on cylinder 1 (head 0, sector 0), matching PC-98 MS-DOS
    # and create_cli.py conventions.
    part_start = spt * heads
    part_sectors = total_lbas - part_start

    part_img = _pack_fat_filesystem(
        src_dir=src_dir,
        bps=512,
        spc=4,
        total_sectors=part_sectors,
        root_entries=512,
        fat16=True,
        media_desc=0xF8,
        hidden_sectors=part_start,
        spt=spt,
        heads=heads,
    )

    # Anex86 .hdi 4096-byte header
    hdr = bytearray(4096)
    struct.pack_into(
        "<IIIIIII",
        hdr,
        0,
        0,             # dummy
        0,             # hdd_type
        4096,          # header_size
        total_lbas * 512,
        512,           # sector_size
        spt,           # sectors
        heads,         # surfaces
    )
    struct.pack_into("<I", hdr, 28, min_cyls)

    # Disk sectors 0..part_start-1 (MBR at LBA 0, PC-98 partition table at LBA 1)
    prefix = bytearray(part_start * 512)
    prefix[0x0FE] = 0x55
    prefix[0x0FF] = 0xAA
    prefix[0x1FE] = 0x55
    prefix[0x1FF] = 0xAA
    # PC-98 partition entry 0 at LBA 1 (offset 0x200), matching create_cli.py:
    # +00 mid, +01 sid, +04 ipl CHS (0,0,1), +08 start CHS (0,0,1),
    # +0C end CHS (spt-1, heads-1, min_cyls-1), +10 name[16].
    p_off = 512
    prefix[p_off + 0] = 0xA1  # bootable + FAT16 (PC-98 mid)
    prefix[p_off + 1] = 0x81  # active + DOS (PC-98 sid)
    prefix[p_off + 4] = 0
    prefix[p_off + 5] = 0
    struct.pack_into("<H", prefix, p_off + 6, 1)  # ipl_cyl = 1
    prefix[p_off + 8] = 0
    prefix[p_off + 9] = 0
    struct.pack_into("<H", prefix, p_off + 10, 1)  # start_cyl = 1
    prefix[p_off + 12] = spt - 1
    prefix[p_off + 13] = heads - 1
    struct.pack_into("<H", prefix, p_off + 14, min_cyls - 1)
    prefix[p_off + 16 : p_off + 32] = b"ARCHIVE         "

    with open(out_hdi_path, "wb") as f:
        f.write(hdr)
        f.write(prefix)
        f.write(part_img)
