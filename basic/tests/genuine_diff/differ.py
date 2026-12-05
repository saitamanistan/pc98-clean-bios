#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Differential driver for the BASIC genuine-ROM rig.

Runs every corpus listing (basic/tests/genuine_diff/corpus/**/*.bas)
under both the in-tree interpreter (basic/tools/run_basic.py, the
batch runner) and the genuine N88-BASIC(86) (genuine_run.py),
normalises the two outputs (CRLF ->
LF, trailing spaces stripped per line, empty edge lines dropped --
leading spaces in numeric output are real signal and are kept) and
reports MATCH / MISMATCH per program, with both outputs verbatim on
a mismatch.

Mismatches are FINDINGS for the UNVERIFIED backlog, not failures:
the exit status is 0 unless the rig itself cannot run.  If the
genuine ROM images are not placed in basic/tests/genuine-roms/,
the genuine leg is skipped with a clear message and the exit
status is still 0.

Usage: differ.py [name-filter ...]   (substring match on the
corpus-relative program name; no filter = the whole corpus)
"""

import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(_HERE, "corpus")
ROM_DIR = os.path.abspath(os.path.join(_HERE, "..", "genuine-roms"))
_BASIC = os.path.abspath(os.path.join(_HERE, "..", ".."))
RUN_BASIC = os.path.join(_BASIC, "tools", "run_basic.py")
PY = sys.executable


def normalise(text):
    lines = [ln.rstrip()
             for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def run_leg(script, listing):
    proc = subprocess.run([PY, os.path.join(_HERE, script), listing],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def run_intree(listing):
    """The in-tree leg is basic/tools/run_basic.py: it tokenizes
    the listing and runs it in the Unicorn harness, printing the
    program output to stdout.  It reads stdin for INPUT channels,
    so stdin is /dev/null (the corpus has no INPUT)."""
    proc = subprocess.run([PY, RUN_BASIC, listing],
                          capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, cwd=_BASIC)
    return proc.returncode, proc.stdout, proc.stderr


def corpus_files(filters):
    found = []
    for root, _dirs, files in os.walk(CORPUS):
        for name in sorted(files):
            if name.endswith(".bas"):
                path = os.path.join(root, name)
                rel = os.path.relpath(path, CORPUS)
                if filters and not any(f in rel for f in filters):
                    continue
                found.append((rel, path))
    return sorted(found)


def main(argv):
    rom_ok = (os.path.exists(os.path.join(ROM_DIR, "bios.rom"))
              and os.path.exists(os.path.join(ROM_DIR, "itf.rom")))
    if not rom_ok:
        print("differ: no genuine ROM placed in %s -- genuine leg "
              "skipped" % ROM_DIR)
        print("differ: place bios.rom (98304 bytes) and itf.rom "
              "(32768 bytes) there; see that directory's README.md")
        return 0
    if os.environ.get("GENUINE_RUN_C") == "1":
        print("differ: genuine leg via the C runner "
              "(GENUINE_RUN_C=1)")
    programs = corpus_files(argv)
    if not programs:
        print("differ: no corpus programs matched")
        return 0
    matched = mismatched = errored = 0
    for rel, path in programs:
        rc_i, out_i, err_i = run_intree(path)
        rc_g, out_g, err_g = run_leg("genuine_run.py", path)
        if rc_i != 0 or rc_g != 0:
            errored += 1
            print("ERROR    %s" % rel)
            if rc_i != 0:
                print("  in-tree leg rc=%d: %s"
                      % (rc_i, err_i.strip()[:400]))
            if rc_g != 0:
                print("  genuine leg rc=%d: %s"
                      % (rc_g, err_g.strip()[:400]))
            continue
        lines_i = normalise(out_i)
        lines_g = normalise(out_g)
        if lines_i == lines_g:
            matched += 1
            print("MATCH    %s (%d lines)" % (rel, len(lines_i)))
        else:
            mismatched += 1
            print("MISMATCH %s" % rel)
            print("  --- genuine (%d lines) ---" % len(lines_g))
            for ln in lines_g:
                print("  G|%s" % ln)
            print("  --- in-tree (%d lines) ---" % len(lines_i))
            for ln in lines_i:
                print("  I|%s" % ln)
    print("differ: %d programs, %d match, %d mismatch, %d error"
          % (len(programs), matched, mismatched, errored))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
