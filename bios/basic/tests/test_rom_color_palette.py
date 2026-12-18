#!/usr/bin/env python3
"""Check COLOR palette assignments against measured port values."""
import os
import sys
import unittest
import ctypes

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))
from rom_serial_test import load_banks, make_machine, type_line  # noqa: E402


class PaletteTests(unittest.TestCase):
    def test_cursor_is_shown_for_input_and_hidden_during_inkey_polling(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            def cursor_visible():
                flag = ctypes.create_string_buffer(1)
                machine._lib.gr_mem_read(machine._sess, 0x53e, flag, 1)
                return bool(flag.raw[0])

            machine.start()
            type_line(machine, "\r")
            type_line(machine, '10 IF INKEY$="" THEN GOTO 10\r')
            self.assertTrue(cursor_visible())
            type_line(machine, "RUN\r")
            machine.run_slice(300000)
            self.assertFalse(cursor_visible())
        finally:
            machine.close()

    def test_console_can_hide_and_restore_function_key_guide(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            self.assertIn('load "', machine.screen_text().splitlines()[-1])
            type_line(machine, "CONSOLE ,,0\r")
            type_line(machine, "CLS\r")
            self.assertEqual(machine.screen_text().splitlines()[-1].strip(), "")
            type_line(machine, "CONSOLE ,,1\r")
            self.assertIn('load "', machine.screen_text().splitlines()[-1])
        finally:
            machine.close()

    def test_boot_reports_dedicated_400_line_crt(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            type_line(machine, "DEF SEG=0\r")
            type_line(machine, "PRINT PEEK(&H53C) AND &H80\r")
            machine.run_slice(300000)
            self.assertIn("\n 128", machine.screen_text())
        finally:
            machine.close()

    def test_out_selects_access_page_without_changing_display_page(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            before = len(machine.port_log)
            for line in ("DEF SEG=&HA800", "POKE 0,42", "OUT &HA6,1",
                         "POKE 0,99", "OUT &HA6,0", "PRINT PEEK(0)"):
                type_line(machine, line + "\r")
            machine.run_slice(300000)
            writes = [(p, v) for p, v in machine.port_log[before:]
                      if p in (0xA4, 0xA6)]
            self.assertEqual(writes, [(0xA6, 1), (0xA6, 0)])
            self.assertIn("\n 42", machine.screen_text())
        finally:
            machine.close()

    def test_screen_zero_pages_preserves_display_configuration(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            if not hasattr(machine, "port_log"):
                self.skipTest("port logging is unavailable on this backend")
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            before = len(machine.port_log)
            type_line(machine, "SCREEN 0,0,0,0\r")
            machine.run_slice(300000)
            commands = [v for p, v in machine.port_log[before:] if p == 0xA2]
            self.assertIn(0x0d, commands)
            self.assertNotIn(0x70, commands)
        finally:
            machine.close()

    def test_width_changes_text_hardware_mode(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            if not hasattr(machine, "_lib"):
                self.skipTest("C machine memory inspection is unavailable")
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            type_line(machine, "WIDTH 40,20\r")
            machine.run_slice(300000)
            mode = ctypes.create_string_buffer(1)
            machine._lib.gr_mem_read(machine._sess, 0x53c, mode, 1)
            self.assertEqual(mode.raw[0] & 3, 3)
        finally:
            machine.close()

    def test_gscreen_service_first_observed_form(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            if not hasattr(machine, "port_log"):
                self.skipTest("port logging is unavailable on this backend")
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in ("5 DEF SEG=&H60:POKE &H100,0:POKE &H101,0:POKE &H102,0:POKE &H103,0",
                         "10 DEF SEG=&H3000",
                         "20 POKE 0,&HBB:POKE 1,0:POKE 2,1",
                         "30 POKE 3,&HCD:POKE 4,&HA1:POKE 5,&HCF",
                         "40 A=0:CALL A", "50 PRINT 7", "60 END", "CLS"):
                type_line(machine, line + "\r")
            before = len(machine.port_log)
            type_line(machine, "RUN\r")
            machine.run_slice(500000)
            ports = [(p, v) for p, v in machine.port_log[before:]
                     if p in (0xA6, 0xA2)]
            self.assertIn((0xA6, 0), ports)
            self.assertIn((0xA2, 0x0D), ports)
            self.assertIn(" 7", machine.screen_text())
        finally:
            machine.close()

    def test_gscreen_mode_three_configures_400_line_display(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            for line in (
                "10 DEF SEG=&H60:POKE &H100,3:POKE &H101,0:POKE &H102,0:POKE &H103,1",
                "20 DEF SEG=&H3000",
                "30 POKE 0,&HBB:POKE 1,0:POKE 2,1:POKE 3,&HCD:POKE 4,&HA1:POKE 5,&HCF",
                "40 A=0:CALL A", "50 END",
            ):
                type_line(machine, line + "\r")
            before = len(machine.port_log)
            type_line(machine, "RUN\r")
            machine.run_slice(500000)
            gdc = [(p, v) for p, v in machine.port_log[before:] if p in (0xA0, 0xA2)]
            scroll = gdc.index((0xA2, 0x70))
            self.assertEqual(gdc[scroll + 1:scroll + 5],
                             [(0xA0, 0), (0xA0, 0), (0xA0, 0), (0xA0, 0x59)])
            self.assertIn((0xA2, 0x0D), gdc[scroll + 5:])
        finally:
            machine.close()

    def test_color_palette_ports(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            if not hasattr(machine, "port_log"):
                self.skipTest("port logging is unavailable on this backend")
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            before = len(machine.port_log)
            type_line(machine, "COLOR=(2,7)\r")
            machine.run_slice(300000)
            ports = [(p, v) for p, v in machine.port_log[before:]
                     if p in (0xA8, 0xAA, 0xAC, 0xAE)]
            self.assertEqual(ports[-4:], [(0xA8, 0x37), (0xAA, 0x15),
                                          (0xAC, 0x76), (0xAE, 0x04)])
        finally:
            machine.close()


if __name__ == "__main__":
    unittest.main()
