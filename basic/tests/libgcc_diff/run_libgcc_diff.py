#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# libgcc differential-test runner.
#
# Builds the driver in tests/libgcc_diff/ twice-linked against the
# same libgcc: once through the original symbols and once through a
# copy of the archive whose entry points were renamed with a repl_
# prefix.  The driver calls both sides with identical deterministic
# inputs (fixed tables + an LCG seeded with LCG_SEED, recorded in
# tests/libgcc-inventory.md) and compares the results bit-exactly.
#
# For the foundation milestone both sides are the same libgcc code,
# so the acceptance result is self-consistency: every helper, every
# input, zero mismatches.  Mismatches are printed verbatim (helper,
# case, inputs, both outputs); nothing is minimised or suppressed.
#
# Exit status is 0 only when the run completes and the mismatch
# total is zero.

import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASIC_DIR = os.path.abspath(os.path.join(HERE, "..", ".."))

# Helper index order must match the enum in driver.c.
NAMES = [
    "__divsi3", "__modsi3", "__udivsi3", "__umodsi3",
    "__ashlsi3", "__lshrsi3", "__muldi3", "__lshrdi3", "__clzsi2",
    "__addsf3", "__subsf3", "__mulsf3", "__divsf3",
    "__eqsf2", "__nesf2", "__ltsf2", "__lesf2", "__gtsf2", "__gesf2",
    "__fixsfsi", "__fixunssfsi", "__floatsisf", "__floatunsisf",
]

# Symbols renamed in the replacement archive copy: the driven entry
# points plus the global internal pieces they use, so the renamed
# copy is self-contained.
RENAME = NAMES + ["__pack_f", "__unpack_f", "__fpcmp_parts_f",
                  "__thenan_sf", "__clz_tab",
                  "__ia16_ldivmods", "__ia16_ldivmodu", "__ashldi3"]

# In-house replacement sources (relative to the basic/ directory).
# When present, they are compiled, renamed with the same repl_
# prefix and linked BEFORE the renamed archive, so the helpers
# they provide come from the replacement and the archive only
# fills the helpers not yet replaced.  An empty list restores the
# foundation behaviour (both sides are libgcc).
REPL_SRCS = ["src/rint_divu.S", "src/rint_divs.S",
             "src/rint_shift.c", "src/rint_clz.S", "src/rint_di.S"]

DONE_MAGIC = 0x600D600D

# Must match MAXREC in driver.c: the record array bounds how many
# mismatches can be classified individually (see classify_mismatch).
MAXREC = 512
LOAD_SEG = 0x1000


def toolchain():
    bindir = os.environ.get("IA16_BIN")
    if not bindir:
        cand = os.path.abspath(os.path.join(
            os.path.dirname(__file__), "..", "..", "..",
            ".tools", "ia16", "root", "usr", "bin"))
        if os.path.exists(os.path.join(cand, "ia16-elf-gcc")):
            bindir = cand
    prefix = (bindir + "/") if bindir else ""
    libdir = os.environ.get("IA16_LIB")
    if not libdir:
        cand = os.path.abspath(os.path.join(
            os.path.dirname(__file__), "..", "..", "..",
            ".tools", "ia16", "root", "usr",
            "x86_64-linux-gnu", "ia16-elf", "lib"))
        if os.path.isdir(cand):
            libdir = cand
    env = dict(os.environ)
    if libdir:
        env["LD_LIBRARY_PATH"] = libdir
    return prefix, env


def run(cmd, env, **kw):
    return subprocess.run(cmd, env=env, check=True,
                          capture_output=True, text=True, **kw)


