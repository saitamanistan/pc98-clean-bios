import ctypes
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets

GUI_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "gui"))
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)

import back_console as bc


class _FakeDipswLib:
    def __init__(self):
        self.dipsw = [0x3E, 0x73, 0x7B]
        self.memsw = [0x48, 0x05, 0x04, 0x08, 0x01, 0x00, 0x00, 0x6E]
        self.calls = []

    def pc98_set_dipsw(self, machine, arr):
        vals = [int(arr[0]) & 0xFF, int(arr[1]) & 0xFF, int(arr[2]) & 0xFF]
        self.dipsw = vals
        self.calls.append(tuple(vals))

    def pc98_get_dipsw(self, machine, arr):
        for i in range(3):
            arr[i] = self.dipsw[i]

    def pc98_set_memsw(self, machine, arr):
        self.memsw = [int(arr[i]) & 0xFF for i in range(8)]

    def pc98_get_memsw(self, machine, arr):
        for i in range(8):
            arr[i] = self.memsw[i]


class GuiDipswTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _make_win(self):
        win = bc.BackConsoleWindow.__new__(bc.BackConsoleWindow)
        QtWidgets.QMainWindow.__init__(win)
        win.dipsw = [0x3E, 0x73, 0x7B]
        win.lib = _FakeDipswLib()
        win.machine = object()
        win._settings = QtCore.QSettings(
            os.path.join(os.path.dirname(__file__), "_test_dipsw_tmp.ini"),
            QtCore.QSettings.IniFormat,
        )
        win._settings.clear()
        return win

    def tearDown(self):
        tmp = os.path.join(os.path.dirname(__file__), "_test_dipsw_tmp.ini")
        if os.path.exists(tmp):
            os.remove(tmp)

    def test_dipsw_dialog_toggle_sw2_5_and_apply(self):
        win = self._make_win()
        dlg = bc.DipSwitchDialog(win.dipsw, parent=win)
        # SW2-5 is bank 1, bit 4 (0x10). Default 0x73 has bit 4 = 1 (OFF).
        cb_sw2_5 = dlg._checkboxes[1][4]
        self.assertFalse(cb_sw2_5.isChecked())
        cb_sw2_5.setChecked(True)
        vals = dlg.values()
        self.assertEqual(vals, [0x3E, 0x63, 0x7B])
        dlg.deleteLater()

    def test_dipsw_defaults_button_restores_np21w_defaults(self):
        win = self._make_win()
        dlg = bc.DipSwitchDialog([0xFF, 0x00, 0xAA], parent=win)
        dlg._reset_defaults()
        self.assertEqual(dlg.values(), [0x3E, 0x73, 0x7B])
        dlg.deleteLater()

    def test_set_dipsw_updates_core_and_settings(self):
        win = self._make_win()
        win._set_dipsw([0x3E, 0x63, 0x7B])
        self.assertEqual(win.dipsw, [0x3E, 0x63, 0x7B])
        self.assertEqual(win.lib.dipsw, [0x3E, 0x63, 0x7B])
        self.assertEqual(win._settings.value("hardware/dipsw"), "3e,63,7b")

    def test_parse_dipsw_string_handles_valid_and_invalid(self):
        self.assertEqual(bc._parse_dipsw("3e,63,7b"), [0x3E, 0x63, 0x7B])
        self.assertEqual(bc._parse_dipsw("invalid"), [0x3E, 0x73, 0x7B])
        self.assertEqual(bc._parse_dipsw(""), [0x3E, 0x73, 0x7B])

    def test_parse_memsw_and_roundtrip(self):
        self.assertEqual(
            bc._parse_memsw("48,05,04,08,01,10,20,6e"),
            [0x48, 0x05, 0x04, 0x08, 0x01, 0x10, 0x20, 0x6E],
        )
        self.assertIsNone(bc._parse_memsw("invalid"))
        win = self._make_win()
        win.memsw = [0x48, 0x05, 0x04, 0x08, 0x01, 0x10, 0x20, 0x6E]
        win._apply_memsw_to_machine()
        self.assertEqual(
            win._read_memsw_from_machine(),
            [0x48, 0x05, 0x04, 0x08, 0x01, 0x10, 0x20, 0x6E],
        )


if __name__ == "__main__":
    unittest.main()
