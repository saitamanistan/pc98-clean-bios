import argparse
import os
import struct
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui, QtWidgets
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console


def make_args(hdd1=None, hdd2=None):
    return argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                              hdd1=hdd1, hdd2=hdd2, mcp_port=0, no_mcp=True,
                              headless_smoke=True)


class GuiHddTest(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.win = back_console.BackConsoleWindow(make_args())
        self.win.timer.stop()

    def tearDown(self):
        self.win.close()

    def test_create_hdd_image_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "new")
            saved = self.win._create_hdd_image(path, 40)
            self.assertEqual(saved, path + ".hdi")
            size = os.path.getsize(saved)
            with open(saved, "rb") as fp:
                header = fp.read(0x20)
            self.assertEqual(struct.unpack_from("<I", header, 0x04)[0], 10)
            self.assertEqual(struct.unpack_from("<I", header, 0x08)[0], 4096)
            self.assertEqual(struct.unpack_from("<I", header, 0x0C)[0], size)
            self.assertEqual(struct.unpack_from("<I", header, 0x10)[0], 512)
            self.assertEqual(struct.unpack_from("<I", header, 0x14)[0], 17)
            self.assertEqual(struct.unpack_from("<I", header, 0x18)[0], 8)
            cylinders = struct.unpack_from("<I", header, 0x1C)[0]
            self.assertEqual(cylinders, 602)
            self.assertEqual(size, cylinders * 512 * 17 * 8 + 4096)

    def test_create_hdd_image_is_zero_filled_and_mountable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.win._create_hdd_image(os.path.join(tmp, "blank"), 20)
            with open(path, "rb") as fp:
                fp.seek(4096)
                self.assertEqual(fp.read(512), b"\x00" * 512)
                fp.seek(os.path.getsize(path) - 512)
                self.assertEqual(fp.read(512), b"\x00" * 512)
            self.assertEqual(
                self.win.lib.pc98_swap_media(self.win.machine, 3, path.encode()),
                0)

    def test_hdd_button_has_no_write_protect_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.win._create_hdd_image(os.path.join(tmp, "disk"), 20)
            win = back_console.BackConsoleWindow(make_args(hdd1=path))
            win.timer.stop()
            try:
                self.assertEqual(
                    win.btn_hdd1.text(), f"HDD1: {os.path.basename(path)}")
                self.assertNotIn("[WP]", win.btn_hdd1.text())
            finally:
                win.close()

    def test_hdd2_primary_slave_slot_and_mcp_swap(self):
        with tempfile.TemporaryDirectory() as tmp:
            hdd1 = self.win._create_hdd_image(os.path.join(tmp, "disk1"), 20)
            hdd2 = self.win._create_hdd_image(os.path.join(tmp, "disk2"), 20)
            win = back_console.BackConsoleWindow(make_args(hdd1=hdd1, hdd2=hdd2))
            win.timer.stop()
            try:
                self.assertEqual(win.btn_hdd1.text(),
                                 f"HDD1: {os.path.basename(hdd1)}")
                self.assertEqual(win.btn_hdd2.text(),
                                 f"HDD2: {os.path.basename(hdd2)}")
                self.assertTrue(win.cfg.ide_present)
                self.assertEqual(win.lib.pc98_port_in(win.machine, 0x430, 1), 0x01)
                # The slave answers IDENTIFY after the GUI mounted it.
                win.lib.pc98_port_out(win.machine, 0x64C, 0xF0, 1)
                self.assertEqual(win.lib.pc98_port_in(win.machine, 0x64E, 1) & 0x40, 0x40)
                win.lib.pc98_port_out(win.machine, 0x64E, 0xEC, 1)
                self.assertEqual(win.lib.pc98_port_in(win.machine, 0x64E, 1) & 0x08, 0x08)

                res = win.mcp_call_tool("pc98_swap_media", {"drive": 4, "path": None})
                self.assertTrue(res["ok"])
                self.assertEqual(win.btn_hdd2.text(), "HDD2: [None]")
                win.lib.pc98_port_out(win.machine, 0x64C, 0xF0, 1)
                self.assertEqual(win.lib.pc98_port_in(win.machine, 0x64E, 1) & 0xFF, 0xFF)
                win.lib.pc98_port_out(win.machine, 0x64C, 0xE0, 1)
                self.assertEqual(win.lib.pc98_port_in(win.machine, 0x64E, 1) & 0x40, 0x40)
            finally:
                win.close()

    def test_fdd_drives_stay_attached_without_media(self):
        import ctypes
        win = back_console.BackConsoleWindow(make_args())
        win.timer.stop()
        try:
            win.lib.pc98_fdc_get_drives_mask.argtypes = [ctypes.c_void_p]
            win.lib.pc98_fdc_get_drives_mask.restype = ctypes.c_uint32
            self.assertEqual(win.cfg.fd_drives_mask, 0x3)
            self.assertEqual(win.lib.pc98_fdc_get_drives_mask(win.machine), 0x3)
            for drive in (1, 2):
                res = win.mcp_call_tool("pc98_swap_media", {"drive": drive, "path": None})
                self.assertTrue(res["ok"])
                self.assertEqual(win.lib.pc98_fdc_get_drives_mask(win.machine), 0x3)
        finally:
            win.close()

    def test_create_hdd_menu_action(self):
        actions = {
            action.text().split("\t")[0]: action
            for action in self.win.findChildren(QtGui.QAction)
        }
        calls = []
        self.win._create_hdd_dialog = lambda: calls.append("create")
        actions["Create HDD Image..."].trigger()
        self.assertEqual(calls, ["create"])

    def test_create_hdd_dialog_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            dlg = back_console.CreateHddDialog(self.win, tmp)
            try:
                path, size = dlg.values()
                self.assertTrue(path.endswith(".hdi"))
                self.assertEqual(size, 40)
            finally:
                dlg.close()


if __name__ == "__main__":
    unittest.main()
