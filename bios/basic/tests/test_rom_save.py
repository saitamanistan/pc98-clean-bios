#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify SAVE "COM:" / SAVE "COM1:",A output over COM1 on the built ROM."""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))

from rom_serial_test import load_banks, make_machine, type_line  # noqa: E402


BANKS_DIR = os.path.join(ROOT, "dist", "banks")


class RomSaveTests(unittest.TestCase):
    def test_save_com_emits_listed_program_and_eof(self):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            type_line(machine, '10 PRINT "HELLO"\r')
            type_line(machine, "20 END\r")
            type_line(machine, 'SAVE "COM:"\r')
            machine.run_slice(400000)
            self.assertEqual(
                machine.serial_tx,
                b'10 PRINT "HELLO"\r\n20 END\r\n\x1a',
            )
            self.assertIn("Ok", machine.screen_text())
        finally:
            machine.close()

    def test_save_com1_ascii_option_accepted(self):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            type_line(machine, "10 A=42\r")
            type_line(machine, 'SAVE "COM1:",A\r')
            machine.run_slice(400000)
            self.assertEqual(machine.serial_tx, b"10 A=42\r\n\x1a")
            self.assertIn("Ok", machine.screen_text())
        finally:
            machine.close()


if __name__ == "__main__":
    unittest.main()
