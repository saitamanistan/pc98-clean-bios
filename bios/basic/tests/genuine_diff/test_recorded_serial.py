#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the measured serial regressions without a local reference ROM."""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "unicorn-harness" / "diff"))
from run_unicorn_diff import run_clean_serial


class RecordedSerialTests(unittest.TestCase):
    def test_reference_transcripts(self):
        expected = json.loads((HERE / "expected-serial.json").read_text(encoding="utf-8"))
        self.assertTrue(expected)
        for name, transcript in expected.items():
            with self.subTest(program=name):
                source = (HERE / "corpus" / name).read_text(encoding="ascii")
                status, actual, _ = run_clean_serial(source)
                self.assertEqual(status, 0, "clean BASIC runner failed")
                self.assertEqual(actual, transcript)


if __name__ == "__main__":
    unittest.main()
