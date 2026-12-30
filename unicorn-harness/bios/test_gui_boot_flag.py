import argparse
import ctypes
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console  # noqa: E402


class _FakeLib:
    def __init__(self):
        self.lock = threading.Lock()
        self.mem_writes = []
        self.swapped = []
        self.reset_count = 0

    def pc98_swap_media(self, _m, drive_id, path):
        self.swapped.append((drive_id, path.decode("utf-8") if path else None))
        return 0

    def pc98_mem_write(self, _m, phys, buf, size):
        raw = ctypes.string_at(buf, size)
        self.mem_writes.append((phys, raw))
        return 0

    def pc98_reset_cpu(self, _m):
        self.reset_count += 1

    def set_machine(self, _m):
        pass

    def pc98_destroy(self, _m):
        pass

    def pc98_create_standalone(self, _cfg):
        return object()

    def pc98_serial_dump_enable(self, _m, _en):
        pass

    def pc98_get_access_counters(self, _m, _out):
        pass

    def pc98_fdc_is_dirty_drive(self, _m, _d):
        return 0

    def pc98_fdc_get_write_protect_drive(self, _m, _d):
        return 1

    def __getattr__(self, _name):
        return lambda *args, **kwargs: 0


class GuiBootFlagTest(unittest.TestCase):
    def _make_window(self, settings, fdd1=None, hdd1=None, hdd2=None):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None,
            font=None,
            fdd1=fdd1,
            fdd2=None,
            hdd1=hdd1,
            hdd2=hdd2,
            mcp_port=0,
            no_mcp=True,
            headless_smoke=True,
            opna=False,
            settings=settings,
        )
        fake = _FakeLib()
        with mock.patch.object(back_console, "load_core", return_value=fake), \
             mock.patch.object(back_console.BackConsoleWindow, "_load_initial_roms_and_media"):
            win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        return win, fake

    def test_boot_flag_sets_04d0_and_updates_button_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            fdd1 = os.path.join(tmp, "game.fdi")
            hdd1 = os.path.join(tmp, "dos.hdi")
            for p in (fdd1, hdd1):
                with open(p, "wb") as fp:
                    fp.write(b"\x00" * 16)

            s = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win, fake = self._make_window(s, fdd1=fdd1, hdd1=hdd1)
            try:
                self.assertIsNone(win._boot_drive)
                self.assertEqual(win.btn_hdd1.text(), "HDD1: dos.hdi")
                self.assertNotIn("[BOOT]", win.btn_fdd1.text())

                # Set BOOT flag on HDD1
                win._set_boot_drive("hdd1")
                self.assertEqual(win._boot_drive, "hdd1")
                self.assertEqual(win.btn_hdd1.text(), "HDD1: dos.hdi [BOOT]")
                self.assertNotIn("[BOOT]", win.btn_fdd1.text())
                self.assertEqual(fake.mem_writes[-1], (0x04D0, b"\x02"))

                # Soft reset must re-apply 0x04D0
                fake.mem_writes.clear()
                win.on_soft_reset()
                self.assertEqual(fake.mem_writes[-1], (0x04D0, b"\x02"))

                # Move BOOT flag to FDD1 (exclusive)
                win._set_boot_drive("fdd1")
                self.assertEqual(win._boot_drive, "fdd1")
                self.assertEqual(win.btn_hdd1.text(), "HDD1: dos.hdi")
                self.assertIn("[BOOT]", win.btn_fdd1.text())
                self.assertEqual(fake.mem_writes[-1], (0x04D0, b"\x01"))

                # Clear BOOT flag (back to Auto)
                win._set_boot_drive(None)
                self.assertIsNone(win._boot_drive)
                self.assertNotIn("[BOOT]", win.btn_hdd1.text())
                self.assertNotIn("[BOOT]", win.btn_fdd1.text())
                self.assertEqual(fake.mem_writes[-1], (0x04D0, b"\x00"))
            finally:
                win.close()

    def test_boot_flag_persists_in_settings_and_applies_on_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            fdd1 = os.path.join(tmp, "game.fdi")
            hdd1 = os.path.join(tmp, "dos.hdi")
            for p in (fdd1, hdd1):
                with open(p, "wb") as fp:
                    fp.write(b"\x00" * 16)

            s1 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win1, _ = self._make_window(s1, fdd1=fdd1, hdd1=hdd1)
            try:
                win1._set_boot_drive("hdd1")
                win1._save_ui_settings()
            finally:
                win1.close()

            s2 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win2, fake2 = self._make_window(s2)
            try:
                self.assertEqual(win2._boot_drive, "hdd1")
                self.assertEqual(win2.btn_hdd1.text(), "HDD1: dos.hdi [BOOT]")
                fake2.mem_writes.clear()
                win2._apply_boot_drive_request()
                self.assertEqual(fake2.mem_writes[-1], (0x04D0, b"\x02"))
            finally:
                win2.close()

    def test_hdd_and_fdd_menus_expose_boot_flag_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            hdd1 = os.path.join(tmp, "dos.hdi")
            fdd1 = os.path.join(tmp, "game.fdi")
            for p in (fdd1, hdd1):
                with open(p, "wb") as fp:
                    fp.write(b"\x00" * 16)

            s = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win, _ = self._make_window(s, fdd1=fdd1, hdd1=hdd1)
            try:
                captured = {}

                def _run_menu(menu_fn, chooser):
                    real_menu = QtWidgets.QMenu
                    created = []

                    class _StubMenu(real_menu):
                        def exec(self_menu, _pos):
                            created.extend(a for a in self_menu.actions() if not a.isSeparator())
                            return chooser(self_menu)

                    with mock.patch.object(back_console.QtWidgets, "QMenu", _StubMenu):
                        menu_fn()
                    return created

                def choose_boot(menu_self):
                    for a in menu_self.actions():
                        if "BOOT" in a.text():
                            a.setChecked(not a.isChecked())
                            return a
                    return None

                actions = _run_menu(lambda: win._hdd_menu(3, win.btn_hdd1, "HDD1"), choose_boot)
                self.assertTrue(any("BOOT" in a.text() for a in actions))
                self.assertEqual(win._boot_drive, "hdd1")

                _run_menu(lambda: win._hdd_menu(3, win.btn_hdd1, "HDD1"), choose_boot)
                self.assertIsNone(win._boot_drive)

                actions = _run_menu(lambda: win._fdd_menu(1, win.btn_fdd1, "FDD1"), choose_boot)
                self.assertTrue(any("BOOT" in a.text() for a in actions))
                self.assertEqual(win._boot_drive, "fdd1")
            finally:
                win.close()

    def test_ejecting_boot_drive_clears_boot_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            hdd1 = os.path.join(tmp, "dos.hdi")
            with open(hdd1, "wb") as fp:
                fp.write(b"\x00" * 16)

            s = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win, _ = self._make_window(s, hdd1=hdd1)
            try:
                win._set_boot_drive("hdd1")
                real_menu = QtWidgets.QMenu

                class _StubMenu(real_menu):
                    def exec(self_menu, _pos):
                        for a in self_menu.actions():
                            if a.text() == "Unmount":
                                return a
                        return None

                with mock.patch.object(back_console.QtWidgets, "QMenu", _StubMenu):
                    win._hdd_menu(3, win.btn_hdd1, "HDD1")
                self.assertIsNone(win._hdd1_path)
                self.assertIsNone(win._boot_drive)
                self.assertEqual(win.btn_hdd1.text(), "HDD1: [None]")
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
