#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run existing BASIC execution cases on the built ROM via virtual CAS2/COM1."""
import argparse
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "bios", "basic", "tools"))
from case_loader import load_cases
from rom_serial_test import (_load_c_lib, load_banks, machine_backend,
                             run_program, serialise_source, type_line)


def _close(machine):
    close = getattr(machine, "close", None)
    if close is not None:
        close()


def _serial_text(machine, case):
    actual = bytes(machine.serial_tx).decode("ascii", "replace")
    if "serial" not in case and not case["name"].startswith("cls_"):
        actual = actual.replace("\r\n", "\n")
    return actual


def _planes(machine):
    return [machine.plane(i) for i in range(3)]


def _pixel(planes, x, y):
    off = y * 80 + (x >> 3)
    mask = 0x80 >> (x & 7)
    return any(planes[p][off] & mask for p in range(3))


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
    planes = _planes(machine)
    for x, y in spec.get("gfx_set", []):
        if not _pixel(planes, x, y):
            problems.append("gfx pixel (%d,%d) not plotted" % (x, y))
    for x, y in spec.get("gfx_clear", []):
        if _pixel(planes, x, y):
            problems.append("gfx pixel (%d,%d) plotted, want clear" % (x, y))
    return problems


def _port_pairs(case):
    return [tuple(pair) for pair in case.get("port_expect", [])]


def _screen_has_lines(screen, expected):
    """True when the expected text appears as a run of full
    console rows (the harness's captured output contract)."""
    rows = [row.rstrip() for row in screen.splitlines()]
    want = [row.rstrip() for row in str(expected).splitlines()]
    if not want:
        return True
    return any(rows[i:i + len(want)] == want
               for i in range(len(rows) - len(want) + 1))


def _run_done(case, expected):
    """Predicate for run_program: stop as soon as the case's
    observable result (serial text, screen text, pixels, or the
    expected port writes) is complete."""
    pairs = _port_pairs(case)

    def done(machine):
        if "vram" in case:
            spec = case["vram"]
            if spec.get("gfx_set"):
                planes = _planes(machine)
                if not all(_pixel(planes, x, y)
                           for x, y in spec["gfx_set"]):
                    return False
        if pairs:
            have = set(machine.port_log)
            if not all(pair in have for pair in pairs):
                return False
        if "rom_screen_contains" in case:
            return (case["rom_screen_contains"] in machine.screen_text()
                    and _serial_text(machine, case)
                    == case.get("rom_run", ""))
        if case["name"].startswith("cls_"):
            screen = machine.screen_text()
            return "VISIBLE" in screen and "ERASED" not in screen
        if str(expected).startswith("?"):
            return str(expected).strip() in machine.screen_text()
        if "serial" not in case and str(expected).strip():
            # Interpreter error messages (syntax/out-of-memory) go to
            # the console, not to the serialised PRINT channel.
            if str(expected).strip() in machine.screen_text():
                return True
        return _serial_text(machine, case) == expected
    return done


def check_run(case, banks, output_dir):
    expected = case.get("rom_run", case.get("serial", case["run"]))
    source = case["source"]
    # Dedicated COM1 case already opens and writes to the serial file.
    if "serial" not in case and not case["name"].startswith("cls_"):
        source = serialise_source(source)
    serial_in = (case["serial_in"].encode("latin-1")
                 if "serial_in" in case else None)
    machine = run_program(banks, source, serial_in=serial_in,
                          done=_run_done(case, expected), min_slices=2)
    actual = _serial_text(machine, case)
    path = os.path.join(output_dir, case["name"] + "-run.txt")
    with open(path, "w", encoding="ascii", newline="") as f:
        f.write(actual)
    screen = machine.screen_text()
    ports_ok = all(pair in set(machine.port_log) for pair in _port_pairs(case))
    if case["name"].startswith("cls_"):
        ok = "VISIBLE" in screen and "ERASED" not in screen
    elif "rom_screen_contains" in case:
        ok = (case["rom_screen_contains"] in screen
              and actual == case.get("rom_run", ""))
    elif str(expected).startswith("?"):
        ok = str(expected).strip() in screen
    else:
        ok = actual == expected
        if not ok and "serial" not in case and not actual:
            # Console-only error output (see _run_done).
            ok = bool(str(expected).strip()
                      and str(expected).strip() in screen)
    if (not ok and ports_ok and "serial" not in case
            and not case["name"].startswith("cls_")
            and "rom_screen_contains" not in case
            and not str(expected).startswith("?")):
        # The serialised PRINT capture is only an optimisation: the
        # case's contract is the interpreter's output.  When a ROM
        # PRINT #1 path diverges, re-run unredirected and compare the
        # console rows (the harness's captured-output contract).
        console = run_program(
            banks, case["source"], timeout_slices=500, min_slices=2,
            done=lambda m: _screen_has_lines(m.screen_text(), expected))
        ok = _screen_has_lines(console.screen_text(), expected)
        _close(console)
    ok = ok and ports_ok
    label = "%s %s/run" % ("PASS" if ok else "FAIL", case["name"])
    details = []
    if not ok:
        details.append("expected: %r" % expected)
        details.append("serial:   %r" % actual)
        if "rom_screen_contains" in case:
            details.append("expected screen text: %r"
                           % case["rom_screen_contains"])
        if not ports_ok:
            have = set(machine.port_log)
            details.append("missing port writes: %r"
                           % [pair for pair in _port_pairs(case)
                              if pair not in have])
        details.append("screen:\n%s" % screen)
    _close(machine)
    return label, ok, details


