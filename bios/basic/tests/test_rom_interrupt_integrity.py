#!/usr/bin/env python3
"""IRQ injection must not overwrite unrelated guest RAM."""

import ctypes
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "unicorn-harness", "basic"))
from rom_serial_test import load_banks, make_machine  # noqa: E402


class InterruptMemoryTests(unittest.TestCase):
    def test_keyboard_interrupt_waits_for_interrupt_enable(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            if not hasattr(machine, "_lib"):
                self.skipTest("C machine memory inspection is unavailable")
            machine.start()
            lib = machine._lib
            lib.gr_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                         ctypes.c_char_p, ctypes.c_uint32]
            lib.gr_mem_write.restype = None
            # CLI; HLT; STI; HLT. The injected IRQ handler sets a marker.
            lib.gr_mem_write(machine._sess, 0x50000, b"\xfa\xf4\xfb\xf4", 4)
            handler = bytes.fromhex("50 1e 31 c0 8e d8 c6 06 00 03 01 1f 58 cf")
            lib.gr_mem_write(machine._sess, 0x50100, handler, len(handler))
            lib.gr_mem_write(machine._sess, 0x24, b"\x00\x01\x00\x50", 4)
            lib.gr_mem_write(machine._sess, 0x300, b"\0", 1)
            lib.gr_run_at(machine._sess, 0x5000, 0, 20)
            lib.gr_type_makes(machine._sess, b"\x1c", 1, 0)
            marker = ctypes.create_string_buffer(1)
            lib.gr_mem_read(machine._sess, 0x300, marker, 1)
            self.assertEqual(marker.raw, b"\0")
            machine.run_slice(1)
            machine.run_slice(1)
            lib.gr_mem_read(machine._sess, 0x300, marker, 1)
            self.assertEqual(marker.raw, b"\x01")
        finally:
            machine.close()

    def test_keyboard_interrupt_preserves_unrelated_guest_memory(self):
        machine = make_machine(load_banks(os.path.join(ROOT, "dist", "banks")))
        try:
            if not hasattr(machine, "_lib"):
                self.skipTest("C machine memory inspection is unavailable")
            machine.start()
            lib = machine._lib
            lib.gr_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                         ctypes.c_char_p, ctypes.c_uint32]
            lib.gr_mem_write.restype = None
            areas = [(0x8000, b"ABCDEF"), (0x87fe0, bytes(range(32)))]
            for address, payload in areas:
                lib.gr_mem_write(machine._sess, address, payload, len(payload))
            machine.kbd_rx.append(0x1c)
            machine.inject_irq1()
            for address, expected in areas:
                actual = ctypes.create_string_buffer(len(expected))
                lib.gr_mem_read(machine._sess, address, actual, len(expected))
                self.assertEqual(actual.raw, expected, hex(address))
        finally:
            machine.close()


if __name__ == "__main__":
    unittest.main()
