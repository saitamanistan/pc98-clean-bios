#!/usr/bin/env python3
"""Build a bootable PC-98 2HD 1.25MB Anex86 .fdi image for Clean-Room DISK-BASIC."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

# PC-98 2HD 1.25MB geometry: 77 cyls x 2 heads x 8 sectors x 1024 bytes
FDI_HEADER_SIZE = 0x1000
FDD_TYPE_2HD = 0x90
BYTES_PER_SECTOR = 1024
SECTORS_PER_TRACK = 8
HEADS = 2
CYLINDERS = 77
DATA_SIZE = CYLINDERS * HEADS * SECTORS_PER_TRACK * BYTES_PER_SECTOR


RESIDENT_MAX_BYTES = 4 * BYTES_PER_SECTOR
EXT1200_MAX_BYTES = 4 * BYTES_PER_SECTOR
DISK_EXT_MAX_BYTES = 8 * BYTES_PER_SECTOR


def build_fdi(ipl_path: Path, resident_path: Path, ext1200_path: Path, disk_ext_path: Path, out_path: Path, fepeng_path: Path = None, fepblk_path: Path = None, fepdic_path: Path = None) -> None:
    ipl = ipl_path.read_bytes()
    resident = resident_path.read_bytes()
    ext1200 = ext1200_path.read_bytes()
    disk_ext = disk_ext_path.read_bytes()
    if len(ipl) > BYTES_PER_SECTOR:
        raise ValueError(f"IPL too large: {len(ipl)} > {BYTES_PER_SECTOR}")
    if len(resident) > RESIDENT_MAX_BYTES:
        raise ValueError(f"resident too large: {len(resident)} > {RESIDENT_MAX_BYTES}")
    if len(ext1200) > EXT1200_MAX_BYTES:
        raise ValueError(f"ext1200 too large: {len(ext1200)} > {EXT1200_MAX_BYTES}")
    if len(disk_ext) > DISK_EXT_MAX_BYTES:
        raise ValueError(f"disk_ext too large: {len(disk_ext)} > {DISK_EXT_MAX_BYTES}")

    header = bytearray(FDI_HEADER_SIZE)
    struct.pack_into(
        "<IIIIIIII",
        header,
        0,
        0,                  # reserved
        FDD_TYPE_2HD,       # fdd type (2HD 1.25MB)
        FDI_HEADER_SIZE,    # header size
        DATA_SIZE,          # data size
        BYTES_PER_SECTOR,   # bytes per sector
        SECTORS_PER_TRACK,  # sectors per track
        HEADS,              # heads
        CYLINDERS,          # cylinders
    )

    data = bytearray(DATA_SIZE)
    # C=0, H=0, R=1 -> offset 0x0000
    data[0 : len(ipl)] = ipl
    # C=0, H=0, R=2 -> offset 0x0400
    data[BYTES_PER_SECTOR : BYTES_PER_SECTOR + len(resident)] = resident
    # C=0, H=1, R=1 -> offset 0x2000 (8 * 1024)
    ext_off = SECTORS_PER_TRACK * BYTES_PER_SECTOR
    data[ext_off : ext_off + len(disk_ext)] = disk_ext
    # C=1, H=1, R=1 -> offset 0x6000 (24 * 1024): extension module (segment 1200, offset 1000h)
    ext1200_off = ((1 * HEADS + 1) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    data[ext1200_off : ext1200_off + len(ext1200)] = ext1200

    # Place a Clean-Room sample directory at C=35, H=0, R=1 (16-byte entries)
    dir_off = ((35 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    sample_entries = [
        (b"HELLO ", b"BAS", 0x80, 0x01),  # 0x80 = tokenized BASIC program
        (b"DEMO  ", b"BAS", 0x80, 0x02),
        (b"README", b"TXT", 0x00, 0x03),
        (b"MENU  ", b"BAS", 0x80, 0x04),
    ]
    dir_sec = bytearray(b"\xff" * 256)
    for idx, (name, ext, attr, cluster) in enumerate(sample_entries):
        entry = bytearray(16)
        entry[0:6] = name
        entry[6:9] = ext
        entry[9] = attr
        entry[10] = cluster
        entry[11:16] = b"\xff" * 5
        dir_sec[idx * 16 : (idx + 1) * 16] = entry

    # Issue #307: the FEP engine image and block image ride as
    # ordinary chained files on head 0, cylinders 36..43 (R=1..4).
    # FEPDIC.FEP may be larger than the remaining head-0 cylinders
    # (e.g. SKK-JISYO.ML, ~611 KiB = 153 clusters), so it is placed
    # directly across the unused 4 KiB slots of cylinders 36..76
    # (156 slots total = 624 KiB), leaving the resident loader and
    # sample files untouched.
    def fepdic_slot_chs(slot: int) -> tuple[int, int, int]:
        if slot < 32:
            return (45 + slot, 0, 1)
        if slot < 73:
            return (36 + (slot - 32), 0, 5)
        if slot < 114:
            return (36 + (slot - 73), 1, 1)
        if slot < 155:
            return (36 + (slot - 114), 1, 5)
        raise ValueError(f"FEPDIC too large: slot {slot} exceeds 155 slots (620 KiB)")

    fep_files = []
    if fepeng_path is not None:
        fep_files.append((b"FEPENG", b"BIN", fepeng_path.read_bytes()))
    if fepblk_path is not None:
        fep_files.append((b"FEPBLK", b"BIN", fepblk_path.read_bytes()))
    fep_fat = {}
    next_cluster = 36
    dir_idx = len(sample_entries)
    for name, ext, blob in fep_files:
        ncl = (len(blob) + 4095) // 4096
        first = next_cluster
        for i in range(ncl):
            chunk = blob[i * 4096 : (i + 1) * 4096]
            coff = ((next_cluster * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
            data[coff : coff + len(chunk)] = chunk
            if i + 1 < ncl:
                fep_fat[next_cluster] = next_cluster + 1
            else:
                fep_fat[next_cluster] = 0xC0 | ((len(chunk) + BYTES_PER_SECTOR - 1) // BYTES_PER_SECTOR)
            next_cluster += 1
        entry = bytearray(16)
        entry[0:6] = name
        entry[6:9] = ext
        entry[9] = 0x00
        entry[10] = first
        entry[11:16] = b"\xff" * 5
        dir_sec[dir_idx * 16 : (dir_idx + 1) * 16] = entry
        dir_idx += 1
    if fepdic_path is not None:
        blob = fepdic_path.read_bytes()
        ncl = (len(blob) + 4095) // 4096
        if ncl > 155:
            raise ValueError(f"FEPDIC.FEP too large: {len(blob)} bytes ({ncl} clusters > 155)")
        for slot in range(ncl):
            chunk = blob[slot * 4096 : (slot + 1) * 4096]
            cyl, head, sec_base = fepdic_slot_chs(slot)
            coff = ((cyl * HEADS + head) * SECTORS_PER_TRACK + (sec_base - 1)) * BYTES_PER_SECTOR
            data[coff : coff + len(chunk)] = chunk
        fep_fat[45] = 0xFE
        entry = bytearray(16)
        entry[0:6] = b"FEPDIC"
        entry[6:9] = b"FEP"
        entry[9] = 0x00
        entry[10] = 45
        entry[11:16] = b"\xff" * 5
        dir_sec[dir_idx * 16 : (dir_idx + 1) * 16] = entry
        dir_idx += 1
    data[dir_off : dir_off + len(dir_sec)] = dir_sec
    # Terminate sector R=2 with 0xFF so FILES stops cleanly
    dir_sec2_off = ((35 * HEADS + 0) * SECTORS_PER_TRACK + 1) * BYTES_PER_SECTOR
    data[dir_sec2_off : dir_sec2_off + 256] = b"\xff" * 256

    # Write clean-room 8-bit FAT table at C=35, H=0, R=3 (1 byte per cluster)
    # 0xFF = free, 0xFE = reserved/system, 0xC1..0xCF = EOF (used sectors)
    fat_off = ((35 * HEADS + 0) * SECTORS_PER_TRACK + 2) * BYTES_PER_SECTOR
    fat = bytearray(b"\xff" * 256)
    fat[0] = 0xFE   # track 0 / system
    fat[35] = 0xFE  # directory + FAT cylinder
    for _name, _ext, _attr, cl in sample_entries:
        fat[cl] = 0xC4  # single-cluster EOF (4 sectors max)
    for cl, val in fep_fat.items():
        fat[cl] = val
    data[fat_off : fat_off + len(fat)] = fat

    # Write sample tokenized BASIC program HELLO.BAS at cluster 1 (C=1, H=0, R=1)
    def encode_line(lineno: int, body: bytes) -> bytes:
        total = 4 + len(body) + 1
        return struct.pack("<HH", total, lineno) + body + b"\x00"

    hello_prog = (
        encode_line(10, b'\xc0"HELLO FROM CLEAN-ROOM DISK-BASIC!"')
        + encode_line(20, b"\x9a")
        + b"\x1a"
    )
    hello_off = ((1 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    data[hello_off : hello_off + len(hello_prog)] = hello_prog

    def tok_num(n: int) -> bytes:
        if 0 <= n <= 9:
            return bytes([0x10 + n])
        if 0 <= n <= 255:
            return bytes([0x0F, n])
        return b"\x1c" + struct.pack("<H", n & 0xFFFF)

    # Write sample DEMO.BAS at cluster 2 (C=2, H=0, R=1)
    demo_prog = (
        encode_line(10, b'\xc0"CLEAN-ROOM DISK-BASIC DEMO"')
        + encode_line(20, b"\x9eI\x00!\xf1" + tok_num(1) + b"\xda" + tok_num(3) + b":\xc0I\x00!:\xb7")
        + encode_line(30, b"\x9a")
        + b"\x1a"
    )
    demo_off = ((2 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    data[demo_off : demo_off + len(demo_prog)] = demo_prog

    # Write clean-room README.TXT at cluster 3 (C=3, H=0, R=1)
    readme_text = (
        b"M26 DISK-BASIC (Misato standard basic)\r\n"
        b"Clean-room PC-98 DISK-BASIC floppy image.\r\n"
        b"Try: FILES, TYPE \"README.TXT\", RUN \"HELLO.BAS\", RUN \"MENU.BAS\".\r\n"
        b"\x1a"
    )
    readme_off = ((3 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    data[readme_off : readme_off + len(readme_text)] = readme_text

    # Write clean-room MENU.BAS at cluster 4 (C=4, H=0, R=1)
    # Uses ESC K / ESC H (JIS X 0208), COLOR 5 (cyan), COLOR 23 (reverse white), LOCATE.
    def jis_esc(text: str) -> bytes:
        raw = text.encode("iso2022_jp")
        return raw.replace(b"\x1b$B", b"\x1bK").replace(b"\x1b(B", b"\x1bH")

    # Token constants (from bios/basic/tools/tokens.py)
    T_CLS = b"\x8f"     # CLS
    T_COLOR = b"\x8e"   # COLOR
    T_LOCATE = b"\xac"  # LOCATE
    T_PRINT = b"\xc0"   # PRINT
    T_END = b"\x9a"     # END
    T_FOR = b"\x9e"     # FOR
    T_TO = b"\xda"      # TO
    T_NEXT = b"\xb7"    # NEXT
    T_EQ = b"\xf1"      # =
    VAR_Y = b"Y\x00!"   # single-precision variable Y

    top_bar = jis_esc("┌" + "─" * 28 + "┐")
    side_bar = jis_esc("│")
    bot_bar = jis_esc("└" + "─" * 28 + "┘")
    title = jis_esc("【 ユーティリティ 】")
    item1 = jis_esc("  ファイル一覧表示   (FILES )  ")
    item2 = jis_esc("  HELLO サンプル実行 (HELLO )  ")
    item3 = jis_esc("  DEMO サンプル実行  (DEMO  )  ")
    item4 = jis_esc("  システム情報表示   (INFO  )  ")
    footer = jis_esc("《 M26 DISK-BASIC クリーンルーム MENU 》")

    menu_prog = (
        encode_line(10, T_CLS + b":" + T_COLOR + tok_num(7))
        + encode_line(20, T_LOCATE + tok_num(6) + b"," + tok_num(1) + b":" + T_PRINT + b'"' + title + b'"')
        + encode_line(30, T_COLOR + tok_num(5) + b":" + T_LOCATE + tok_num(8) + b"," + tok_num(3) + b":" + T_PRINT + b'"' + top_bar + b'"')
        + encode_line(
            40,
            T_FOR + VAR_Y + T_EQ + tok_num(4) + T_TO + tok_num(16) + b":"
            + T_LOCATE + tok_num(8) + b"," + VAR_Y + b":" + T_PRINT + b'"' + side_bar + b'";:'
            + T_LOCATE + tok_num(66) + b"," + VAR_Y + b":" + T_PRINT + b'"' + side_bar + b'":'
            + T_NEXT + VAR_Y,
        )
        + encode_line(50, T_LOCATE + tok_num(8) + b"," + tok_num(17) + b":" + T_PRINT + b'"' + bot_bar + b'"')
        + encode_line(60, T_COLOR + tok_num(23) + b":" + T_LOCATE + tok_num(10) + b"," + tok_num(4) + b":" + T_PRINT + b'"' + item1 + b'"')
        + encode_line(70, T_COLOR + tok_num(7) + b":" + T_LOCATE + tok_num(10) + b"," + tok_num(5) + b":" + T_PRINT + b'"' + item2 + b'"')
        + encode_line(80, T_LOCATE + tok_num(10) + b"," + tok_num(6) + b":" + T_PRINT + b'"' + item3 + b'"')
        + encode_line(90, T_LOCATE + tok_num(10) + b"," + tok_num(7) + b":" + T_PRINT + b'"' + item4 + b'"')
        + encode_line(100, T_LOCATE + tok_num(8) + b"," + tok_num(19) + b":" + T_PRINT + b'"' + footer + b'"')
        + encode_line(110, T_LOCATE + tok_num(0) + b"," + tok_num(21) + b":" + T_END)
        + b"\x1a"
    )
    menu_off = ((4 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    data[menu_off : menu_off + len(menu_prog)] = menu_prog

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header + data)
    print(
        f"Wrote {out_path} ({len(header) + len(data)} bytes: "
        f"IPL={len(ipl)}B, resident={len(resident)}B, ext1200={len(ext1200)}B, "
        f"disk_ext={len(disk_ext)}B)"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ipl", type=Path, required=True)
    ap.add_argument("--resident", type=Path, required=True)
    ap.add_argument("--ext1200", type=Path, required=True)
    ap.add_argument("--disk-ext", type=Path, required=True)
    ap.add_argument("--fepeng", type=Path)
    ap.add_argument("--fepblk", type=Path)
    ap.add_argument("--fepdic", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    build_fdi(args.ipl, args.resident, args.ext1200, args.disk_ext, args.out, args.fepeng, args.fepblk, args.fepdic)


if __name__ == "__main__":
    main()
