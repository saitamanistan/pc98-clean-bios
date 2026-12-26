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
    def __init__(self, dirty=None, wp=None, save_rc=0):
        self.lock = threading.Lock()
        self.dirty = dict(dirty or {1: 0, 2: 0})
        self.wp = dict(wp or {1: 1, 2: 1})
        self.save_rc = save_rc
        self.saved = []

    def pc98_fdc_is_dirty_drive(self, _m, drive):
        return int(self.dirty.get(drive, 0))

    def pc98_fdc_get_write_protect_drive(self, _m, drive):
        return int(self.wp.get(drive, 1))

    def pc98_fdc_set_write_protect_drive(self, _m, drive, wp):
        self.wp[drive] = 1 if wp else 0

    def pc98_fdc_save_file_drive(self, _m, drive, path):
        self.saved.append((drive, path))
        if self.save_rc == 0:
            self.dirty[drive] = 0
        return self.save_rc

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

    def pc98_reset_cpu(self, _m):
        pass

    def __getattr__(self, _name):
        return lambda *args, **kwargs: 0


class GuiFddAutoSaveTest(unittest.TestCase):
    def _make_window(self, settings_path, headless_smoke=False):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None, hdd1=None, hdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=headless_smoke, opna=False,
        )
        fake_init = _FakeLib()
        with mock.patch.object(back_console, "load_core", return_value=fake_init), \
             mock.patch.object(back_console.BackConsoleWindow, "_load_initial_roms_and_media"):
            win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        win._settings = QtCore.QSettings(settings_path, QtCore.QSettings.IniFormat)
        return win

    def test_auto_save_defaults_on_and_persists_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            win = self._make_window(ini, headless_smoke=True)
            try:
                self.assertTrue(win.fdd_auto_save)
                self.assertTrue(win.act_fdd_auto_save.isChecked())

                win.act_fdd_auto_save.setChecked(False)
                self.assertFalse(win.fdd_auto_save)
                win._save_ui_settings()
            finally:
                win.close()

            win2 = self._make_window(ini, headless_smoke=True)
            try:
                win2._restore_ui_settings()
                self.assertFalse(win2.fdd_auto_save)
                self.assertFalse(win2.act_fdd_auto_save.isChecked())
            finally:
                win2.close()

    def test_periodic_tick_auto_saves_writable_dirty_fdd_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                fake = _FakeLib(dirty={1: 1, 2: 1}, wp={1: 0, 2: 1})
                win.machine = object()
                win.lib = fake

                # Force _tick_div to wrap to 0 on next _on_tick
                win._tick_div = 9
                with mock.patch.object(win, "_update_lamps"), \
                     mock.patch.object(win, "_refresh_opna_view"), \
                     mock.patch.object(win, "_refresh_heatmap"), \
                     mock.patch.object(win, "_update_status"), \
                     mock.patch.object(win, "_refresh_heatmap_hex"):
                    win._on_tick()

                self.assertEqual(fake.saved, [(1, None)])
                self.assertEqual(fake.dirty[1], 0)
                self.assertEqual(fake.dirty[2], 1)

                # When auto-save is disabled, _on_tick does not write
                fake.dirty[1] = 1
                win.act_fdd_auto_save.setChecked(False)
                win._tick_div = 9
                with mock.patch.object(win, "_update_lamps"), \
                     mock.patch.object(win, "_refresh_opna_view"), \
                     mock.patch.object(win, "_refresh_heatmap"), \
                     mock.patch.object(win, "_update_status"), \
                     mock.patch.object(win, "_refresh_heatmap_hex"):
                    win._on_tick()
                self.assertEqual(fake.saved, [(1, None)])
            finally:
                fake.dirty = {1: 0, 2: 0}
                win.close()

    def test_on_reset_auto_saves_without_prompt_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                fake = _FakeLib(dirty={1: 1, 2: 0}, wp={1: 0, 2: 1})
                win.machine = object()
                win.lib = fake
                win.act_fdd_auto_save.setChecked(True)

                with mock.patch.object(back_console.QtWidgets.QMessageBox, "question") as q_mock, \
                     mock.patch.object(win, "_load_initial_roms_and_media"), \
                     mock.patch.object(win, "_refresh_screen"), \
                     mock.patch.object(win, "_update_status"), \
                     mock.patch.object(win, "_refresh_debugger"), \
                     mock.patch.object(win, "_refresh_hex_dump"), \
                     mock.patch.object(win, "_refresh_disk_explorer"):
                    win.on_reset()
                    q_mock.assert_not_called()

                self.assertEqual(fake.saved, [(1, None)])
                self.assertEqual(fake.dirty[1], 0)
            finally:
                fake.dirty = {1: 0, 2: 0}
                win.close()

    def test_on_reset_prompts_and_respects_cancel_when_auto_save_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                orig_machine = object()
                fake = _FakeLib(dirty={1: 1, 2: 0}, wp={1: 0, 2: 1})
                win.machine = orig_machine
                win.lib = fake
                win.act_fdd_auto_save.setChecked(False)

                with mock.patch.object(
                    back_console.QtWidgets.QMessageBox,
                    "question",
                    return_value=QtWidgets.QMessageBox.Cancel,
                ) as q_mock:
                    win.on_reset()
                    q_mock.assert_called_once()

                self.assertIs(win.machine, orig_machine)
                self.assertEqual(fake.saved, [])

                with mock.patch.object(
                    back_console.QtWidgets.QMessageBox,
                    "question",
                    return_value=QtWidgets.QMessageBox.Yes,
                ) as q_mock, \
                     mock.patch.object(win, "_load_initial_roms_and_media"), \
                     mock.patch.object(win, "_refresh_screen"), \
                     mock.patch.object(win, "_update_status"), \
                     mock.patch.object(win, "_refresh_debugger"), \
                     mock.patch.object(win, "_refresh_hex_dump"), \
                     mock.patch.object(win, "_refresh_disk_explorer"):
                    win.on_reset()
                    q_mock.assert_called_once()

                self.assertEqual(fake.saved, [(1, None)])
            finally:
                fake.dirty = {1: 0, 2: 0}
                win.close()

    def test_on_reload_app_auto_saves_or_prompts_before_destroy(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                orig_machine = object()
                fake = _FakeLib(dirty={1: 1, 2: 0}, wp={1: 0, 2: 1})
                win.machine = orig_machine
                win.lib = fake

                # Auto-save OFF + Cancel -> must not destroy or execv
                win.act_fdd_auto_save.setChecked(False)
                with mock.patch.object(
                    back_console.QtWidgets.QMessageBox,
                    "question",
                    return_value=QtWidgets.QMessageBox.Cancel,
                ) as q_mock, \
                     mock.patch.object(back_console.os, "execv") as execv_mock:
                    win.on_reload_app()
                    q_mock.assert_called_once()
                    execv_mock.assert_not_called()
                self.assertIs(win.machine, orig_machine)
                self.assertEqual(fake.saved, [])

                # Auto-save ON -> saves without prompt before execv
                win.act_fdd_auto_save.setChecked(True)
                with mock.patch.object(back_console.QtWidgets.QMessageBox, "question") as q_mock, \
                     mock.patch.object(back_console.os, "execv") as execv_mock:
                    win.on_reload_app()
                    q_mock.assert_not_called()
                    execv_mock.assert_called_once()
                self.assertEqual(fake.saved, [(1, None)])
            finally:
                fake.dirty = {1: 0, 2: 0}
                win.close()


if __name__ == "__main__":
    unittest.main()
