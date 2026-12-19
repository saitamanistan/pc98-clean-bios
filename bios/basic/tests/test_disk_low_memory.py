#!/usr/bin/env python3
"""Regression probes for BASIC's disk loads and machine-code ABI."""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'unicorn-harness', 'basic'))
import harness  # noqa: E402


class DiskLowMemoryTests(unittest.TestCase):
    def check_payload_survives_basic(self, length, memory_switch=1):
        start = 0x5000
        payload = bytes([0xA5]) * length
        image = start.to_bytes(2, 'little') + (start + length).to_bytes(2, 'little') + payload
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'LOAD "TEST"',
            'disk_binary_hex': image.hex(), 'keys': 'PRINT 42\r',
            'seg0': {'0500': 16, '0501': memory_switch},
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'\n 42 \n', output)
        self.assertEqual(bytes(machine.mem_read(start, length)), payload)

    def test_short_load_survives_basic(self):
        self.check_payload_survives_basic(1024)

    def test_load_over_work_area_survives_basic(self):
        self.check_payload_survives_basic(8192)

    def test_load_survives_at_640kb(self):
        self.check_payload_survives_basic(8192, 4)

    def test_usr_uses_public_accumulator_with_relocated_data(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4},
            'keys': ('DEF SEG=&H500\rPOKE 0,&HC7:POKE 1,7:POKE 2,&HD2:'
                     'POKE 3,4:POKE 4,&HCF\rDEF USR=0\rPRINT USR(123)\r'),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'\n 1234 \n', output)

    def test_protected_filename_with_space_and_extension(self):
        cfg = {
            'entry': 3, 'resident': True,
            'startup_command': 'RUN "DEMO .IPL"',
            'disk_file_source': '10 PRINT 7\n20 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))
        self.assertEqual(bytes(machine.mem_read(0x600 + 0x152C, 9)),
                         b'DEMO  IPL')

    def test_protected_filename_lowercase_drive_and_extension(self):
        cfg = {
            'entry': 3, 'resident': True,
            'startup_command': 'RUN "2:demo.asc"',
            'disk_plain_basic': True,
            'disk_file_source': '10 PRINT 7\n20 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))
        self.assertEqual(bytes(machine.mem_read(0x600 + 0x152C, 9)),
                         b'DEMO  ASC')
        self.assertEqual(bytes(machine.mem_read(0x600 + 0x152B, 1)), b'\x02')

    def test_plain_disk_basic_runs(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True, 'disk_file_source': '10 PRINT 7\n20 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))

    def test_plain_line_length_1a_is_not_end_of_file(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True,
            'disk_file_source': '10 REM XXXXXXXXXXXXXXXXXXX\n20 PRINT 7\n30 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))

    def test_relocated_inkey_false_goto(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True,
            'disk_file_source': ('10 IF INKEY$=" " THEN A=1:GOTO 20 :ELSE GOTO 30\n'
                                 '20 PRINT 1:END\n30 PRINT 2:END\n'),
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 2 \n'), repr(output[:120]))

    def test_machine_call_uses_public_stack(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4},
            'keys': ('DEF SEG=&H500\rPOKE 0,&H8C:POKE 1,&HD0:POKE 2,&H2E:'
                     'POKE 3,&HA3:POKE 4,0:POKE 5,1:POKE 6,&HCF\r'
                     'A=0:CALL A\r'),
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'A=0:CALL A\nOk\n', output)
        self.assertEqual(bytes(machine.mem_read(0x5100, 2)), b'\x60\x00')


if __name__ == '__main__':
    unittest.main()
