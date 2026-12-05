# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASIC = Path(__file__).resolve().parents[1]
ROOT = BASIC.parent
RUNNER = BASIC / "tools" / "run_basic.py"


class RunBasicTests(unittest.TestCase):
    def run_program(self, program, stdin, *options):
        return subprocess.run(
            [sys.executable, str(RUNNER), str(program), *options],
            input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=ROOT, check=False,
        )

    def test_stdin_routes_to_com1_for_serial_only_program(self):
        result = self.run_program(
            BASIC / "examples" / "serial_echo.bas", b"100\n")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout, b"Received bytes: 100\n")

    def test_program_using_keyboard_and_com1_requires_separate_streams(self):
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "both.bas"
            program.write_text(
                '10 INPUT "Keyboard";K$\n'
                '20 OPEN "COM1:" AS #1\n'
                '30 INPUT #1,D$\n'
                '40 PRINT K$;":";D$\n'
                '50 CLOSE #1\n60 END\n', encoding="ascii")
            result = self.run_program(program, b"key\r")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"reads both keyboard and COM1", result.stderr)

    def test_keyboard_and_serial_can_use_separate_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "both.bas"
            serial_input = Path(directory) / "serial.txt"
            program.write_text(
                '10 INPUT "Keyboard";K$\n'
                '20 OPEN "COM1:" AS #1\n'
                '30 INPUT #1,D$\n'
                '40 PRINT K$;":";D$\n'
                '50 CLOSE #1\n60 END\n', encoding="ascii")
            serial_input.write_bytes(b"READY\r")
            result = self.run_program(
                program, b"key\r", "--serial-input", str(serial_input))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout, b"Keyboard? key\nkey:READY\n")

    def test_rom_dir_selects_harness_images_and_map(self):
        with tempfile.TemporaryDirectory() as directory:
            rom_dir = Path(directory) / "rom"
            rom_dir.mkdir()
            for name in ("basic_harness.bin", "basic_gfx_ext.bin",
                         "basic_harness.map"):
                shutil.copyfile(BASIC / name, rom_dir / name)
            result = self.run_program(
                BASIC / "examples" / "sum_squares.bas", b"3\n",
                "--rom-dir", str(rom_dir))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"Difference (should be zero)\n 0 \n", result.stdout)

    def test_rom_dir_finds_qemu_bank6_name(self):
        with tempfile.TemporaryDirectory() as directory:
            rom_dir = Path(directory) / "qemu"
            rom_dir.mkdir()
            shutil.copyfile(BASIC / "basic_harness.bin",
                            rom_dir / "basic_harness.bin")
            shutil.copyfile(BASIC / "basic_harness.map",
                            rom_dir / "basic_harness.map")
            extension = (BASIC / "basic_gfx_ext.bin").read_bytes()
            (rom_dir / "pc98bank6.bin").write_bytes(
                extension.ljust(0x8000, b"\0"))
            result = self.run_program(
                BASIC / "examples" / "sum_squares.bas", b"3\n",
                "--rom-dir", str(rom_dir))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"Difference (should be zero)\n 0 \n", result.stdout)

    def test_rom_dir_extracts_bank6_from_np21_bios_name(self):
        with tempfile.TemporaryDirectory() as directory:
            rom_dir = Path(directory) / "np21"
            rom_dir.mkdir()
            shutil.copyfile(BASIC / "basic_harness.bin",
                            rom_dir / "basic_harness.bin")
            shutil.copyfile(BASIC / "basic_harness.map",
                            rom_dir / "basic_harness.map")
            extension = (BASIC / "basic_gfx_ext.bin").read_bytes()
            bios = bytes(0x8000) + extension.ljust(0x8000, b"\0") + bytes(0x8000)
            (rom_dir / "bios.rom").write_bytes(bios)
            result = self.run_program(
                BASIC / "examples" / "sum_squares.bas", b"3\n",
                "--rom-dir", str(rom_dir))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"Difference (should be zero)\n 0 \n", result.stdout)


if __name__ == "__main__":
    unittest.main()
