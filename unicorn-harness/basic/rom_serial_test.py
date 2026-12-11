#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a numbered BASIC program from virtual CAS2 tape on the built ROM.

COM1 writes are captured by the Unicorn bench UART and saved as text.
"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "pc98-basic"))
sys.path.insert(0, os.path.join(ROOT, "bios", "basic", "tools"))
sys.path.insert(0, os.path.dirname(__file__))
from pc98_basic import Machine, key_bytes, load_banks
from tokenize import tokenize


def frame_cas2(source, name="TEST"):
    image = tokenize(source)
    return b"\xd3" * 10 + name.encode("ascii")[:6].ljust(6, b"\0") + image + b"\x1a\0\0\0\0"


def serialise_source(source):
    """Route ordinary PRINT statements to COM1 for regression cases."""
    lines = source.splitlines()
    if not lines:
        return source
    if not any('OPEN "COM1:"' in line.upper() for line in lines):
        numbered = [int(line.split(None, 1)[0]) for line in lines if line.split() and line.split(None, 1)[0].isdigit()]
        if not numbered:
            raise ValueError("expected numbered BASIC source")
        first_no = min(numbered)
        if first_no == 0:
            raise ValueError("cannot prepend serial OPEN before line 0")
        lines.insert(0, '%d OPEN "COM1:" AS #1' % (first_no - 1))
    out_lines = []
    for line in lines:
        out, i, quoted = [], 0, False
        upper = line.upper()
        while i < len(line):
            ch = line[i]
            if ch == '"':
                quoted = not quoted
                out.append(ch); i += 1; continue
            if not quoted:
                if ch == "'":
                    out.append(line[i:]); break
                if upper.startswith("REM", i) and (i + 3 == len(line) or not (line[i + 3].isalnum() or line[i + 3] in "$.")):
                    out.append(line[i:]); break
                if upper.startswith("DATA", i) and (i + 4 == len(line) or not (line[i + 4].isalnum() or line[i + 4] in "$.")):
                    out.append(line[i:]); break
                if upper.startswith("PRINT", i) and (i + 5 == len(line) or not (line[i + 5].isalnum() or line[i + 5] in "$.")):
                    out.append("PRINT")
                    i += 5
                    j = i
                    while j < len(line) and line[j].isspace(): j += 1
                    if j >= len(line) or line[j] != '#': out.append(" #1,")
                    continue
                if ch == '?':
                    out.append("PRINT #1,"); i += 1; continue
            out.append(ch); i += 1
        out_lines.append("".join(out))
    return "\n".join(out_lines)


def run_program(banks, source, execute=True, timeout_slices=500, serial_in=None):
    machine = Machine(banks, frame_cas2(source))
    if serial_in:
        machine.serial_rx = bytearray(serial_in)
    machine.start()
    type_line(machine, "0\r")
    type_line(machine, 'LOAD "CAS2:TEST"%s\r' % (",R" if execute else ""))
    for _ in range(timeout_slices):
        machine.run_slice(120000)
    return machine


def type_line(machine, line):
    for ch in line:
        codes = key_bytes(ch)
        if not codes:
            raise ValueError("unsupported keyboard character %r" % ch)
        for code in codes:
            machine.kbd_rx.append(code)
            machine.inject_irq1()
            machine.run_slice(120000)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="numbered BASIC source file")
    ap.add_argument("--expect", required=True, help="expected serial text file")
    ap.add_argument("--output", required=True, help="captured serial text output")
    ap.add_argument("--banks", default=os.path.join(ROOT, "dist", "banks"))
    args = ap.parse_args()
    with open(args.source, encoding="latin-1") as f:
        source = f.read()
    with open(args.expect, encoding="utf-8", newline="") as f:
        if args.expect.endswith(".json"):
            expected = json.load(f)["output"]
        else:
            expected = f.read()
    # The BASIC prompt is line-oriented. LOAD,R executes the virtual tape image.
    machine = run_program(load_banks(args.banks), source)
    actual = bytes(machine.serial_tx).decode("ascii", "replace")
    with open(args.output, "w", encoding="ascii", newline="") as f:
        f.write(actual)
    sys.stdout.write(actual)
    if actual != expected:
        print("serial output mismatch: expected %r, got %r" % (expected, actual), file=sys.stderr)
        print("guest screen:\n%s" % machine.screen_text(), file=sys.stderr)
        if machine.errors: print("guest exceptions: %d" % machine.errors, file=sys.stderr)
        return 1
    print("serial output matched %s" % args.expect)
    return 0


if __name__ == "__main__":
    sys.exit(main())
