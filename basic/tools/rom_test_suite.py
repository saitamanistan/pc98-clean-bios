#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run existing BASIC execution cases on the built ROM via virtual CAS2/COM1."""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from rom_serial_test import load_banks, run_program, serialise_source, type_line


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--banks", default=os.path.join(ROOT, "build", "banks"))
    ap.add_argument("--output-dir", default=os.path.join(tempfile.gettempdir(), "pc98-basic-rom-output"))
    args = ap.parse_args()
    with open(os.path.join(ROOT, "basic", "tests", "cases.json"), encoding="utf-8") as f:
        cases = json.load(f)
    banks = load_banks(args.banks)
    os.makedirs(args.output_dir, exist_ok=True)
    total = passed = 0
    for case in cases:
        if "source" not in case:
            continue
        if "run" in case:
            total += 1
            source = case["source"]
            expected = case.get("serial", case["run"])
            # Dedicated COM1 case already opens and writes to the serial file.
            if "serial" not in case and not case["name"].startswith("cls_"):
                source = serialise_source(source)
            machine = run_program(banks, source)
            actual = bytes(machine.serial_tx).decode("ascii", "replace")
            path = os.path.join(args.output_dir, case["name"] + "-run.txt")
            with open(path, "w", encoding="ascii", newline="") as f:
                f.write(actual)
            if case["name"].startswith("cls_"):
                screen = machine.screen_text()
                ok = "VISIBLE" in screen and "ERASED" not in screen
            elif expected.startswith("?"):
                ok = expected.strip() in machine.screen_text()
            else:
                ok = actual == expected
            passed += ok
            print("%s %s/run" % ("PASS" if ok else "FAIL", case["name"]))
            if not ok:
                print("  expected: %r" % expected)
                print("  serial:   %r" % actual)
                print("  screen:\n%s" % machine.screen_text())
        if "list" in case:
            total += 1
            machine = run_program(banks, case["source"], execute=False, timeout_slices=200)
            type_line(machine, "LIST\r")
            for _ in range(200):
                machine.run_slice(120000)
            screen = machine.screen_text()
            path = os.path.join(args.output_dir, case["name"] + "-list.txt")
            with open(path, "w", encoding="ascii", newline="") as f:
                f.write(screen)
            rows = [line.rstrip() for line in screen.splitlines()]
            expected_rows = [line.replace("\t", " ") for line in case["list"].splitlines()]
            found = any(rows[i:i + len(expected_rows)] == expected_rows
                        for i in range(len(rows) - len(expected_rows) + 1))
            passed += found
            print("%s %s/list" % ("PASS" if found else "FAIL", case["name"]))
            if not found:
                print("  expected rows: %r" % expected_rows)
                print("  screen:\n%s" % screen)
    print("%d/%d passed; byte captures: %s" % (passed, total, args.output_dir))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
