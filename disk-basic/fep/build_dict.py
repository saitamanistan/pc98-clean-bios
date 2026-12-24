#!/usr/bin/env python3
"""Build a compact FEP dictionary from an SKK-JISYO file.

Offline development tool only; the C core does not depend on this script.

Layout (little-endian):

  header (32 bytes)
    magic[4] = "FEPD"
    u8  version
    u8  flags
    u16 block_entries
    u16 entry_count
    u16 block_count
    u32 index_offset          # start of the first-byte index
    u32 block_index_offset    # start of the block index
    u32 data_offset
    u32 file_size
    u8  reserved[4]

  first-byte index (256 * 4 bytes)
    u16 first_block
    u16 block_count

  block index (block_count * 24 bytes)
    u8  key_len
    u8  key[15]          # full first key of the block, zero padded
    u32 block_offset
    u16 entry_count
    u16 reserved

  block data
    u8  entry_count
    repeated:
      u8  prefix_suffix  # high nibble prefix_len, low nibble suffix_len
      u8  suffix[suffix_len]
      u8  candidate_count
      repeated:
        u8  candidate_len
        u8  candidate[candidate_len]   # Shift-JIS

Blocks never cross a first-byte boundary, so the first-byte index maps
directly to a contiguous run of blocks.

Keys use a 1-byte code: ASCII as-is, hiragana U+3041..U+3096 as
0x80 + (cp - 0x3041), and U+30FC ('ー') as 0xD6.
"""

from __future__ import annotations

import argparse
import struct
import sys
import urllib.request
from pathlib import Path

MAGIC = b"FEPD"
VERSION = 1
BLOCK_ENTRIES = 64
HEADER_SIZE = 32
INDEX_ENTRY_SIZE = 24
INDEX_KEY_BYTES = 15
FIRST_INDEX_ENTRIES = 256
FIRST_INDEX_ENTRY_SIZE = 4

KANA_FIRST = 0x3041
KANA_LAST = 0x3096
KANA_BASE = 0x80
LONG_VOWEL = 0x30FC
LONG_VOWEL_CODE = 0xD6


def read_source(source: str) -> bytes:
    if source.startswith("http://") or source.startswith("https://"):
        with urllib.request.urlopen(source) as response:
            return response.read()
    return Path(source).read_bytes()


def encode_key(key: str) -> bytes:
    out = bytearray()
    for ch in key:
        cp = ord(ch)
        if cp < 0x80:
            out.append(cp)
        elif KANA_FIRST <= cp <= KANA_LAST:
            out.append(KANA_BASE + (cp - KANA_FIRST))
        elif cp == LONG_VOWEL:
            out.append(LONG_VOWEL_CODE)
        else:
            raise ValueError(f"unencodable key character U+{cp:04X} in {key!r}")
    return bytes(out)


def parse_skk(text: str) -> dict[str, list[str]]:
    entries: dict[str, list[str]] = {}

    for line in text.splitlines():
        if not line or line.startswith(";;") or " /" not in line:
            continue
        key, rest = line.split(" ", 1)
        if not key or not rest.startswith("/"):
            continue

        candidates: list[str] = []
        for part in rest.split("/"):
            candidate = part.split(";", 1)[0]
            if candidate:
                candidates.append(candidate)
        if not candidates:
            continue

        bucket = entries.setdefault(key, [])
        for candidate in candidates:
            if candidate not in bucket:
                bucket.append(candidate)

    return entries


def common_prefix_len(a: bytes, b: bytes) -> int:
    limit = min(len(a), len(b))
    i = 0
    while i < limit and a[i] == b[i]:
        i += 1
    return i


def split_chunks(items, block_entries: int):
    chunks = []
    current = []
    current_first = None

    for item in items:
        key = item[0]
        if current and (len(current) >= block_entries or key[0] != current_first):
            chunks.append(current)
            current = []
        if not current:
            current_first = key[0]
        current.append(item)

    if current:
        chunks.append(current)
    return chunks


