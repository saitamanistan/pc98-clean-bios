#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify INS and DEL full-screen line editing on the built ROM."""

import ctypes
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))

from rom_serial_test import load_banks, make_machine, type_line  # noqa: E402


BANKS_DIR = os.path.join(ROOT, "dist", "banks")


def read_mem(machine, addr, size):
    if hasattr(machine, "_lib"):
        buf = ctypes.create_string_buffer(size)
        machine._lib.gr_mem_read(machine._sess, addr, buf, size)
        return buf.raw
    return bytes(machine.uc.mem_read(addr, size))


def send_scancodes(machine, codes):
    for code in codes:
        machine.kbd_rx.append(code)
        machine.inject_irq1()
        machine.run_slice(120000)


class RomEditorTests(unittest.TestCase):
    def test_ins_key_toggles_insert_mode_and_updates_screen(self):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            # Type 10 PRINT "AC", move left twice (onto 'C'), press INS (38h), type 'B'
            type_line(machine, '10 PRINT "AC"')
            send_scancodes(machine, [0x3B, 0xBB, 0x3B, 0xBB])  # LEFT x2
            send_scancodes(machine, [0x38, 0xB8])              # INS make/break
            self.assertEqual(read_mem(machine, 0x05E0, 1), b"\x01")
            self.assertEqual(read_mem(machine, 0x0B05, 1), b"\x00")
            type_line(machine, "B")
            self.assertIn('10 PRINT "ABC"', machine.screen_text())
            type_line(machine, "\r")
            self.assertEqual(read_mem(machine, 0x05E0, 1), b"\x00")
            type_line(machine, "RUN\r")
            machine.run_slice(300000)
            self.assertIn("ABC", machine.screen_text())
        finally:
            machine.close()

    def test_del_key_deletes_at_cursor_and_pulls_tail(self):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            # Type 10 PRINT "ABC", move left x3 (onto 'B'), press DEL (39h)
            type_line(machine, '10 PRINT "ABC"')
            send_scancodes(machine, [0x3B, 0xBB, 0x3B, 0xBB, 0x3B, 0xBB])  # LEFT x3
            send_scancodes(machine, [0x39, 0xB9])                          # DEL make/break
            self.assertIn('10 PRINT "AC" ', machine.screen_text())
            type_line(machine, "\r")
            type_line(machine, "RUN\r")
            machine.run_slice(300000)
            screen = machine.screen_text()
            self.assertIn("AC", screen)
            self.assertNotIn("ABC", screen)
        finally:
            machine.close()


if __name__ == "__main__":
    unittest.main()
