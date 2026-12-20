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

    @staticmethod
    def _disk_io_c6_handler():
        # Resident INT C6h handler at 1200:0100:
        # DI=002Dh -> AL=3; DI=0000h/0001h/0005h -> AX=0;
        # DI=0006h -> read byte from 5010:0006+idx (5010:0000 = idx);
        #            returns AH=37h, AL=1Ah when idx >= 5010:0004 (end);
        # DI=0007h -> write AL to 5020:0002+idx (5020:0000 = idx), AX=0.
        return bytes.fromhex(
            "83ff2d740d"
            "83ff06740c"
            "83ff07742b"
            "31c0cf"
            "b80300cf"
            "531ebb10508edb"
            "8b1e00003b1e04007206"
            "b81a371f5bcf"
            "8a870600ff06000030e41f5bcf"
            "531ebb20508edb"
            "8b1e000088870200ff06000031c01f5bcf"
        )

    def test_disk_open_line_input_eof_close(self):
        payload = b"FIRST LINE\r\nSECOND, LINE\r\n"
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(payload).to_bytes(2, 'little') + payload),
            ],
            'keys': ('10 OPEN "README.TXT" FOR INPUT AS #1\r'
                     '20 WHILE NOT EOF(1)\r'
                     '30 LINE INPUT #1, A$\r'
                     '40 PRINT A$\r'
                     '50 WEND\r'
                     '60 CLOSE #1\r'
                     'RUN\r'),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'FIRST LINE\nSECOND, LINE\nOk\n', output, repr(output))

    def test_disk_input_and_input_dollar(self):
        payload = b'42,"HELLO,DISK"\r\nABCDE'
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(payload).to_bytes(2, 'little') + payload),
            ],
            'keys': ('10 OPEN "DATA.TXT" FOR INPUT AS #1\r'
                     '20 INPUT #1, N, S$\r'
                     '30 T$=INPUT$(5,#1)\r'
                     '40 PRINT N;S$;T$\r'
                     '50 CLOSE #1\r'
                     'RUN\r'),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 42 HELLO,DISKABCDE\nOk\n', output, repr(output))

    def test_disk_output_print_and_write(self):
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50200, b'\x00\x00'),
            ],
            'keys': ('10 OPEN "OUT.TXT" FOR OUTPUT AS #1\r'
                     '20 PRINT #1, "HI";42\r'
                     '30 WRITE #1, "X", 7\r'
                     '40 CLOSE #1\r'
                     'RUN\r'),
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'\nOk\n', output, repr(output))
        written_len = int.from_bytes(machine.mem_read(0x50200, 2), 'little')
        written = bytes(machine.mem_read(0x50202, written_len))
        self.assertEqual(written, b'HI 42 \r\n"X", 7 \r\n')


if __name__ == '__main__':
    unittest.main()