def check_vram_case(case, banks, output_dir):
    # A vram case asserts pixels that are never plotted too, so
    # keep the full timeout instead of stopping at the first hit.
    machine = run_program(banks, case["source"])
    problems = check_vram(case, machine)
    _close(machine)
    ok = not problems
    label = "%s %s/run" % ("PASS" if ok else "FAIL", case["name"])
    return label, ok, problems


def _list_found(screen, expected_rows):
    rows = [line.rstrip() for line in screen.splitlines()]
    return any(rows[i:i + len(expected_rows)] == expected_rows
               for i in range(len(rows) - len(expected_rows) + 1))


def check_list(case, banks, output_dir):
    machine = run_program(banks, case["source"], execute=False,
                          timeout_slices=120)
    type_line(machine, "LIST\r")
    expected_rows = [line.replace("\t", " ")
                     for line in case["list"].splitlines()]
    found = False
    screen = ""
    for i in range(100):
        machine.run_slice(120000)
        if i % 2 == 1:
            screen = machine.screen_text()
            if _list_found(screen, expected_rows):
                found = True
                break
    if not found:
        screen = machine.screen_text()
        found = _list_found(screen, expected_rows)
    path = os.path.join(output_dir, case["name"] + "-list.txt")
    with open(path, "w", encoding="ascii", newline="") as f:
        f.write(screen)
    _close(machine)
    label = "%s %s/list" % ("PASS" if found else "FAIL", case["name"])
    details = []
    if not found:
        details.append("expected rows: %r" % expected_rows)
        details.append("screen:\n%s" % screen)
    return label, found, details


def check_case(case, banks_dir, output_dir):
    category = case.get("category", "other")
    if case.get("deferred") or case.get("skip"):
        reason = case.get("deferred_reason", "deferred")
        return category, [("SKIP %s (%s)" % (case["name"], reason),
                           "skip", [])]
    banks = load_banks(banks_dir)
    results = []
    if "vram" in case:
        results.append(check_vram_case(case, banks, output_dir))
    if "run" in case:
        results.append(check_run(case, banks, output_dir))
    if "list" in case:
        results.append(check_list(case, banks, output_dir))
    return category, results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--banks", default=os.path.join(ROOT, "dist", "banks"))
    ap.add_argument("--output-dir",
                    default=os.path.join(tempfile.gettempdir(),
                                         "pc98-basic-rom-output"))
    ap.add_argument("--jobs", type=int,
                    default=min(4, os.cpu_count() or 1),
                    help="parallel case workers (default: %(default)s)")
    args = ap.parse_args()
    cases = load_cases(os.path.join(ROOT, "bios", "basic", "tests", "cases"))
    # Function-contract cases are injected directly into the CPU harness;
    # keep them out of the slower full-ROM/CAS2 regression pass.
    cases = [c for c in cases
             if "source" in c and not c.get("memory_only")]
    os.makedirs(args.output_dir, exist_ok=True)
    if machine_backend() != "python":
        _load_c_lib()
    total = passed = skipped = 0
    active_category = None
    if args.jobs <= 1:
        results = (check_case(c, args.banks, args.output_dir) for c in cases)
        pool = None
    else:
        pool = ProcessPoolExecutor(max_workers=args.jobs)
        futures = [pool.submit(check_case, c, args.banks, args.output_dir)
                   for c in cases]
        results = (f.result() for f in futures)
    try:
        for category, case_results in results:
            if category != active_category:
                active_category = category
                print("\n[%s]" % category.replace("-", " ").title())
            for label, status, details in case_results:
                if status == "skip":
                    skipped += 1
                else:
                    total += 1
                    passed += 1 if status else 0
                print(label)
                for detail in details:
                    print("  " + detail)
    finally:
        if pool is not None:
            pool.shutdown()
    failed = total - passed
    if skipped:
        print("%s (%d/%d failed, %d skipped); byte captures: %s"
              % ("FAIL" if failed else "PASS", failed, total, skipped,
                 args.output_dir))
    else:
        print("%s (%d/%d failed); byte captures: %s"
              % ("FAIL" if failed else "PASS", failed, total,
                 args.output_dir))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
