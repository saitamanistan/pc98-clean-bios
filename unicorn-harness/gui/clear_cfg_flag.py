#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Clear Control Flow Guard from a Windows PE so frozen Unicorn bundles can boot.

PyInstaller's bootloader is linked with /GUARD:CF, so every EXE it creates
carries IMAGE_DLLCHARACTERISTICS_GUARD_CF (0x4000).  Unicorn 2.1.4 on Windows
uses a custom setjmp/longjmp wrapper whose jmp_buf has Frame == 0; when CFG
is enforced the vcruntime validator rejects it in longjmp
(`__except_validate_jump_buffer` -> __fastfail with
FAST_FAIL_INVALID_SET_OF_CONTEXT, exit code 0xC0000409).  The frozen pc98-gui
dies as soon as guest execution starts (e.g. pressing BOOT), while plain
python.exe (no CFG) runs fine.

Upstream: unicorn-engine/unicorn#2281, pyinstaller/pyinstaller#9352.
Clearing the flag in the EXE optional header is equivalent to
`link /EDIT /GUARD:no`; it only affects the frozen launcher process.
"""

import argparse
import struct
import sys

GUARD_CF = 0x4000
# DllCharacteristics offset inside the Optional Header (same for PE32/PE32+).
DLL_CHARACTERISTICS_OFFSET = 0x46


def clear_guard_cfg(path):
    """Clear GUARD_CF in the PE at *path*.  Returns True if it was set."""
    with open(path, "rb") as f:
        data = bytearray(f.read())
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError(f"{path}: not a PE file (missing MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"{path}: not a PE file (missing PE signature)")
    opt = pe + 4 + 20
    if opt + DLL_CHARACTERISTICS_OFFSET + 2 > len(data):
        raise ValueError(f"{path}: truncated optional header")
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic not in (0x10B, 0x20B):
        raise ValueError(f"{path}: unknown optional header magic 0x{magic:04x}")
    off = opt + DLL_CHARACTERISTICS_OFFSET
    value = struct.unpack_from("<H", data, off)[0]
    new_value = value & ~GUARD_CF & 0xFFFF
    if new_value != value:
        struct.pack_into("<H", data, off, new_value)
        with open(path, "r+b") as f:
            f.seek(off)
            f.write(struct.pack("<H", new_value))
    return bool(value & GUARD_CF)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("exe", nargs="+", help="Windows PE executable to patch")
    args = ap.parse_args(argv)
    for path in args.exe:
        try:
            changed = clear_guard_cfg(path)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        state = "cleared GUARD_CF" if changed else "GUARD_CF already clear"
        print(f"{path}: {state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
