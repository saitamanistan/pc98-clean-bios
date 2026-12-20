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


def build_fdi(ipl_path: Path, resident_path: Path, out_path: Path) -> None:
    ipl = ipl_path.read_bytes()
    resident = resident_path.read_bytes()
    if len(ipl) > BYTES_PER_SECTOR:
        raise ValueError(f"IPL too large: {len(ipl)} > {BYTES_PER_SECTOR}")
    if len(resident) > BYTES_PER_SECTOR:
        raise ValueError(f"resident too large: {len(resident)} > {BYTES_PER_SECTOR}")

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

    # Place a Clean-Room sample directory at C=35, H=0, R=1 (16-byte entries)
    dir_off = ((35 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    sample_entries = [
        (b"HELLO ", b"BAS", 0x80, 0x01),  # 0x80 = tokenized BASIC program
        (b"DEMO  ", b"BAS", 0x80, 0x02),
        (b"README", b"TXT", 0x00, 0x03),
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
    data[dir_off : dir_off + len(dir_sec)] = dir_sec
    # Terminate sector R=2 with 0xFF so FILES stops cleanly
    dir_sec2_off = ((35 * HEADS + 0) * SECTORS_PER_TRACK + 1) * BYTES_PER_SECTOR
    data[dir_sec2_off : dir_sec2_off + 256] = b"\xff" * 256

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

    # Write sample DEMO.BAS at cluster 2 (C=2, H=0, R=1)
    demo_prog = (
        encode_line(10, b'\xc0"CLEAN-ROOM DISK-BASIC DEMO"')
        + encode_line(20, b"\x9eI\xf11\xda3:\xc0I:\xb7")
        + encode_line(30, b"\x9a")
        + b"\x1a"
    )
    demo_off = ((2 * HEADS + 0) * SECTORS_PER_TRACK + 0) * BYTES_PER_SECTOR
    data[demo_off : demo_off + len(demo_prog)] = demo_prog

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header + data)
    print(
        f"Wrote {out_path} ({len(header) + len(data)} bytes: "
        f"IPL={len(ipl)}B, resident={len(resident)}B)"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ipl", type=Path, required=True)
    ap.add_argument("--resident", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    build_fdi(args.ipl, args.resident, args.out)


if __name__ == "__main__":
    main()
