import argparse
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
        self.swapped = []

    def pc98_swap_media(self, _m, drive_id, path):
        self.swapped.append((drive_id, path.decode("utf-8") if path else None))
        return 0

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


class GuiLastMediaTest(unittest.TestCase):
    def _make_window(self, settings, fdd1=None, fdd2=None, hdd1=None, hdd2=None):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None,
            font=None,
            fdd1=fdd1,
            fdd2=fdd2,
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
        return win

    def test_saves_and_restores_mounted_media_and_last_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            fdd1 = os.path.join(tmp, "game.fdi")
            hdd1 = os.path.join(tmp, "dos.hdi")
            for p in (fdd1, hdd1):
                with open(p, "wb") as fp:
                    fp.write(b"\x00" * 16)

            s1 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win1 = self._make_window(s1, fdd1=fdd1, hdd1=hdd1)
            try:
                win1._last_media_dir = tmp
                win1._save_ui_settings()
            finally:
                win1.close()

            s2 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win2 = self._make_window(s2)
            try:
                self.assertEqual(win2._fdd1_path, fdd1)
                self.assertIsNone(win2._fdd2_path)
                self.assertEqual(win2._hdd1_path, hdd1)
                self.assertIsNone(win2._hdd2_path)
                self.assertEqual(win2.cfg.ide_present, 1)
                self.assertEqual(win2._last_media_dir, tmp)
            finally:
                win2.close()

    def test_cli_args_override_saved_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            old_fdd = os.path.join(tmp, "old.fdi")
            new_fdd = os.path.join(tmp, "new.fdi")
            for p in (old_fdd, new_fdd):
                with open(p, "wb") as fp:
                    fp.write(b"\x00" * 16)

            s = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            s.setValue("media/fdd1", old_fdd)
            s.sync()

            win = self._make_window(s, fdd1=new_fdd)
            try:
                self.assertEqual(win._fdd1_path, new_fdd)
            finally:
                win.close()

    def test_missing_or_ejected_media_is_not_restored(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            gone_fdd = os.path.join(tmp, "deleted.fdi")
            kept_fdd = os.path.join(tmp, "kept.fdi")
            with open(kept_fdd, "wb") as fp:
                fp.write(b"\x00" * 16)

            s1 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            s1.setValue("media/fdd1", gone_fdd)
            s1.setValue("media/fdd2", kept_fdd)
            s1.sync()

            win1 = self._make_window(s1)
            try:
                self.assertIsNone(win1._fdd1_path)
                self.assertEqual(win1._fdd2_path, kept_fdd)
                win1._fdd2_path = None
                win1._save_ui_settings()
            finally:
                win1.close()

            s2 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win2 = self._make_window(s2)
            try:
                self.assertIsNone(win2._fdd1_path)
                self.assertIsNone(win2._fdd2_path)
            finally:
                win2.close()

    def test_temp_extracted_archive_path_is_not_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            s1 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            win1 = self._make_window(s1)
            try:
                tmp_drv = win1._archive_session.make_drive_dir(1)
                extracted = os.path.join(tmp_drv, "disk.fdi")
                with open(extracted, "wb") as fp:
                    fp.write(b"\x00" * 16)
                win1._fdd1_path = extracted
                win1._save_ui_settings()
            finally:
                win1.close()

            s2 = QtCore.QSettings(ini, QtCore.QSettings.IniFormat)
            self.assertEqual(str(s2.value("media/fdd1", "", type=str)), "")


if __name__ == "__main__":
    unittest.main()
