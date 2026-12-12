#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Matrix test runner for pc98-clean-bios (see tests/README.md).

Cases are declared once, as data, in tests/cases.json.  Each case
names its spec sheet and, per layer, an expectation:

  pass    the case must pass
  red     the case is expected to fail; the entry carries the
          reason (the test-first flow: a case stays expected-red
          until the stage that implements it lands)
  record  the case only records values (spec: record-only)
  deferred  out of the current milestone's scope; never
          executed, never a failure (the reason names the
          stage the case belongs to)

Layers:

  basic   the in-tree BASIC harness suite (basic/tools/harness.py,
          Unicorn CPU core; run through basic/'s own make target)
  core    the BIOS bare CPU-core harness (tests/harness/,
          Unicorn Engine, stubbed port I/O)
  fork-free   the qemu-pc98 fork with its bundled free BIOS (E3)
  fork-new    the qemu-pc98 fork with this repo's bank set (E4)
  oracle  QEMU with a genuine ROM (E2); milestone runs only,
          never part of the default run (--oracle). NP21Kai (E1)
          is documented but is not launched by this runner.

A layer whose environment is missing (no fork binary, no genuine
ROM set, no Unicorn binding) is SKIPPED, never failed.  A result
that differs from the declared expectation - an unexpected red,
or a case declared red that starts passing - fails the run: the
registry is the record, and it is updated deliberately, in the
same commit that changes the behaviour.

Exit status is 0 iff every executed case matched its expectation.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CASES_FILE = os.path.join(ROOT, "tests", "cases.json")
LAYERS = ["basic", "core", "fork-free", "fork-new", "oracle"]
LAYER_LABELS = {
    "basic": "Unicorn BASIC",
    "core": "Unicorn BIOS",
    "fork-free": "QEMU free BIOS",
    "fork-new": "QEMU project ROM",
    "oracle": "QEMU genuine ROM",
}


def find_unicorn_python():
    candidates = []
    if os.environ.get("MB_PYTHON"):
        candidates.append(os.environ["MB_PYTHON"])
    candidates += [sys.executable, "python3"]
    for cand in candidates:
        try:
            out = subprocess.run([cand, "-c", "import unicorn"],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            if out.returncode == 0:
                return cand
        except OSError:
            continue
    return None


def run_basic_layer():
    """Return (status, detail, categories): status in pass/fail/skip."""
    proc = subprocess.run(["make", "-C", os.path.join(ROOT, "bios", "basic"),
                           "test"], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    summary = None
    for line in reversed(lines):
        summary = re.fullmatch(r"(PASS|FAIL) \((\d+)/(\d+) failed\)", line)
        if summary:
            break
    detail = ("%s(%s/%s)" % summary.groups() if summary else
              (lines[-1] if lines else "(no output)"))
    categories = parse_basic_categories(proc.stdout)
    if proc.returncode == 0:
        return "pass", detail, categories
    if "No such file or directory" in proc.stdout and "python" in proc.stdout:
        return "skip", "BASIC harness interpreter not installed", categories
    return "fail", detail, categories


def parse_basic_categories(output):
    """Count CPU-mock and full BIOS-ROM cases under category headings."""
    categories = {}
    current = None
    phase = "BASIC CPU"
    for line in output.splitlines():
        if "tools/rom_test_suite.py" in line:
            phase = "BASIC + BIOS ROM"
            current = None
            continue
        heading = re.fullmatch(r"\[([^]]+)\]", line.strip())
        if heading:
            current = "%s / %s" % (phase, heading.group(1))
            categories.setdefault(current, [0, 0])
            continue
        if current is None:
            continue
        result = re.match(r"^(PASS|FAIL) \S+/(?:cold|run|list|serial)$",
                          line.strip())
        if result:
            categories[current][1] += 1
            categories[current][0] += result.group(1) == "PASS"
    return {name: tuple(counts) for name, counts in categories.items()}


def run_core_layer(case_ids, python, jobs=0):
    harness = os.path.join(ROOT, "unicorn-harness", "bios", "bios_harness.py")
    cmd = [python, harness, "--cases", ",".join(case_ids)]
    if jobs:
        cmd += ["--jobs", str(jobs)]
    proc = subprocess.run(cmd,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True)
    results = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            rec = json.loads(line)
            results[rec["case"]] = (rec["status"], rec["detail"])
    for cid in case_ids:
        if cid not in results:
            results[cid] = ("fail", "harness produced no result "
                            "(exit %d)" % proc.returncode)
    return results


def run_fork_layer(env, case_ids):
    script = os.path.join(ROOT, "tests", "mb", "run_mb.py")
    proc = subprocess.run([sys.executable, script, "--env", env,
                           "--cases", ",".join(case_ids), "--json"],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True)
    results = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            rec = json.loads(line)
            results[rec["case"]] = (rec["status"], rec["detail"])
    for cid in case_ids:
        if cid not in results:
            results[cid] = ("fail", "fork runner produced no result "
                            "(exit %d)" % proc.returncode)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oracle", action="store_true",
                    help="also run the oracle layer (milestone runs)")
    ap.add_argument("--layers", default=None,
                    help="comma-separated subset of layers")
    ap.add_argument("-j", "--jobs", type=int, default=0,
                    help="parallel worker count for harness layers (0 = auto, 1 = serial)")
    args = ap.parse_args()

    with open(CASES_FILE) as fh:
        registry = json.load(fh)
    cases = registry["cases"]

    active = [l for l in LAYERS if args.layers is None
              or l in args.layers.split(",")]
    if not args.oracle and "oracle" in active:
        active.remove("oracle")

    # ---- environment availability -------------------------------------
    unicorn_python = find_unicorn_python()
    fork_ok = bool(os.environ.get("PC98_QEMU"))
    bundle_ok = bool(os.environ.get("PC98_FORK_BUNDLE"))
    genuine_ok = bool(os.environ.get("PC98_GENUINE_DIR"))
    banks_dir = os.path.join(ROOT, "build", "banks")
    banks_present = all(os.path.exists(os.path.join(
        banks_dir, "pc98bank%d.bin" % b)) for b in range(8))

    layer_skip = {}
    if "core" in active and unicorn_python is None:
        layer_skip["core"] = "no Python with the Unicorn binding found"
    if "fork-free" in active and not (fork_ok and bundle_ok):
        layer_skip["fork-free"] = "PC98_QEMU / PC98_FORK_BUNDLE not set"
    if "fork-new" in active and not fork_ok:
        layer_skip["fork-new"] = "PC98_QEMU not set"
    if "oracle" in active and not (fork_ok and genuine_ok):
        layer_skip["oracle"] = "PC98_QEMU / PC98_GENUINE_DIR not set"

    # ---- execute per layer --------------------------------------------
    actual = {}  # (case_id, layer) -> (status, detail)
    basic_categories = {}

    def wanted(layer):
        # Deferred cases are out of the milestone's scope:
        # they are never executed (the matrix labels them
        # "deferred" without consulting a result).
        return [c["id"] for c in cases
                if c.get("layers", {}).get(layer, {}).get("expect")
                in ("pass", "red", "record")]

    def _run_basic(ids):
        t0 = time.monotonic()
        print("[basic] running...", file=sys.stderr, flush=True)
        res = run_basic_layer()
        print("[basic] done in %.1fs" % (time.monotonic() - t0),
              file=sys.stderr, flush=True)
        return ids, res

    def _run_core(ids):
        t0 = time.monotonic()
        workers = args.jobs if args.jobs > 0 else (os.cpu_count() or 1)
        print("[core] running %d cases (%d workers)..."
              % (len(ids), min(workers, len(ids))),
              file=sys.stderr, flush=True)
        res = run_core_layer(ids, unicorn_python, jobs=args.jobs)
        print("[core] done in %.1fs" % (time.monotonic() - t0),
              file=sys.stderr, flush=True)
        return res

    basic_ids = wanted("basic") if "basic" in active else []
    core_ids = (wanted("core")
                if "core" in active and "core" not in layer_skip else [])

    if basic_ids and core_ids and args.jobs != 1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_basic = pool.submit(_run_basic, basic_ids)
            f_core = pool.submit(_run_core, core_ids)
            _, (status, detail, basic_categories) = f_basic.result()
            for cid in basic_ids:
                actual[(cid, "basic")] = (status, detail)
            actual.update({(cid, "core"): res for cid, res in
                           f_core.result().items()})
    else:
        if basic_ids:
            _, (status, detail, basic_categories) = _run_basic(basic_ids)
            for cid in basic_ids:
                actual[(cid, "basic")] = (status, detail)
        if core_ids:
            actual.update({(cid, "core"): res for cid, res in
                           _run_core(core_ids).items()})
    if "fork-free" in active and "fork-free" not in layer_skip:
        ids = wanted("fork-free")
        if ids:
            actual.update({(cid, "fork-free"): res for cid, res in
                           run_fork_layer("e3", ids).items()})
    if "fork-new" in active and "fork-new" not in layer_skip:
        ids = wanted("fork-new")
        if ids:
            if banks_present:
                res = run_fork_layer("e4", ids)
            else:
                res = {cid: ("fail", "bank image not built "
                             "(dist/banks missing)") for cid in ids}
            actual.update({(cid, "fork-new"): res[cid] for cid in ids})
    if "oracle" in active and "oracle" not in layer_skip:
        ids = wanted("oracle")
        mb_ids = [cid for cid in ids if cid.startswith("MB-")]
        if mb_ids:
            res = run_fork_layer("e2", mb_ids)
            actual.update({(cid, "oracle"): res[cid] for cid in mb_ids})

    # ---- matrix ---------------------------------------------------------
    print("case x test-system matrix (expectation vs actual)")
    case_labels = {
        case["id"]: "%s: %s" % (case["id"], case.get("title", case["id"]))
        for case in cases
    }
    case_width = max(18, max(map(len, case_labels.values())))
    widths = {layer: max(14, len(LAYER_LABELS[layer]) + 2) for layer in active}
    if "basic" in widths and basic_categories:
        # Category summaries are longer than the BASIC column heading.
        # Keep them from running into the next layer's column.
        widths["basic"] = max(
            widths["basic"],
            max(len("%s (%d/%d failed)" % (
                "FAIL", total - passed, total)) + 2
                for passed, total in basic_categories.values()),
        )
    print("test".ljust(case_width) + "".join(
        LAYER_LABELS[layer].ljust(widths[layer]) for layer in active))
    failures = 0
    for case in cases:
        if case["id"] == "BASIC" and basic_categories:
            for group, (passed, total) in basic_categories.items():
                failed = total - passed
                label = "%s (%d/%d failed)" % (
                    "PASS" if failed == 0 else "FAIL", failed, total)
                if failed:
                    failures += 1
                row = ("  " + group).ljust(case_width)
                for layer in active:
                    row += (label if layer == "basic" else "-").ljust(
                        widths[layer])
                print(row)
            continue
        row = case_labels[case["id"]].ljust(case_width)
        for layer in active:
            exp = case.get("layers", {}).get(layer)
            if exp is None:
                row += "-".ljust(widths[layer])
                continue
            if layer in layer_skip:
                row += "SKIP".ljust(widths[layer])
                continue
            status, detail = actual.get((case["id"], layer),
                                        ("fail", "not executed"))
            want = exp["expect"]
            if want == "deferred":
                row += "deferred".ljust(widths[layer])
                continue
            if want == "pass":
                ok = status == "pass"
            elif want == "red":
                ok = status == "fail"
            elif want == "record":
                ok = status in ("record", "pass")
            else:
                ok = False
            if layer == "basic" and status == "skip":
                row += "%-12s" % "SKIP"
                continue
            if ok:
                label = {"pass": "pass", "red": "red*", "record": "record"}[want] \
                    if status != "skip" else "SKIP"
                if want == "red":
                    label = "red*"
                elif want == "record":
                    label = "record"
                else:
                    label = "pass"
            else:
                label = "FAIL"
                failures += 1
                if layer == "basic" and status == "fail":
                    label = detail
                print("  !! %s on %s: expected %s, got %s - %s"
                      % (case["id"], layer, want, status, detail))
            row += label.ljust(widths[layer])
        print(row)
    print("red* = expected-red (reason in tests/cases.json); "
          "SKIP = environment not available; "
          "deferred = out of this milestone's scope")
    if failures:
        print("RESULT: %d unexpected result(s)" % failures)
        return 1
    print("RESULT: all executed cases matched their expectations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
