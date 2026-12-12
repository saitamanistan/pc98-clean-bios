#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run existing BASIC execution cases on the built ROM via virtual CAS2/COM1."""
import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "bios", "basic", "tools"))
from case_loader import load_cases
from rom_serial_test import load_banks, run_program, serialise_source, type_line


def check_vram(case, machine):
    """Assert a case's "vram" expectations on the packaged
    ROM leg: text_words are [cell-in-row, word] pairs that
    some row of the machine's text RAM must carry (the REPL
    banner occupies the rows above the program's output);
    gfx_set / gfx_clear are [x, y] pixels that must be
    plotted / untouched in the graphics planes."""
    spec = case["vram"]
    problems = []
    words = spec.get("text_words", [])
    if words:
        region = machine.text_region()
        found = False
        for row in range(25):
            base = row * 80
            if all(region[(base + cell) * 2] |
                   (region[(base + cell) * 2 + 1] << 8) == word
                   for cell, word in words):
                found = True
                break
        if not found:
            problems.append("text words %s not found at a row start"
                            % (words,))
    planes = [machine.plane(i) for i in range(3)]

    def pixel(x, y):
        off = y * 80 + (x >> 3)
        mask = 0x80 >> (x & 7)
        return any(planes[p][off] & mask for p in range(3))

    for x, y in spec.get("gfx_set", []):
        if not pixel(x, y):
            problems.append("gfx pixel (%d,%d) not plotted" % (x, y))
    for x, y in spec.get("gfx_clear", []):
        if pixel(x, y):
            problems.append("gfx pixel (%d,%d) plotted, want clear"
                            % (x, y))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--banks", default=os.path.join(ROOT, "dist", "banks"))
    ap.add_argument("--output-dir", default=os.path.join(tempfile.gettempdir(), "pc98-basic-rom-output"))
    args = ap.parse_args()
    cases = load_cases(os.path.join(ROOT, "bios", "basic", "tests", "cases"))
    banks = load_banks(args.banks)
    os.makedirs(args.output_dir, exist_ok=True)
    total = passed = skipped = 0
    active_category = None
    for case in cases:
        if "source" not in case:
            continue
        # Function-contract cases are injected directly into the CPU harness;
        # keep them out of the slower full-ROM/CAS2 regression pass.
        if case.get("memory_only"):
            continue
        category = case.get("category", "other")
        if category != active_category:
            active_category = category
            print("\n[%s]" % category.replace("-", " ").title())
        if case.get("deferred") or case.get("skip"):
            skipped += 1
            reason = case.get("deferred_reason", "deferred")
            print("SKIP %s (%s)" % (case["name"], reason))
            continue
        if "vram" in case:
            total += 1
            machine = run_program(banks, case["source"])
            problems = check_vram(case, machine)
            ok = not problems
            passed += ok
            print("%s %s/run" % ("PASS" if ok else "FAIL", case["name"]))
            for p in problems:
                print("  " + p)
            continue
        if "run" in case:
            total += 1
            source = case["source"]
            expected = case.get("rom_run", case.get("serial", case["run"]))
            # Dedicated COM1 case already opens and writes to the serial file.
            if "serial" not in case and not case["name"].startswith("cls_"):
                source = serialise_source(source)
            serial_in = case["serial_in"].encode("latin-1") if "serial_in" in case else None
            machine = run_program(banks, source, serial_in=serial_in)
            actual = bytes(machine.serial_tx).decode("ascii", "replace")
            if "serial" not in case and not case["name"].startswith("cls_"):
                actual = actual.replace("\r\n", "\n")
            path = os.path.join(args.output_dir, case["name"] + "-run.txt")
            with open(path, "w", encoding="ascii", newline="") as f:
                f.write(actual)
            screen = machine.screen_text()
            expected_ports = [tuple(pair) for pair in case.get("port_expect", [])]
            ports_ok = all(pair in machine.port_log for pair in expected_ports)
            if case["name"].startswith("cls_"):
                ok = "VISIBLE" in screen and "ERASED" not in screen
            elif "rom_screen_contains" in case:
                ok = case["rom_screen_contains"] in screen and actual == case.get("rom_run", "")
            elif expected.startswith("?"):
                ok = expected.strip() in screen
            else:
                ok = actual == expected
            ok = ok and ports_ok
            passed += ok
            print("%s %s/run" % ("PASS" if ok else "FAIL", case["name"]))
            if not ok:
                print("  expected: %r" % expected)
                print("  serial:   %r" % actual)
                if "rom_screen_contains" in case:
                    print("  expected screen text: %r" % case["rom_screen_contains"])
                if not ports_ok:
                    print("  missing port writes: %r" %
                          [pair for pair in expected_ports
                           if pair not in machine.port_log])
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
    failed = total - passed
    if skipped:
        print("%s (%d/%d failed, %d skipped); byte captures: %s"
              % ("FAIL" if failed else "PASS", failed, total, skipped, args.output_dir))
    else:
        print("%s (%d/%d failed); byte captures: %s"
              % ("FAIL" if failed else "PASS", failed, total, args.output_dir))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
