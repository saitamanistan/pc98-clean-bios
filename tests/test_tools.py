#!/usr/bin/env python3
"""Unit tests for repository tools and helpers."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "unicorn-harness" / "diff"))
sys.path.insert(0, str(REPO_ROOT / "unicorn-harness" / "basic"))

import run_basic  # noqa: E402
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
        self.assertIn("--headless", proc.stdout)
        self.assertIn("--no-headless", proc.stdout)

    def test_run_basic_help(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "unicorn-harness" / "basic" / "run_basic.py"), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--headless", proc.stdout)
        self.assertIn("--no-headless", proc.stdout)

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

    def test_parse_count_suffixes(self) -> None:
        self.assertEqual(run_basic._parse_count("42"), 42)
        self.assertEqual(run_basic._parse_count("10K"), 10_000)
        self.assertEqual(run_basic._parse_count("10k"), 10_000)
        self.assertEqual(run_basic._parse_count("200M"), 200_000_000)
        self.assertEqual(run_basic._parse_count("4m"), 4_000_000)
        self.assertEqual(run_basic._parse_count("2G"), 2_000_000_000)
        self.assertEqual(run_basic._parse_count("1g"), 1_000_000_000)
        for bad in ("", "M", "abc", "10T"):
            with self.assertRaises(argparse.ArgumentTypeError):
                run_basic._parse_count(bad)

    def test_make_live_executor_smoke(self) -> None:
        fake_uc = mock.Mock()
        fake_uc.reg_read.return_value = 0

        def fake_mem_read(addr, size):
            if addr == run_basic.harness.OUT_LEN:
                return b"\x00\x00"
            if addr == 0x30002:
                return b"\x02"
            return b"\x00" * size

        fake_uc.mem_read.side_effect = fake_mem_read
        live_state = {"closed": False}
        with mock.patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy"}):
            execute = run_basic._make_live_executor(
                "graphics", None, Path(run_basic.harness.ROOT), live_state,
            )
            execute(fake_uc, 0x100, 0, 100)
        self.assertFalse(live_state["closed"])
        fake_uc.emu_start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
