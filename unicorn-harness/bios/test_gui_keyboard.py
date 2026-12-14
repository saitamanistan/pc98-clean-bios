import argparse
import ctypes
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui, QtWidgets
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console


class GuiKeyboardTest(unittest.TestCase):
    def test_modifier_combinations_and_indicators(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        events = []
        win._send_key = lambda sc, br: events.append((sc, br))
        try:
            buttons = {b.text(): b for b in win.findChildren(QtWidgets.QPushButton)}
            buttons["GRPH"].click()
            buttons["NFER"].click()
            buttons["GRPH"].click()
            self.assertEqual(events, [(0x73, 0), (0x51, 0), (0x51, 1), (0x73, 1)])
            events.clear()
            buttons["CAPS"].click()
            buttons["CAPS"].click()
            self.assertEqual(events, [(0x71, 0), (0x71, 1)])
            self.assertEqual(win._QT_TO_PC98[QtCore.Qt.Key_CapsLock], 0x71)
            for name, mask in (("SHIFT", 1), ("GRPH", 8), ("KANA", 4), ("CAPS", 2), ("CTRL", 16)):
                value = ctypes.c_uint8(mask)
                win.lib.pc98_mem_write(win.machine, 0x53a, ctypes.byref(value), 1)
                win._update_lamps()
                self.assertIn("#1f4d2e", buttons[name].styleSheet())
                for other in set(("SHIFT", "GRPH", "KANA", "CAPS", "CTRL")) - {name}:
                    self.assertNotIn("#1f4d2e", buttons[other].styleSheet())
            events.clear()
            def host(key, mods, release=False, text=""):
                kind = QtCore.QEvent.KeyRelease if release else QtCore.QEvent.KeyPress
                event = QtGui.QKeyEvent(kind, key, mods, text)
                self.assertTrue(win._handle_host_key(event, int(release)))
            host(QtCore.Qt.Key_Control, QtCore.Qt.ControlModifier)
            host(QtCore.Qt.Key_Alt, QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier)
            host(QtCore.Qt.Key_Alt, QtCore.Qt.ControlModifier, True)
            host(QtCore.Qt.Key_Control, QtCore.Qt.NoModifier, True)
            self.assertEqual(events, [(0x74, 0), (0x51, 0), (0x51, 1), (0x74, 1)])
            events.clear()
            host(QtCore.Qt.Key_Shift, QtCore.Qt.ShiftModifier)
            host(QtCore.Qt.Key_A, QtCore.Qt.ShiftModifier, text="A")
            host(QtCore.Qt.Key_A, QtCore.Qt.ShiftModifier, True, "A")
            host(QtCore.Qt.Key_Shift, QtCore.Qt.NoModifier, True)
            self.assertEqual(events, [(0x70, 0), (0x1d, 0), (0x1d, 1), (0x70, 1)])
            buttons["SHIFT"].click()
            self.assertTrue(buttons["SHIFT"].isChecked())
            events.clear()
            event = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_A,
                                    QtCore.Qt.NoModifier, "a")
            self.assertTrue(win._handle_host_key(event, 0))
            self.assertEqual(events, [(0x1d, 0)])
            win.on_reset()
            self.assertFalse(buttons["SHIFT"].isChecked())
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
