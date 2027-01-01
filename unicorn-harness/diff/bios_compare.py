#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Paired black-box BIOS calls in two disposable ROM sessions."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import struct
import sys

import run_unicorn_diff as rig

DEFAULT_ROM = rig._GENUINE_DIFF_DIR.parent / "genuine-roms"
DEFAULT_BANKS = rig._REPO / "dist" / "banks"
REGS = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di")
CASES = {
    "keyboard": [(0x18, {"ax": ax}) for ax in (0x0200, 0x0400, 0x040f, 0x0100)],
    "display": [(0x18, {"ax": ax}) for ax in (0x0b00, 0x4100, 0x4000)],
}


def differences(a, b):
    return {key: [a.get(key), b.get(key)] for key in sorted(a.keys() | b.keys())
            if key not in ("ports", "port_count") and a.get(key) != b.get(key)}


def probe(session, lib, vector, values):
    if session.mem_read(4 * vector, 4) == bytes(4):
        raise RuntimeError("missing interrupt vector")
    # Run an identical caller from conventional RAM. Capture outputs with
    # CS overrides so even a changed DS or ES cannot redirect the report.
    code = bytearray.fromhex("fa b8 00 30 8e d0 bc 00 fe b8 00 40 8e d8 8e c0 68 02 02 9d")
    inputs = dict.fromkeys(REGS, 0)
    inputs.update(values)
    inputs["sp"] = 0xfe00
    for n, name in enumerate(REGS):
        code += struct.pack("<BH", 0xb8 + n, inputs[name])
    code += bytes([0xcd, vector])
    for n in range(8):
        code += bytes([0x2e, 0x89, 6 + n * 8]) + struct.pack("<H", 0x200 + n * 2)
    code += bytes.fromhex("2e 8c 1e 10 02 2e 8c 06 12 02 9c 2e 8f 06 14 02")
    code += bytes.fromhex("2e c7 06 16 02 a5 5a f4")
    session.mem_write(0x20000, bytes(code))
    session.mem_write(0x20200, bytes(24))
    session.mem_write(0x40000, bytes(256))
    before = session.mem_read(0xa0000, 4000)
    port_start = lib.gr_port_log_count(session._sess)
    errors = lib.gr_err_count(session._sess)
    lib.gr_run_at(session._sess, 0x2000, 0, 500000)
    raw = session.mem_read(0x20200, 24)
    if raw[-2:] != bytes.fromhex("a5 5a") or lib.gr_err_count(session._sess) != errors:
        raise RuntimeError("interrupt did not complete cleanly")
    output = dict(zip(REGS + ("ds", "es", "flags"), struct.unpack("<11H", raw[:-2])))
    after = session.mem_read(0xa0000, len(before))
    output["text"] = [[i, value] for i, value in enumerate(after) if before[i] != value]
    output["buffer"] = [[i, value] for i, value in enumerate(session.mem_read(0x40000, 256)) if value]
    count = lib.gr_port_log_count(session._sess)
    ports = (ctypes.c_uint32 * count)()
    lib.gr_port_log_copy(session._sess, ports, count)
    # I/O sequences are diagnostic evidence, not a required implementation order.
    output["ports"] = [[v >> 16, v & 65535] for v in ports[port_start:port_start+64]]
    output["port_count"] = count - port_start
    return output


def run(rom, banks, suite, request=None):
    if not all((rom / f).is_file() for f in ("bios.rom", "itf.rom")):
        return dict(status="unavailable", reason="Set PC98_GENUINE_DIR to the local BIOS and ITF directory.")
    if not all((banks / f"pc98bank{i}.bin").is_file() for i in range(8)):
        return dict(status="unavailable", reason="Build the eight clean banks first.")
    if not rig._LOCAL_LIB.is_file():
        return dict(status="unavailable", reason="Build the Unicorn differential rig first.")
    if any((banks / f"pc98bank{i}.bin").stat().st_size != 32768 for i in range(8)):
        return dict(status="unavailable", reason="Expected 32 KiB per bank.")
    os.environ["PC98_GENUINE_DIR"] = str(rom.resolve())
    sys.path.insert(0, str(rig._GENUINE_DIFF_DIR))
    import genuine_run as gr
    gr.BIOS_ROM = str(rom / "bios.rom")
    gr.ITF_ROM = str(rom / "itf.rom")
    lib = gr._load_lib(str(rig._LOCAL_LIB))
    gr._LIB = lib
    lib.gr_port_log_count.argtypes = [ctypes.c_void_p]
    lib.gr_port_log_count.restype = ctypes.c_uint32
    lib.gr_port_log_copy.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
    lib.gr_port_log_copy.restype = ctypes.c_uint32
    for fn in (lib.gr_set_window, lib.gr_set_80col):
        fn.argtypes = [ctypes.c_void_p, ctypes.c_int]
        fn.restype = None
    cases = [request] if request else CASES[suite]
    results = []
    for vector, values in cases:
        row = dict(vector=vector, inputs=values)
        results.append(row)
        for label, factory in (("genuine", lambda: rig.boot_genuine(gr)),
                               ("clean", lambda: rig.boot_clean(gr, banks))):
            session = None
            try:
                session = factory()
                lib.gr_set_80col(session._sess, 1)
                # Release all keys and normalize the public BIOS key queue.
                session.mem_write(0x0502, bytes(32))
                session.mem_write(0x0524, bytes.fromhex("02 05 02 05 00"))
                session.mem_write(0x052a, bytes(17))
                row[label] = probe(session, lib, vector, values)
            except Exception as exc:
                return dict(status="incomplete", leg=label, vector=vector, inputs=values,
                            reason=type(exc).__name__ + ": " + str(exc).splitlines()[0][:100])
            finally:
                if session:
                    session.close()
        row["differences"] = differences(row["genuine"], row["clean"])
    first = next((i for i, r in enumerate(results) if r["differences"]), None)
    return dict(status="completed", equal=first is None, first_difference=first, cases=results,
                scope="Caller registers, flags, text and transfer buffer deltas. OUT history is diagnostic only.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--genuine-dir", type=Path, default=os.getenv("PC98_GENUINE_DIR") or DEFAULT_ROM)
    parser.add_argument("--banks", type=Path, default=DEFAULT_BANKS)
    parser.add_argument("--suite", choices=CASES, default="keyboard")
    parser.add_argument("--int", dest="vector", type=lambda s: int(s, 0), choices=(0x18, 0x1b, 0x1c, 0x1f))
    for name in REGS:
        if name != "sp":
            parser.add_argument("--" + name, type=lambda s: int(s, 0))
    args = parser.parse_args()
    values = {k: v for k, v in vars(args).items() if k in REGS and v is not None}
    if (values and not args.vector) or any(not 0 <= v <= 65535 for v in values.values()):
        parser.error("register inputs require --int and 16-bit values")
    request = (args.vector, values) if args.vector else None
    try:
        report = run(args.genuine_dir, args.banks, args.suite, request)
    except (ImportError, OSError, AttributeError) as exc:
        report = dict(status="unavailable", reason=type(exc).__name__ + " loading the differential rig")
    print(json.dumps(report))
    return 0 if report["status"] == "completed" else 2


if __name__ == "__main__":
    sys.exit(main())
