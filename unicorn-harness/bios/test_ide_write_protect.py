import ctypes
import os
import tempfile
import unittest

from test_gui_core_abi import _load_lib


class IdeWriteProtectTest(unittest.TestCase):
    def test_pio_persist_and_protect(self):
        lib = _load_lib()
        lib.pc98_ide_set_write_protect.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.pc98_ide_set_write_protect.restype = ctypes.c_int
        lib.pc98_ide_get_write_protect.argtypes = [ctypes.c_void_p]
        lib.pc98_ide_get_write_protect.restype = ctypes.c_int
        machine = lib.pc98_create_standalone(None)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "disk.raw")
            with open(path, "wb") as f:
                f.write(bytes(2048))
            try:
                self.assertEqual(lib.pc98_swap_media(machine, 3, os.fsencode(path)), 0)
                self.assertEqual(lib.pc98_ide_get_write_protect(machine), 1)
                def pio(value):
                    for port, val in ((0x64c, 0xe0), (0x644, 1), (0x646, 1), (0x648, 0), (0x64a, 0), (0x64e, 0x30)):
                        lib.pc98_port_out(machine, port, val, 1)
                    if not lib.pc98_port_in(machine, 0x64e, 1) & 1:
                        for _ in range(256):
                            lib.pc98_port_out(machine, 0x640, value, 2)
                    return lib.pc98_port_in(machine, 0x64e, 1)
                self.assertTrue(pio(0x5a5a) & 1)
                self.assertEqual(lib.pc98_ide_set_write_protect(machine, 0), 0)
                self.assertFalse(pio(0x5a5a) & 1)
                self.assertEqual(lib.pc98_ide_set_write_protect(machine, 1), 0)
                self.assertTrue(pio(0xaaaa) & 1)
                self.assertEqual(lib.pc98_swap_media(machine, 3, None), 0)
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), bytes(512) + bytes([0x5a])*512 + bytes(1024))
                self.assertEqual(lib.pc98_swap_media(machine, 3, os.fsencode(path)), 0)
                self.assertEqual(lib.pc98_ide_get_write_protect(machine), 1)
            finally:
                lib.pc98_destroy(machine)


if __name__ == "__main__":
    unittest.main()
