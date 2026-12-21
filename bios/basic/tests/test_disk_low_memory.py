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

    def test_resident_fallback_without_disk_ext(self):
        """Commercial disks lack M26D disk_ext at 1400:0000; ROM Bank 2 must handle RUN."""
        cfg = {
            'entry': 3, 'resident': True, 'no_disk_ext': True,
            'startup_command': 'RUN "ORG"',
            'disk_file_source': '10 PRINT 7\n20 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))
        self.assertEqual(bytes(machine.mem_read(0x600 + 0x152C, 9)), b'ORG      ')

    def test_resident_preserves_152c_across_select_drive(self):
        """Preserve 0060:152Ch when INT C6h DI=0005h writes word [152Bh] = AX."""
        cfg = {
            'entry': 3, 'resident': True, 'no_disk_ext': True, 'c6_clobber_152c': True,
            'startup_command': 'RUN "ORG"',
            'disk_file_source': '10 PRINT 7\n20 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))
        self.assertEqual(bytes(machine.mem_read(0x600 + 0x152C, 9)), b'ORG      ')

    def test_dotless_6x3_filename_without_disk_ext(self):
        """Dotless 7-9 char N88-BASIC filenames like MOTIV400/DISPCOLOR must parse."""
        cfg = {
            'entry': 3, 'resident': True, 'no_disk_ext': True,
            'startup_command': 'RUN "MOTIV400"',
            'disk_file_source': '10 PRINT 7\n20 END\n',
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            machine, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertTrue(output.startswith(b' 7 \n'), repr(output[:120]))
        self.assertEqual(bytes(machine.mem_read(0x600 + 0x152C, 9)), b'MOTIV400 ')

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

    def test_bsave_and_bload_round_trip(self):
        # Synthetic C6 handler supporting DI=0000/0001/0005/0006/0007 via 5020:0000 buffer:
        # DI=0007 -> append AL to 5020:0004+[5020:0000];
        # DI=0006 -> read from 5020:0004+[5020:0002];
        # DI=0000 -> reset read cursor [5020:0002]=0, if wa[fcb+1]==49h set wa[fcb+0Fh]=01h.
        c6 = bytes.fromhex(
            "83ff2d7412"        # cmp di,2Dh; je ret_3
            "83ff007411"        # cmp di,0; je open
            "83ff067428"        # cmp di,6; je getc
            "83ff077447"        # cmp di,7; je putc
            "31c0cf"            # xor ax,ax; iret
            "b80300cf"          # mov ax,3; iret
            "531ebb20508edb"    # open: push bx; push ds; mov bx,5020h; mov ds,bx
            "c70602000000"      # mov word [2], 0
            "1f5b"              # pop ds; pop bx
            "807f01497504"      # cmp byte [bx+1],49h; jne +4
            "c6470f01"          # mov byte [bx+0Fh],1
            "31c0cf"            # xor ax,ax; iret
            "531ebb20508edb"    # getc: push bx; push ds; mov bx,5020h; mov ds,bx
            "8b1e0200"          # mov bx,[2]
            "3b1e00007206"      # cmp bx,[0]; jb +6
            "b81a371f5bcf"      # mov ax,371Ah; pop ds; pop bx; iret
            "8a870400ff060200"  # mov al,[bx+4]; inc word [2]
            "30e41f5bcf"        # xor ah,ah; pop ds; pop bx; iret
            "531ebb20508edb"    # putc: push bx; push ds; mov bx,5020h; mov ds,bx
            "8b1e0000"          # mov bx,[0]
            "88870400ff060000"  # mov [bx+4],al; inc word [0]
            "31c01f5bcf"        # xor ax,ax; pop ds; pop bx; iret
        )
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [(0x12100, c6), (0x50200, b'\x00\x00\x00\x00')],
            'keys': ('DEF SEG=&H500\r'
                     'POKE 0,&H12:POKE 1,&H34:POKE 2,&H56\r'
                     'BSAVE "BIN.DAT",0,3\r'
                     'POKE 0,0:POKE 1,0:POKE 2,0\r'
                     'BLOAD "BIN.DAT",&H10\r'
                     'PRINT PEEK(&H10);PEEK(&H11);PEEK(&H12)\r'),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 18  52  86 \nOk\n', output, repr(output))

    def test_chain_all_and_line(self):
        cfg = {
            'entry': 3, 'resident': True,
            'startup_command': 'PRINT 1',
            'disk_plain_basic': True,
            'disk_file_source': '10 PRINT X\n20 PRINT X+1:END\n',
            'seg0': {'0500': 16, '0501': 4},
            'keys': '10 X=99\r20 CHAIN "NEXT.BAS",20,ALL\rRUN\r',
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 100 \n', output, repr(output))

    def test_help_on_off_stop_syntax(self):
        cfg = {
            'entry': 3, 'resident': True,
            'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4},
            'keys': ('10 ON HELP GOSUB 100\r'
                     '20 HELP ON:HELP STOP:HELP OFF\r'
                     '30 PRINT "DONE":END\r'
                     '100 RETURN\rRUN\r'),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'DONE\nOk\n', output, repr(output))

    def test_dbl_math_elementary_precision(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True,
            'disk_file_source': ('10 PRINT SQR(2#);EXP(1#);LOG(2#)\n'
                                 '20 PRINT SIN(1#);COS(1#);TAN(1#);ATN(1#)\n'
                                 '30 END\n'),
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 1.414213562373095  2.718281828459045  .6931471805599453 \n', output, repr(output))
        self.assertIn(b' .8414709848078965  .5403023058681397  1.557407724654902  .7853981633974483 \n', output, repr(output))

    def test_dbl_math_ranges_and_errors(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True,
            'disk_file_source': ('10 PRINT EXP(-1#);LOG(10#);ATN(10#);ATN(-.5#)\n'
                                 '20 ON ERROR GOTO 100:A#=SQR(-1#)\n'
                                 '30 B#=LOG(0#):PRINT:END\n'
                                 '100 PRINT ERR;:RESUME NEXT\n'),
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' .3678794411714423  2.302585092994046  1.471127674303735 -.4636476090008061 \n', output, repr(output))
        self.assertIn(b' 5  5 \nM26-BASIC', output, repr(output))

    def test_disk_draw_extensions(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True,
            'disk_file_source': (
                '10 SCREEN 3:CLS\n'
                '20 DRAW "BM10,10C7W10,0;Q20,20"\n'
                '30 PRINT POINT(20,10);POINT(40,30);POINT(30,20);\n'
                '40 DRAW "BM100,10C7Z2T10,10"\n'
                '50 PRINT POINT(105,15);POINT(110,20);\n'
                '60 DRAW "BM200,10C5Y&HAAAA;R4BM220,10BNR4D4"\n'
                '70 PRINT POINT(200,10);POINT(201,10);POINT(221,10);POINT(220,14);\n'
                '80 DRAW "BM250,10C7Q10,10BM255,15P3,7"\n'
                '90 PRINT POINT(255,15);POINT(250,10)\n'
            ),
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 7  7  0  2  7  5  0  0  5  3  7 \nM26-BASIC', output, repr(output))

    def test_lof_loc_and_buffered_input(self):
        payload = b'A' * 200
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(payload).to_bytes(2, 'little') + payload),
                (0x03E02, len(payload).to_bytes(2, 'little')),
                (0x02E00, payload),
            ],
            'keys': (
                '10 OPEN "BIG.TXT" FOR INPUT AS #1\r'
                '20 PRINT LOF(1);LOC(1);\r'
                '30 C=0:WHILE NOT EOF(1):A$=INPUT$(1,#1):C=C+1:WEND\r'
                '40 PRINT LOC(1);C:CLOSE #1\r'
                'RUN\r'
            ),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 200  0  2  200 \nOk\n', output, repr(output))

    def test_type_command_with_paging(self):
        lines = ''.join(f'LINE {i:02d}\r\n' for i in range(1, 26)).encode('ascii')
        c6 = self._disk_io_c6_handler()
        for keys in ('TYPE "DOC.TXT"\r ', 'TYPE "DOC.TXT",N\r'):
            cfg = {
                'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
                'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
                'patches': [
                    (0x12100, c6),
                    (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(lines).to_bytes(2, 'little') + lines),
                ],
                'keys': keys,
            }
            with open(harness.BANK, 'rb') as file:
                _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
            self.assertIn(b'LINE 20\nLINE 21\n', output, repr(output))
            self.assertIn(b'LINE 25\nOk\n', output, repr(output))

    def test_type_variable_and_abort(self):
        lines = ''.join(f'LINE {i:02d}\r\n' for i in range(1, 26)).encode('ascii')
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(lines).to_bytes(2, 'little') + lines),
            ],
            'keys': (
                'TYPE=42:PRINT TYPE\r'
                'TYPE "DOC.TXT"\r'
                'q'
            ),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 42 \nOk\n', output, repr(output))
        self.assertIn(b'LINE 20\nOk\n', output, repr(output))
        self.assertNotIn(b'LINE 21', output, repr(output))

    def test_disk_io_errors(self):
        payload = b'FIRST\r\n'
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(payload).to_bytes(2, 'little') + payload),
            ],
            'keys': (
                '10 ON ERROR GOTO 200\r'
                '20 OPEN "DOC.TXT" FOR INPUT AS #1\r'
                '30 OPEN "DOC.TXT" FOR INPUT AS #1\r'
                '40 CLOSE #1:PRINT "OK":END\r'
                '200 PRINT ERR;:RESUME NEXT\r'
                'RUN\r'
            ),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 54 OK\nOk\n', output, repr(output))

    def test_draw_rotation_and_modifiers(self):
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'RUN "TEST"',
            'disk_plain_basic': True,
            'disk_file_source': (
                '10 SCREEN 3:CLS\n'
                '20 DRAW "BM100,100C7A2W10,0"\n'
                '30 PRINT POINT(90,100);POINT(110,100);\n'
                '40 DRAW "BM100,100C5A0BNQ10,10D5"\n'
                '50 PRINT POINT(110,110);POINT(100,105)\n'
            ),
            'seg0': {'0500': 16, '0501': 4},
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b' 7  0  0  5 \nM26-BASIC', output, repr(output))

    def test_compact_open_and_close_all(self):
        payload = b'ONE\r\nTWO\r\n'
        c6 = self._disk_io_c6_handler()
        cfg = {
            'entry': 3, 'resident': True, 'startup_command': 'PRINT 1',
            'seg0': {'0500': 16, '0501': 4, '0B0A': 0x00, '0B0B': 0x80},
            'patches': [
                (0x12100, c6),
                (0x50100, (0).to_bytes(2, 'little') + b'\x00\x00' + len(payload).to_bytes(2, 'little') + payload),
            ],
            'keys': (
                '10 OPEN "I",#1,"A.TXT":LINE INPUT #1,A$:PRINT A$;EOF(1)\r'
                '20 CLOSE\r'
                '30 OPEN "I",#2,"B.TXT":LINE INPUT #2,B$:PRINT B$;EOF(2)\r'
                '40 CLOSE\r'
                '50 OPEN "I",#1,"A.TXT":CLOSE:PRINT "REOPEN"\r'
                'RUN\r'
            ),
        }
        with open(harness.BANK, 'rb') as file:
            _, output = harness.run_cold(file.read(), harness.symbols(), cfg)
        self.assertIn(b'ONE 0 \nWO-1 \nREOPEN\nOk\n', output, repr(output))


if __name__ == '__main__':
    unittest.main()