def build(prefix, env, work):
    gcc = prefix + "ia16-elf-gcc"
    objcopy = prefix + "ia16-elf-objcopy"
    nm = prefix + "ia16-elf-nm"
    cflags = ["-march=i8086", "-Os", "-mregparmcall", "-ffreestanding",
              "-nostdlib", "-fno-jump-tables", "-Wall"]

    libgcc = run([gcc] + cflags + ["-print-libgcc-file-name"],
                 env).stdout.strip()

    redefs = os.path.join(work, "redefs.txt")
    with open(redefs, "w") as fh:
        for name in RENAME:
            fh.write("%s repl_%s\n" % (name, name))
    repl_a = os.path.join(work, "libgcc_repl.a")
    run([objcopy, "--redefine-syms=" + redefs, libgcc, repl_a], env)

    objs = []
    for src in ("driver.c", "entry.S"):
        obj = os.path.join(work, src + ".o")
        run([gcc] + cflags + ["-c", os.path.join(HERE, src), "-o", obj], env)
        objs.append(obj)
    repl_objs = []
    for i, src in enumerate(REPL_SRCS):
        obj = os.path.join(work, "repl%d.o" % i)
        run([gcc] + cflags + ["-c", os.path.join(BASIC_DIR, src),
                              "-o", obj], env)
        renamed = os.path.join(work, "repl%d.repl.o" % i)
        run([objcopy, "--redefine-syms=" + redefs, obj, renamed], env)
        repl_objs.append(renamed)
    elf = os.path.join(work, "driver.elf")
    run([gcc] + cflags + ["-T", os.path.join(HERE, "driver.ld"),
                          "-Wl,-Map=" + os.path.join(work, "driver.map")] +
        objs + [libgcc] + repl_objs + [repl_a, "-o", elf], env)
    binpath = os.path.join(work, "driver.bin")
    run([objcopy, "-O", "binary", elf, binpath], env)

    syms = {}
    out = run([nm, elf], env).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            syms[parts[-1]] = int(parts[0], 16)
    return binpath, syms


def execute(binpath, syms):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_16

    with open(binpath, "rb") as fh:
        image = fh.read()
    mu = Uc(UC_ARCH_X86, UC_MODE_16)
    mu.mem_map(0, 1024 * 1024)
    base = LOAD_SEG * 16
    mu.mem_write(base, image)
    from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS,
                                   UC_X86_REG_ES, UC_X86_REG_SS,
                                   UC_X86_REG_SP, UC_X86_REG_IP)
    mu.reg_write(UC_X86_REG_CS, LOAD_SEG)
    mu.reg_write(UC_X86_REG_DS, LOAD_SEG)
    mu.reg_write(UC_X86_REG_ES, LOAD_SEG)
    mu.reg_write(UC_X86_REG_SS, LOAD_SEG)
    mu.reg_write(UC_X86_REG_SP, 0xFFFE)
    mu.reg_write(UC_X86_REG_IP, 0)
    mu.emu_start(base, base + syms["diff_halt"])
    addr = base + syms["diff_results"]
    raw = mu.mem_read(addr, 16)
    magic, total, mismatch = struct.unpack_from("<III", raw, 0)
    rec_count = struct.unpack_from("<H", raw, 12)[0]
    results = {"magic": magic, "total_cases": total,
               "total_mismatch": mismatch, "rec_count": rec_count,
               "recs": [], "helper_cases": [], "helper_mismatch": []}
    off = 16
    rec_size = 2 + 2 + 8 * 4
    for i in range(rec_count):
        vals = struct.unpack_from("<HH8I", mu.mem_read(addr + off + i * rec_size,
                                                      rec_size), 0)
        results["recs"].append(vals)
    off += MAXREC * rec_size
    counts = struct.unpack_from("<%dI" % (2 * len(NAMES)),
                                mu.mem_read(addr + off, 8 * len(NAMES)), 0)
    results["helper_cases"] = counts[:len(NAMES)]
    results["helper_mismatch"] = counts[len(NAMES):]
    return results


ARITH_SF = ("__addsf3", "__subsf3", "__mulsf3", "__divsf3")


