#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""In-tree-leg runner for the BASIC differential rig.

Runs one plain-text BASIC listing under the in-tree interpreter
through the bench's own cold-start path (basic/tools/harness.py):
the listing is framed as a cassette image (frame_cmt) and loaded
with LOAD "CAS1:test", then RUN; the captured console text is
reduced to the program's PRINT output (the lines between the RUN
echo and the returning Ok) and printed to stdout, mirroring
genuine_run.py so the differ can compare the two legs directly.

Requires the harness bank images (basic_harness.bin,
basic_gfx_ext.bin) to be built; the Makefile's genuine-diff target
depends on them.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASIC = os.path.abspath(os.path.join(_HERE, "..", ".."))
sys.path.insert(0, os.path.join(_BASIC, "tools"))

import harness as basic_harness  # noqa: E402


def extract_output(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = None
    for i, line in enumerate(lines):
        if line.strip() == "RUN":
            start = i
    if start is None:
        raise ValueError("RUN echo not found in in-tree output:\n"
                         + text)
    out = []
    for line in lines[start + 1:]:
        if line.strip() == "Ok":
            break
        out.append(line.rstrip())
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    return out


def run_listing(source):
    bank = open(basic_harness.BANK, "rb").read()
    syms = basic_harness.symbols()
    cfg = {"keys": "\rLOAD \"CAS1:test\"\rRUN\r",
           "cmt_files": [{"name": "test", "source": source}]}
    _uc, out = basic_harness.run_cold(bank, syms, cfg)
    return extract_output(out.decode("ascii", "replace"))


def main(argv):
    if len(argv) != 1:
        print("usage: intree_run.py LISTING.bas", file=sys.stderr)
        return 2
    source = open(argv[0]).read()
    try:
        for line in run_listing(source):
            print(line)
    except Exception as exc:
        print("intree_run: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