def build_blocks(chunks):
    blocks = []
    skipped_candidates = 0
    max_key_len = 0
    max_candidate_len = 0

    for chunk in chunks:
        block = bytearray()
        if len(chunk) > 0xFF:
            raise ValueError("block entry count does not fit in u8")
        block += struct.pack("<B", len(chunk))
        previous = b""

        for index, (key, candidates) in enumerate(chunk):
            max_key_len = max(max_key_len, len(key))
            prefix_len = 0 if index == 0 else common_prefix_len(previous, key)
            suffix = key[prefix_len:]
            if prefix_len > 0x0F or len(suffix) > 0x0F:
                raise ValueError("key does not fit in a nibble-packed prefix/suffix")
            if len(candidates) > 0xFF:
                raise ValueError("candidate count does not fit in u8")

            encoded_candidates = []
            for candidate in candidates:
                encoded = candidate.encode("shift_jis", "ignore")
                if not encoded:
                    skipped_candidates += 1
                    continue
                if len(encoded) > 0xFF:
                    raise ValueError("candidate too long for a 1-byte length")
                max_candidate_len = max(max_candidate_len, len(encoded))
                encoded_candidates.append(encoded)

            block += struct.pack("<B", (prefix_len << 4) | len(suffix))
            block += suffix
            block += struct.pack("<B", len(encoded_candidates))
            for encoded in encoded_candidates:
                block += struct.pack("<B", len(encoded))
                block += encoded

            previous = key

        blocks.append((chunk[0][0], bytes(block), len(chunk)))

    return blocks, skipped_candidates, max_key_len, max_candidate_len


def build_dictionary(source: str, output: Path,
                     block_entries: int = BLOCK_ENTRIES) -> None:
    input_bytes = read_source(source)
    text = input_bytes.decode("euc_jp")
    entries = parse_skk(text)

    items = []
    for key, candidates in entries.items():
        items.append((encode_key(key), candidates))
    items.sort(key=lambda item: item[0])

    chunks = split_chunks(items, block_entries)
    blocks, skipped, max_key_len, max_candidate_len = build_blocks(chunks)

    first_index_size = FIRST_INDEX_ENTRIES * FIRST_INDEX_ENTRY_SIZE
    block_index_offset = HEADER_SIZE + first_index_size
    block_index_size = len(blocks) * INDEX_ENTRY_SIZE
    data_offset = block_index_offset + block_index_size

    first_index = bytearray(first_index_size)
    first_blocks = {}
    for block_index, (first_key, _block, _count) in enumerate(blocks):
        first_byte = first_key[0]
        if first_byte not in first_blocks:
            first_blocks[first_byte] = [block_index, 0]
        first_blocks[first_byte][1] += 1
    for first_byte, (start, count) in first_blocks.items():
        struct.pack_into(
            "<HH",
            first_index,
            first_byte * FIRST_INDEX_ENTRY_SIZE,
            start,
            count,
        )

    index = bytearray()
    data = bytearray()
    offset = data_offset
    for first_key, block, count in blocks:
        if len(first_key) > INDEX_KEY_BYTES:
            raise ValueError("first key does not fit in the fixed index entry")
        index += struct.pack("<B", len(first_key))
        index += first_key.ljust(INDEX_KEY_BYTES, b"\0")
        index += struct.pack("<IHH", offset, count, 0)
        data += block
        offset += len(block)

    file_size = data_offset + len(data)
    header = struct.pack(
        "<4sBBHHHIIII4s",
        MAGIC,
        VERSION,
        0,
        block_entries,
        len(items),
        len(blocks),
        HEADER_SIZE,
        block_index_offset,
        data_offset,
        file_size,
        b"\0\0\0\0",
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(header + first_index + index + data)

    key_bytes = sum(len(encoded) for encoded, _ in items)
    print(f"source              : {source}")
    print(f"input bytes (EUC-JP): {len(input_bytes)}")
    print(f"entries             : {len(items)}")
    print(f"blocks              : {len(blocks)}")
    print(f"key bytes (1B kana) : {key_bytes}")
    print(f"max key length      : {max_key_len}")
    print(f"max candidate length: {max_candidate_len} (SJIS bytes)")
    print(f"skipped candidates  : {skipped}")
    print(f"header              : {HEADER_SIZE}")
    print(f"first-byte index    : {first_index_size}")
    print(f"block index         : {block_index_size}")
    print(f"data                : {len(data)}")
    print(f"output bytes        : {file_size}")
    print(f"ratio               : {file_size / len(input_bytes) * 100:.1f}%")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", help="SKK-JISYO.M path or URL")
    parser.add_argument(
        "--block-entries",
        type=int,
        default=BLOCK_ENTRIES,
        help="entries per block (default: %(default)s; the DISK-BASIC "
        "build uses 32 so one block fits the resident block cache)",
    )
    parser.add_argument("output", type=Path, help="output .fepd path")
    args = parser.parse_args()

    try:
        build_dictionary(args.source, args.output, args.block_entries)
    except Exception as exc:  # noqa: BLE001 - CLI should report any failure
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
