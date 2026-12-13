# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
import shutil
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

BASIC = Path(__file__).resolve().parents[1]
ROOT = BASIC.parents[1]
RUNNER = ROOT / "unicorn-harness" / "basic" / "run_basic.py"
# The test imports run_basic from this directory and is also run from
# bios/basic by `make test`, so put the caller's directory on sys.path.
if str(RUNNER.parent) not in sys.path:
    sys.path.insert(0, str(RUNNER.parent))

# The pre-Open-Watcom build produced a standalone helper bank,
# basic_gfx_ext.bin.  The current build folds the same bytes into the
# 64 KiB BASIC image, and the fork's bank 6 (dist/banks/pc98bank6.bin)
# is the helper bank a --rom-dir may still carry.  The ROM-directory
# tests below only need a helper bank to exercise _resolve_rom_files.
HELPER_BANKS = (BASIC / "basic_gfx_ext.bin",
                ROOT / "dist" / "banks" / "pc98bank6.bin")


def helper_bank():
    for path in HELPER_BANKS:
        if path.is_file():
            return path
    raise unittest.SkipTest("no helper bank; run `make build` first")


class RunBasicTests(unittest.TestCase):
    def run_program(self, program, stdin, *options):
        return subprocess.run(
            [sys.executable, str(RUNNER), str(program), *options],
            input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=ROOT, check=False,
        )

    def test_help_explains_options_and_shows_defaults(self):
        result = subprocess.run(
            [sys.executable, str(RUNNER), "--help"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=ROOT, check=False,
        )
        help_text = " ".join(result.stdout.decode().split())
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        compact_help = "".join(help_text.split())
        self.assertIn("default:" + str(BASIC), compact_help)
        self.assertIn("default: 4000000", help_text)
        self.assertIn("default: auto-detect", help_text)
        self.assertIn("default: disabled", help_text)
        self.assertIn("batch", help_text)
        self.assertIn("basic_harness.bin", help_text)
        self.assertIn("pc98bank6.bin", help_text)
        self.assertIn("--screenshot PNG", help_text)
        self.assertIn("--screenshot-view", help_text)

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
            for name in ("basic_harness.bin", "basic_harness.map"):
                shutil.copyfile(BASIC / name, rom_dir / name)
            helper = helper_bank()
            shutil.copyfile(helper, rom_dir / helper.name)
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
            extension = helper_bank().read_bytes()
            (rom_dir / "pc98bank6.bin").write_bytes(
                extension.ljust(0x8000, b"\0"))
            result = self.run_program(
                BASIC / "examples" / "sum_squares.bas", b"3\n",
                "--rom-dir", str(rom_dir))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"Difference (should be zero)\n 0 \n", result.stdout)

    def test_rom_dir_extracts_helper_and_cold_banks_from_np21_bios(self):
        with tempfile.TemporaryDirectory() as directory:
            rom_dir = Path(directory) / "np21"
            rom_dir.mkdir()
            shutil.copyfile(BASIC / "basic_harness.bin",
                            rom_dir / "basic_harness.bin")
            shutil.copyfile(BASIC / "basic_harness.map",
                            rom_dir / "basic_harness.map")
            extension = helper_bank().read_bytes()
            cold = (BASIC / "basic_cold.bin").read_bytes()
            bank7 = (bytes(0x4000) + cold).ljust(0x8000, b"\0")
            bios = bytes(0x8000) + extension.ljust(0x8000, b"\0") + bank7
            (rom_dir / "bios.rom").write_bytes(bios)
            program = rom_dir / "using.bas"
            program.write_text('10 PRINT USING "##.##";12.345\n', encoding="ascii")
            result = self.run_program(program, b"", "--rom-dir", str(rom_dir))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout, b"12.35\n")

    def test_screenshot_saves_composite_and_graphics_only_pngs(self):
        import numpy
        import pygame

        with tempfile.TemporaryDirectory() as directory:
            composite = Path(directory) / "composite.png"
            graphics = Path(directory) / "graphics.png"
            program = BASIC / "examples" / "graphics_demo.bas"
            composite_result = self.run_program(
                program, b"", "--screenshot", str(composite))
            graphics_result = self.run_program(
                program, b"", "--screenshot", str(graphics),
                "--screenshot-view", "graphics")

            self.assertEqual(composite_result.returncode, 0,
                             composite_result.stderr.decode())
            self.assertEqual(graphics_result.returncode, 0,
                             graphics_result.stderr.decode())
            composite_pixels = pygame.surfarray.array3d(
                pygame.image.load(str(composite)))
            graphics_pixels = pygame.surfarray.array3d(
                pygame.image.load(str(graphics)))
            self.assertEqual(composite_pixels.shape, (640, 400, 3))
            self.assertEqual(graphics_pixels.shape, (640, 400, 3))
            self.assertGreater(numpy.count_nonzero(graphics_pixels), 0)
            # The demo's console text is plotted on the graphics
            # screen itself (the graphics console), so the
            # composite's text overlay can coincide with the
            # graphics content exactly; the composite never has
            # fewer lit pixels than the graphics-only view.
            self.assertGreaterEqual(numpy.count_nonzero(composite_pixels),
                                    numpy.count_nonzero(graphics_pixels))

    def test_kanji_listing_in_jis_form_runs(self):
        # A listing carrying ESC K + JIS X 0208 + ESC H bytes
        # is not ASCII; the runner reads listings as latin-1
        # bytes, and the interpreter's output stream carries
        # the span byte-exact (the genuine form, COMPARISON
        # 2026-12-05).
        stream = b"\x1bK\x4b\x4c\x33\x24\x46\x3b\x1bH"
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "kanji.bas"
            program.write_bytes(b'10 PRINT "' + stream + b'"\n20 END\n')
            result = self.run_program(program, b"")
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout, stream + b"\n")

    def test_text_region_places_kanji_code_words(self):
        import run_basic

        def word(region, cell):
            return region[cell * 2] | (region[cell * 2 + 1] << 8)

        region = run_basic._text_region_from_output(
            b"\x1bK\x4b\x4c\x33\x24\x46\x3b\x1bH")
        # HOKKAIDO: word = ten << 8 | (ku - 20h), two cells each
        self.assertEqual(word(region, 0), 0x4C2B)
        self.assertEqual(word(region, 2), 0x2413)
        self.assertEqual(word(region, 4), 0x3B26)
        # ANK text after a span lands after the pairs
        region = run_basic._text_region_from_output(
            b"A\x1bK\x4b\x4c\x1bHB")
        self.assertEqual(word(region, 0), 0x41)
        self.assertEqual(word(region, 1), 0x4C2B)
        self.assertEqual(word(region, 3), 0x42)

    def test_program_without_input_does_not_wait_for_stdin_eof(self):
        process = subprocess.Popen(
            [sys.executable, str(RUNNER),
             str(BASIC / "examples" / "graphics_demo.bas")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=ROOT,
        )
        deadline = time.monotonic() + 3
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        if process.poll() is None:
            process.terminate()
        stdout, stderr = process.communicate(timeout=3)
        self.assertEqual(process.returncode, 0, stderr.decode())
        self.assertIn(b"PC-98 BASIC SDL SCREENSHOT", stdout)


if __name__ == "__main__":
    unittest.main()
