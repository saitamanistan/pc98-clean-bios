"""Tests for bundled Terminus TTF font registration and Memory HEX alignment (#401)."""
import argparse
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

GUI_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "gui")
)
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)

from PySide6 import QtCore, QtGui, QtWidgets
import back_console


class TerminusFontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _make_window(self, settings_path):
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        win._settings = QtCore.QSettings(settings_path, QtCore.QSettings.IniFormat)
        return win

    def test_bundled_font_files_and_license_exist(self):
        fonts_dir = os.path.join(GUI_DIR, "fonts")
        for name in (
            "TerminusTTF-4.49.3.ttf",
            "TerminusTTF-Bold-4.49.3.ttf",
            "OFL.txt",
        ):
            path = os.path.join(fonts_dir, name)
            self.assertTrue(os.path.isfile(path), f"missing {path}")
            self.assertGreater(os.path.getsize(path), 0)

    def test_load_bundled_fonts_registers_terminus(self):
        family = back_console._load_bundled_fonts()
        self.assertEqual(family, "Terminus (TTF)")
        self.assertIn("Terminus (TTF)", QtGui.QFontDatabase.families())

    def test_fixed_style_prefers_terminus(self):
        self.assertIn('"Terminus (TTF)"', back_console._FIXED_STYLE)

    def test_memory_hex_views_use_terminus_nowrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                for attr in ("hex_view", "heatmap_hex_view"):
                    view = getattr(win, attr)
                    self.assertEqual(view.lineWrapMode(), QtWidgets.QPlainTextEdit.NoWrap, attr)
                    self.assertEqual(view.font().family(), "Terminus (TTF)", attr)
                    self.assertTrue(view.font().fixedPitch(), attr)
                    self.assertIn('"Terminus (TTF)"', view.styleSheet(), attr)
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
