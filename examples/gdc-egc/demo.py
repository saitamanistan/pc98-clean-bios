#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the guest display demo and capture each state as a PPM image."""

import argparse
import ctypes
from pathlib import Path
import subprocess
import tempfile

import unicorn


def main():
    here = Path(__file__).resolve().parent
    root = here.parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path, default=root / "dist/font/pc98font.bin")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "demo.bin"
        subprocess.run(["nasm", "-f", "bin", str(here / "demo.asm"),
                        "-o", str(binary)], check=True)
        code = binary.read_bytes()

    unicorn_lib = Path(unicorn.__file__).parent / "lib" / "libunicorn.so.2"
    ctypes.CDLL(str(unicorn_lib), mode=ctypes.RTLD_GLOBAL)
    lib = ctypes.CDLL(str(root / "unicorn-harness/core/libunicorn_pc98.so"))
    machine_ptr = ctypes.c_void_p
    lib.pc98_create_standalone.argtypes = [ctypes.c_void_p]
    lib.pc98_create_standalone.restype = machine_ptr
    lib.pc98_destroy.argtypes = [machine_ptr]
    lib.pc98_mem_write.argtypes = [machine_ptr, ctypes.c_uint32, ctypes.c_void_p,
                                   ctypes.c_uint32]
    lib.pc98_load_font.argtypes = [machine_ptr, ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_run.argtypes = [machine_ptr, ctypes.c_uint16, ctypes.c_uint16,
                            ctypes.c_uint64]
    lib.pc98_render_frame_rgb24.argtypes = [machine_ptr, ctypes.c_void_p,
                                            ctypes.c_uint32, ctypes.c_int]
    lib.pc98_render_frame_rgb24.restype = ctypes.c_uint32

    machine = lib.pc98_create_standalone(None)
    if not machine:
        raise RuntimeError("Could not create the PC-98 machine")
    try:
        font = args.font.read_bytes()
        if lib.pc98_load_font(machine, font, len(font)) != 0:
            raise RuntimeError("Could not load the font")
        if lib.pc98_mem_write(machine, 0x10000, code, len(code)) != 0:
            raise RuntimeError("Could not install the guest demo")
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        args.output.mkdir(parents=True, exist_ok=True)
        names = ("40-column", "graphics-stopped", "80-column", "text-stopped",
                 "gdc-egc-animation-preview")
        for index, name in enumerate(names):
            lib.pc98_run(machine, 0x1000, index * 3, 200_000)
            if lib.pc98_render_frame_rgb24(machine, rgb, len(rgb), 0) != len(rgb):
                raise RuntimeError(f"Could not render {name}")
            path = args.output / f"{index + 1}-{name}.ppm"
            path.write_bytes(b"P6\n640 400\n255\n" + bytes(rgb))
            print(path)
    finally:
        lib.pc98_destroy(machine)


if __name__ == "__main__":
    main()
