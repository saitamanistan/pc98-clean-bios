#!/usr/bin/env python3
"""Deterministic BASIC execution speed benchmark (x86 instruction count)."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "unicorn-harness" / "basic"))

import harness  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402

BENCHMARKS = [
    (
        "int_for",
        "10 FOR I%=1 TO 200:S%=S%+I%:NEXT I%:PRINT S%\rRUN\r",
        b" 20100 \nOk\n",
    ),
    (
        "goto_loop",
        "10 I%=0\r20 I%=I%+1\r30 IF I%<200 THEN 20\r40 PRINT I%\rRUN\r",
        b" 200 \nOk\n",
    ),
    (
        "float_for",
        "10 FOR I=1 TO 200:S=S+I:NEXT I:PRINT S\rRUN\r",
        b" 20100 \nOk\n",
    ),
    (
        "str_chr",
        "10 FOR I%=1 TO 100:A$=CHR$(65+(I% MOD 26)):NEXT I%:PRINT LEN(A$)\rRUN\r",
        b" 1 \nOk\n",
    ),
]

BENCH_DOC = ROOT / "docs" / "BENCHMARKS.md"
BENCH_JSON = ROOT / "dist" / "basic_bench.json"


def measure_one(bank_bytes: bytes, syms: dict, keys: str, expected: bytes) -> tuple[int, float]:
    count = [0]
    active = [False]
    orig_emu = harness.Uc.emu_start

    def counted_emu(self, *args, **kwargs):
        def _code_hook(_uc, _addr, _size, _data):
            if active[0]:
                count[0] += 1

        def _out_hook(uc, _access, _addr, _size, value, _data):
            if value >= 4:
                buf = bytes(uc.mem_read(harness.OUT_BUF, value))
                if not active[0] and b"RUN\n" in buf:
                    active[0] = True
                if active[0] and expected in buf:
                    uc.emu_stop()

        h1 = self.hook_add(UC_HOOK_CODE, _code_hook)
        h2 = self.hook_add(UC_HOOK_MEM_WRITE, _out_hook, begin=harness.OUT_LEN, end=harness.OUT_LEN + 1)
        try:
            return orig_emu(self, *args, **kwargs)
        finally:
            self.hook_del(h1)
            self.hook_del(h2)

    harness.Uc.emu_start = counted_emu
    t0 = time.monotonic()
    try:
        cfg = {
            "entry": 0,
            "seg0": {"0500": 0, "0501": 4},
            "keys": "\r" + keys,
        }
        _, out = harness.run_cold(bank_bytes, syms, cfg)
    finally:
        harness.Uc.emu_start = orig_emu
    dt_ms = (time.monotonic() - t0) * 1000.0
    if expected not in out:
        raise RuntimeError(f"Benchmark output mismatch: expected {expected!r}, got {bytes(out)!r}")
    return count[0], dt_ms


def load_last_recorded_total() -> int | None:
    if not BENCH_DOC.is_file():
        return None
    last = None
    for line in BENCH_DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("| ---") or line.startswith("| Date"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) >= 8:
            val = re.sub(r"[^0-9]", "", cols[7])
            if val:
                last = int(val)
    return last


def git_info() -> tuple[str, str]:
    version_file = ROOT / "VERSION"
    ver = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else "unknown"
    try:
        rev = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True
        ).strip()
    except Exception:
        rev = "unknown"
    return ver, rev


def record_markdown(ver: str, rev: str, results: dict[str, int], total: int) -> None:
    today = datetime.date.today().isoformat()
    prev = load_last_recorded_total()
    delta = f"{((total - prev) / prev) * 100:+.2f}%" if prev else "baseline"
    header = (
        "# BASIC Execution Benchmarks\n\n"
        "Deterministic x86 instruction counts measured by `bios/basic/tools/bench_basic.py` "
        "under Unicorn (`basic_harness.bin`). Lower is faster.\n\n"
        "| Date | Version | Commit | `int_for` | `goto_loop` | `float_for` | `str_chr` | Total insns | vs prev |\n"
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |\n"
    )
    row = (
        f"| {today} | {ver} | `{rev}` | "
        f"{results['int_for']:,} | {results['goto_loop']:,} | "
        f"{results['float_for']:,} | {results['str_chr']:,} | "
        f"{total:,} | {delta} |\n"
    )
    if BENCH_DOC.is_file():
        text = BENCH_DOC.read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        BENCH_DOC.write_text(text + row, encoding="utf-8", newline="\n")
    else:
        BENCH_DOC.parent.mkdir(parents=True, exist_ok=True)
        BENCH_DOC.write_text(header + row, encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true", help="Append result to docs/BENCHMARKS.md")
    ap.add_argument("--brief", action="store_true", help="Print single-line summary for build output")
    args = ap.parse_args()

    bank_path = Path(harness.BANK)
    if not bank_path.is_file():
        print(f"bench_basic: missing {bank_path}, skipping", file=sys.stderr)
        return 0

    bank_bytes = bank_path.read_bytes()
    syms = harness.symbols()
    results: dict[str, int] = {}
    total = 0
    total_ms = 0.0
    for name, keys, expected in BENCHMARKS:
        insns, ms = measure_one(bank_bytes, syms, keys, expected)
        results[name] = insns
        total += insns
        total_ms += ms

    prev = load_last_recorded_total()
    delta_str = f" (vs recorded: {((total - prev) / prev) * 100:+.2f}%)" if prev else ""

    ver, rev = git_info()
    BENCH_JSON.parent.mkdir(parents=True, exist_ok=True)
    BENCH_JSON.write_text(
        json.dumps(
            {
                "version": ver,
                "commit": rev,
                "results": results,
                "total_insns": total,
                "wall_ms": round(total_ms, 1),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if args.brief:
        parts = " ".join(f"{k}={v:,}" for k, v in results.items())
        print(f"BASIC bench: {parts} total={total:,} insns ({total_ms:.0f}ms){delta_str}", flush=True)
    else:
        for k, v in results.items():
            print(f"  {k:<12s}: {v:>10,d} insns")
        print(f"  {'total':<12s}: {total:>10,d} insns ({total_ms:.0f} ms){delta_str}")

    if args.record:
        record_markdown(ver, rev, results, total)
        print(f"Recorded benchmark in {BENCH_DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