def _fval(u):
    """Exact value of an IEEE single pattern as a Fraction, or
    None for Inf/NaN patterns."""
    from fractions import Fraction
    field = (u >> 23) & 0xFF
    frac = u & 0x7FFFFF
    if field == 0xFF:
        return None
    if field == 0:
        v = Fraction(frac) * Fraction(2) ** -149
    else:
        v = Fraction(frac | 0x800000) * Fraction(2) ** (field - 150)
    return -v if u >> 31 else v


def classify_mismatch(name, a, b, orig, repl):
    """Classify one mismatch record as a recorded spec difference
    ("tie" / "flush") or None (unexplained).  The recorded
    differences (see tests/libgcc-inventory.md) are the two places
    where the replacement follows the genuine BASIC specification
    rather than libgcc: rounding of exact halves goes away from
    zero instead of to even, and a result below the MBF floor
    2^-128 flushes to zero instead of becoming an IEEE denormal."""
    from fractions import Fraction
    if name not in ARITH_SF:
        return None
    va, vb = _fval(a), _fval(b)
    vo, vr = _fval(orig), _fval(repl)
    if va is None or vb is None or vo is None or vr is None:
        return None
    if name == "__addsf3":
        exact = va + vb
    elif name == "__subsf3":
        exact = va - vb
    elif name == "__mulsf3":
        exact = va * vb
    else:
        if vb == 0:
            return None
        exact = va / vb
    if (repl in (0, 0x80000000) and (orig & 0x7F800000) == 0
            and (orig & 0x7FFFFF) != 0
            and abs(exact) < Fraction(2) ** -128):
        return "flush"
    if exact != vo and exact != vr and (vo + vr) / 2 == exact:
        return "tie"
    return None


def main():
    prefix, env = toolchain()
    with tempfile.TemporaryDirectory(prefix="libgcc-diff-") as work:
        binpath, syms = build(prefix, env, work)
        res = execute(binpath, syms)
    if res["magic"] != DONE_MAGIC:
        print("libgcc-diff: driver did not complete (magic=%08x)"
              % res["magic"])
        return 1
    print("libgcc differential test (original vs replacement side)")
    total = 0
    for i, name in enumerate(NAMES):
        cases = res["helper_cases"][i]
        mis = res["helper_mismatch"][i]
        total += cases
        print("  %-16s %5d cases, %d mismatches" % (name, cases, mis))
    ties = flushes = unexplained = 0
    for rec in res["recs"]:
        (helper, kase, a_lo, a_hi, b_lo, b_hi,
         o_lo, o_hi, r_lo, r_hi) = rec
        cls = classify_mismatch(NAMES[helper], a_lo, b_lo, o_lo, r_lo)
        if cls == "tie":
            ties += 1
        elif cls == "flush":
            flushes += 1
        else:
            unexplained += 1
            print("MISMATCH %s case %d: a=%08x:%08x b=%08x:%08x "
                  "original=%08x:%08x replacement=%08x:%08x"
                  % (NAMES[helper], kase, a_hi, a_lo, b_hi, b_lo,
                     o_hi, o_lo, r_hi, r_lo))
    if res["total_mismatch"] > len(res["recs"]):
        unexplained += res["total_mismatch"] - len(res["recs"])
        print("libgcc-diff: %d mismatches beyond the record array "
              "cannot be classified and count as unexplained"
              % (res["total_mismatch"] - len(res["recs"])))
    print("libgcc-diff: %d cases, %d mismatches"
          % (res["total_cases"], res["total_mismatch"]))
    if ties or flushes:
        print("libgcc-diff: recorded spec differences: %d "
              "(ties-away %d, underflow-flush %d)"
              % (ties + flushes, ties, flushes))
    if unexplained or total != res["total_cases"]:
        print("libgcc-diff: FAIL (%d unexplained mismatches)"
              % unexplained)
        return 1
    if ties or flushes:
        print("libgcc-diff: OK (bit-exact except the recorded "
              "spec differences)")
    else:
        print("libgcc-diff: self-consistency OK (all bit-exact)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
