#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify STOP and CTRL+C interrupt running BASIC programs on the built ROM."""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))

from rom_serial_test import load_banks, make_machine, type_line  # noqa: E402


BANKS_DIR = os.path.join(ROOT, "dist", "banks")


def send_scancodes(machine, codes):
    for code in codes:
        machine.kbd_rx.append(code)
        machine.inject_irq1()
        machine.run_slice(120000)


class RomBreakTests(unittest.TestCase):
    def test_stop_key_runs_registered_handler(self):
        machine = make_machine(load_banks(BANKS_DIR))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in ("10 ON STOP GOSUB 100", "20 STOP ON",
                         "30 GOTO 30", '100 PRINT "TRAPPED":END', "CLS", "RUN"):
                type_line(machine, line + "\r")
            machine.run_slice(300000)
            send_scancodes(machine, [0x60, 0xE0])
            machine.run_slice(500000)
            self.assertIn("TRAPPED", machine.screen_text())
        finally:
            machine.close()

    def test_stop_handler_returns_on_stop_and_ctrl_c(self):
        machine = make_machine(load_banks(BANKS_DIR))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in ("10 ON STOP GOSUB 100", "20 STOP ON", "30 GOTO 30",
                         '100 PRINT "HANDLED":RETURN', "CLS", "RUN"):
                type_line(machine, line + "\r")
            machine.run_slice(300000)
            send_scancodes(machine, [0x60, 0xE0])
            machine.run_slice(300000)
            self.assertEqual(machine.screen_text().count("HANDLED"), 1)
            self.assertNotIn("Break in", machine.screen_text())
            send_scancodes(machine, [0x74, 0x2B, 0xAB, 0xF4])
            machine.run_slice(300000)
            self.assertEqual(machine.screen_text().count("HANDLED"), 2)
            self.assertNotIn("Break in", machine.screen_text())
        finally:
            machine.close()

    def test_stop_stop_defers_stop_key(self):
        machine = make_machine(load_banks(BANKS_DIR))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in ("10 ON STOP GOSUB 100", "20 STOP ON:STOP STOP",
                         "30 DEF SEG=&H2000", "40 IF PEEK(0)=0 THEN 40",
                         "50 STOP ON:GOTO 50", '100 PRINT "HANDLED":END', "CLS", "RUN"):
                type_line(machine, line + "\r")
            machine.run_slice(300000)
            send_scancodes(machine, [0x60, 0xE0])
            machine.run_slice(300000)
            self.assertNotIn("HANDLED", machine.screen_text())
            self.assertNotIn("Break in", machine.screen_text())
            if hasattr(machine, "_sess"):
                machine._lib.gr_mem_write(machine._sess, 0x20000, b"\x01", 1)
            else:
                machine.uc.mem_write(0x20000, b"\x01")
            machine.run_slice(500000)
            self.assertIn("HANDLED", machine.screen_text())
        finally:
            machine.close()

    def _run_loop_and_break(self, break_scancodes):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            type_line(machine, '10 PRINT "HELLO"\r')
            type_line(machine, "20 GOTO 10\r")
            type_line(machine, "RUN\r")
            machine.run_slice(500000)
            self.assertIn("HELLO", machine.screen_text())

            send_scancodes(machine, break_scancodes)
            machine.run_slice(500000)
            screen = machine.screen_text()
            self.assertIn("Break in ", screen)
            self.assertIn("Ok", screen)

            type_line(machine, "PRINT 123\r")
            machine.run_slice(300000)
            self.assertIn("123", machine.screen_text())
        finally:
            machine.close()

    def test_stop_key_breaks_running_program(self):
        # PC-98 STOP make/break: 60h / E0h
        self._run_loop_and_break([0x60, 0xE0])

    def test_ctrl_c_breaks_running_program(self):
        # PC-98 CTRL (74h) + 'C' (2Bh), then break codes
        self._run_loop_and_break([0x74, 0x2B, 0xAB, 0xF4])

    def test_stop_and_cont_resumes_on_rom(self):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            type_line(machine, "10 A=42\r")
            type_line(machine, "20 STOP\r")
            type_line(machine, "30 PRINT A\r")
            type_line(machine, "40 END\r")
            type_line(machine, "RUN\r")
            machine.run_slice(400000)
            screen = machine.screen_text()
            self.assertIn("Break in 20", screen)
            self.assertNotIn(" 42 ", screen)

            type_line(machine, "CONT\r")
            machine.run_slice(400000)
            screen = machine.screen_text()
            self.assertIn("42", screen)
            self.assertIn("Ok", screen)
        finally:
            machine.close()

    def _load_com_and_break(self, break_scancodes):
        banks = load_banks(BANKS_DIR)
        machine = make_machine(banks)
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            type_line(machine, 'LOAD "COM:"\r')
            machine.run_slice(200000)

            send_scancodes(machine, break_scancodes)
            # The harness delivers IRQ1 only at slice starts and only
            # while IF is set, one queued byte per delivery, so a
            # single long slice can deterministically miss every
            # delivery window depending on where the guest code
            # layout makes the slice boundaries land.  Pump short
            # slices until the break lands (bounded), which is what
            # the continuous interruptibility of real hardware gives
            # the polling loop anyway.
            screen = ""
            for _ in range(100):
                machine.run_slice(20000)
                screen = machine.screen_text()
                if "Break" in screen:
                    break
            self.assertIn("Break", screen)

            type_line(machine, "PRINT 456\r")
            machine.run_slice(300000)
            self.assertIn("456", machine.screen_text())
        finally:
            machine.close()

    def test_stop_breaks_load_com(self):
        self._load_com_and_break([0x60, 0xE0])

    def test_ctrl_c_breaks_load_com(self):
        self._load_com_and_break([0x74, 0x2B, 0xAB, 0xF4])


if __name__ == "__main__":
    unittest.main()
