#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Time the original Mexican hat listing and optionally profile BASIC lines."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

import harness
from tokenize import tokenize
from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_IP

MARKER = b"MEXICAN HAT"
ROOT = Path(harness.ROOT)
BUDGET = 1_500_000_000
PHASES = ("other", "COS table", "radius search", "drawing statements")


def phase(line):
    if line == 120:
        return "COS table"
    if 230 <= line <= 280:
        return "radius search"
    if line in (320, 330):
        return "drawing statements"
    return "other"


def record_lines(image):
    lines = {}
    offset = 0
    while length := int.from_bytes(image[offset:offset + 2], "little"):
        lines[offset] = int.from_bytes(image[offset + 2:offset + 4], "little")
        offset += length
    return lines


def record_pointer(elf):
    # cur_rec is a DS-relative far pointer. Use the matching ELF to locate it.
    symbols = subprocess.check_output(["readelf", "-sW", elf], text=True)
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) == 8 and fields[-1] == "cur_rec":
            return 0x600 + int(fields[1], 16)
    raise ValueError("profile requires cur_rec in the matching harness ELF")


def current_run(directory, source, profile):
    image = tokenize(source)
    bank = (directory / "basic_harness.bin").read_bytes()
    symbols = harness.symbols(directory / "basic_harness.map")
    graphics = (directory / "basic_gfx_ext.bin").read_bytes()
    if profile:
        sys.path.insert(0, str(ROOT / "tests/genuine_diff"))
        import genuine_run as genuine

        profile_run = genuine.lib().gr_profile_run
        profile_run.restype = ctypes.c_int
        profile_run.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64,
                                ctypes.c_size_t, ctypes.c_uint64, ctypes.c_char_p,
                                ctypes.POINTER(ctypes.c_uint64)]
        phases = bytearray(65536)
        for offset, line in record_lines(image).items():
            phases[offset] = PHASES.index(phase(line))
        phases = bytes(phases)
        counts = (ctypes.c_uint64 * len(PHASES))()
        pointer = record_pointer(directory / "basic_harness.elf")

    def execute(uc, start, end, budget):
        nonlocal elapsed
        if profile:
            error = profile_run(uc._uch, start, end, budget, pointer, phases, counts)
            if error:
                raise UcError(error)
        else:
            start_time = perf_counter()
            uc.emu_start(start, end, count=budget)
            elapsed = perf_counter() - start_time
        pc = uc.reg_read(UC_X86_REG_CS) * 16 + uc.reg_read(UC_X86_REG_IP)
        if pc != end:
            raise RuntimeError(f"execution did not reach the harness halt (PC={pc:#x})")

    elapsed = 0
    output, _, _, vram, mode = harness.run_case(
        bank, symbols, image, symbols["harness_run"], count=BUDGET,
        gfx_ext_image=graphics, capture_vram=True, execute=execute)
    if output.strip() != MARKER or mode != 3:
        raise RuntimeError(f"incomplete drawing: mode={mode}, output={output!r}")
    result = {"display_sha256": hashlib.sha256(vram).hexdigest()}
    if profile:
        if not all(counts):
            raise RuntimeError("the profile did not observe every drawing phase")
        result["instructions"] = sum(counts)
        result["instructions_by_phase"] = dict(zip(PHASES, counts))
    else:
        result["seconds"] = elapsed
    return result


def genuine_run(source):
    sys.path.insert(0, str(ROOT / "tests/genuine_diff"))
    import genuine_run as genuine

    image = genuine.cmt_image(source)
    run = genuine.GenuineRun()
    try:
        run.load_cmt_program(image)
        submit = run.prepare_run_until(MARKER, BUDGET // 60000)
        start = perf_counter()
        completed = submit()
        elapsed = perf_counter() - start
        if not completed:
            raise RuntimeError(f"genuine ROM did not complete: {run.screen_text()!r}")
        return {"seconds": elapsed}
    finally:
        run.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("listing", type=Path, help="original mexican_hat.bas")
    parser.add_argument("--rom-dir", type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--profile", action="store_true")
    mode.add_argument("--genuine", action="store_true")
    args = parser.parse_args()
    source = args.listing.read_text(encoding="ascii")
    result = (genuine_run(source) if args.genuine
              else current_run(args.rom_dir, source, args.profile))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
