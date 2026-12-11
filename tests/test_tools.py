#!/usr/bin/env python3
"""Unit tests for repository tools and helpers."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "unicorn-harness" / "diff"))

import run_unicorn_diff  # noqa: E402


class TestTools(unittest.TestCase):
    def test_pc98_basic_help(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "pc98-basic" / "pc98_basic.py"), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Interactive PC-98 BIOS and BASIC runner", proc.stdout)

    def test_setup_dot_tools_syntax(self) -> None:
        proc = subprocess.run(
            ["sh", "-n", str(REPO_ROOT / "tools" / "setup-dot-tools.sh")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_clean_run_without_gr_set_80col(self) -> None:
        class FakeLib:
            def gr_create(self, banks, writes, n):
                return 1

            def gr_destroy(self, sess):
                pass

        fake_gr = mock.Mock()
        fake_gr.lib.return_value = FakeLib()

        with tempfile.TemporaryDirectory() as tmpdir:
            banks_dir = Path(tmpdir)
            for i in range(8):
                (banks_dir / f"pc98bank{i}.bin").write_bytes(b"\x00" * 16)
            run = run_unicorn_diff.CleanRun(fake_gr, banks_dir)
            run.close()

    def test_clean_run_with_gr_set_80col(self) -> None:
        fake_lib = mock.Mock()
        fake_lib.gr_create.return_value = 1
        fake_gr = mock.Mock()
        fake_gr.lib.return_value = fake_lib

        with tempfile.TemporaryDirectory() as tmpdir:
            banks_dir = Path(tmpdir)
            for i in range(8):
                (banks_dir / f"pc98bank{i}.bin").write_bytes(b"\x00" * 16)
            run = run_unicorn_diff.CleanRun(fake_gr, banks_dir)
            fake_lib.gr_set_80col.assert_called_once_with(1, 1)
            run.close()


if __name__ == "__main__":
    unittest.main()
