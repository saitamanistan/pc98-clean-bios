#!/usr/bin/env python3
"""Exercise machine-code CALL through the normal BASIC ROM boot path."""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))
from rom_serial_test import load_banks, make_machine, type_line  # noqa: E402


class MachineCallTests(unittest.TestCase):
    def test_call_can_use_text_clear_interrupt(self):
        """A machine routine can clear the text screen and resume BASIC."""
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in (
                "10 DEF SEG=&H3000",
                "20 POKE 0,&HB8:POKE 1,&H60:POKE 2,0:POKE 3,&H8E:POKE 4,&HD8",
                "30 POKE 5,&HB8:POKE 6,0:POKE 7,&HA0:POKE 8,&H8E:POKE 9,&HC0",
                "40 POKE 10,&HCD:POKE 11,&H98:POKE 12,&HCF",
                '50 PRINT "BEFORE":A=0:CALL A',
                '60 PRINT "AFTER"', "70 END", "CLS", "RUN",
            ):
                type_line(machine, line + "\r")
            machine.run_slice(500000)
            self.assertIn("AFTER", machine.screen_text())
            self.assertNotIn("BEFORE", machine.screen_text())
        finally:
            machine.close()

    def test_usr_returns_modified_integer(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in (
                "10 DEF SEG=&H3000",
                "20 POKE 0,&HC7:POKE 1,7:POKE 2,&HD2:POKE 3,4:POKE 4,&HCF",
                "30 DEF USR=0", "40 PRINT USR(123)", "50 END", "CLS", "RUN",
            ):
                type_line(machine, line + "\r")
            machine.run_slice(500000)
            self.assertIn("1234", machine.screen_text())
            self.assertIn("Ok", machine.screen_text())
        finally:
            machine.close()

    def test_call_integer_argument_is_updated(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in (
                "10 DEF SEG=&H3000",
                "20 POKE 0,196:POKE 1,63:POKE 2,38:POKE 3,199",
                "30 POKE 4,5:POKE 5,52:POKE 6,18:POKE 7,207",
                "40 A=0:B%=0:CALL A(B%)",
                "50 PRINT B%", "60 END", "CLS", "RUN",
            ):
                type_line(machine, line + "\r")
            machine.run_slice(500000)
            self.assertIn("4660", machine.screen_text())
            self.assertIn("Ok", machine.screen_text())
        finally:
            machine.close()

    def test_call_relative_address_and_iret(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            machine.start()
            type_line(machine, "\r")
            machine.run_slice(300000)
            for line in (
                "10 DEF SEG=&H3000",
                "20 POKE &H800,&H2E:POKE &H801,&HC6:POKE &H802,6",
                "30 POKE &H803,0:POKE &H804,1:POKE &H805,77:POKE &H806,&HCF",
                "40 SUB=&H800:CALL SUB",
                "50 PRINT PEEK(&H100)",
                "60 END", "CLS", "RUN",
            ):
                type_line(machine, line + "\r")
            machine.run_slice(500000)
            self.assertIn("77", machine.screen_text())
            self.assertIn("Ok", machine.screen_text())
        finally:
            machine.close()


if __name__ == "__main__":
    unittest.main()
