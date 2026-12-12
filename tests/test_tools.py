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


class TestVersionBump(unittest.TestCase):
    """tools/bump_version.py keeps VERSION and the derived copies in step."""

    TEMPLATE = {
        "pyproject.toml":
            '[project]\nname = "pc98-clean-bios-tools"\nversion = "1.2.3"\n',
        "uv.lock":
            '[[package]]\nname = "pc98-clean-bios-tools"\n'
            'version = "1.2.3"\nsource = { virtual = "." }\n',
        "bios/src/bios/bios.h": '#define BIOS_VERSION "1.2.3"\n',
        "bios/src/itf/itf.c":
            'itf_puts_cs(0, "PC-98 Clean-Room ITF  Ver 1.2.3");\n',
        "spec/itf/spec-itf.md": "PC-98 Clean-Room ITF  Ver 1.2.3\n",
        "bios/basic/src/entry.c":
            'static const char banner[] =\n'
            '    "N-88 BASIC(86) compatible interpreter version 1.2.3\\n";\n'
            'out_text("PC-98 Clean-Room BASIC  Ver 1.2.3\\n");\n',
        "bios/basic/tests/cases/auto.toml":
            "PC-98 Clean-Room BASIC  Ver 1.2.3\n"
            "N-88 BASIC(86) compatible interpreter version 1.2.3\n",
        "bios/basic/tests/cases/boot-repl.toml":
            "PC-98 Clean-Room BASIC  Ver 1.2.3\n"
            "N-88 BASIC(86) compatible interpreter version 1.2.3\n",
        "bios/basic/tests/cases/editor.toml":
            "PC-98 Clean-Room BASIC  Ver 1.2.3\n"
            "N-88 BASIC(86) compatible interpreter version 1.2.3\n",
        "bios/basic/tests/cases/error-display.toml":
            "PC-98 Clean-Room BASIC  Ver 1.2.3\n"
            "N-88 BASIC(86) compatible interpreter version 1.2.3\n",
    }

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for rel, text in self.TEMPLATE.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (self.root / "VERSION").write_text("1.2.3\n", encoding="utf-8")

    def run_tool(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "bump_version.py"),
             "--root", str(self.root), *args],
            capture_output=True, text=True, check=False)

    def test_bump_rewrites_every_copy(self) -> None:
        proc = self.run_tool("2.0.0")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            (self.root / "VERSION").read_text(encoding="utf-8").strip(),
            "2.0.0")
        for rel in self.TEMPLATE:
            text = (self.root / rel).read_text(encoding="utf-8")
            self.assertIn("2.0.0", text, rel)
            self.assertNotIn("1.2.3", text, rel)
        self.assertEqual(self.run_tool("--check").returncode, 0)

    def test_check_rejects_drift(self) -> None:
        path = self.root / "bios/src/bios/bios.h"
        path.write_text('#define BIOS_VERSION "9.9.9"\n', encoding="utf-8")
        proc = self.run_tool("--check")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("bios/src/bios/bios.h", proc.stderr)

    def test_rejects_non_semver(self) -> None:
        proc = self.run_tool("0.2")
        self.assertEqual(proc.returncode, 2)

    def test_repository_is_consistent(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "bump_version.py"),
             "--check"],
            capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
