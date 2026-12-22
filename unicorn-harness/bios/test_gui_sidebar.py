import argparse
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console  # noqa: E402


class GuiSidebarTest(unittest.TestCase):
    def _make_window(self, settings_path):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        win._settings = QtCore.QSettings(settings_path, QtCore.QSettings.IniFormat)
        return win

    def test_sidebar_toggle_hides_and_restores_previous_docks(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                win.show()
                for d in win._all_docks():
                    d.hide()
                win.heatmap_dock.show()
                win.opna_dock.show()
                win._sync_side_panel_toggle()
                self.assertTrue(win.btn_side_panel.isChecked())
                self.assertTrue(win._act_side_panel.isChecked())
                self.assertEqual(win.btn_side_panel.text(), "Sidebar ▸")

                # Collapse all docked tabs via toolbar button
                win.btn_side_panel.click()
                self.assertFalse(win.btn_side_panel.isChecked())
                self.assertFalse(win._act_side_panel.isChecked())
                self.assertEqual(win.btn_side_panel.text(), "◂ Sidebar")
                for d in win._all_docks():
                    self.assertTrue(d.isHidden(), d.objectName())

                # Re-open restores only the previously open docks
                win.btn_side_panel.click()
                self.assertTrue(win.btn_side_panel.isChecked())
                self.assertFalse(win.heatmap_dock.isHidden())
                self.assertFalse(win.opna_dock.isHidden())
                self.assertTrue(win.gdc_dock.isHidden())
                self.assertTrue(win.hex_dock.isHidden())
            finally:
                win.close()

    def test_sidebar_state_persists_across_save_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            win = self._make_window(ini)
            try:
                win.show()
                for d in win._all_docks():
                    d.hide()
                win.gdc_dock.show()
                win._set_side_panel_visible(False)
                win._save_ui_settings()
            finally:
                win.close()

            win2 = self._make_window(ini)
            try:
                win2.show()
                win2._restore_ui_settings()
                self.assertFalse(win2.btn_side_panel.isChecked())
                self.assertTrue(win2.gdc_dock.isHidden())
                win2._set_side_panel_visible(True)
                self.assertFalse(win2.gdc_dock.isHidden())
                self.assertTrue(win2.opna_dock.isHidden())
            finally:
                win2.close()

    def test_keys_dock_is_movable_closable_and_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            win = self._make_window(ini)
            try:
                win.show()
                self.assertIsInstance(win.keys_dock, QtWidgets.QDockWidget)
                self.assertEqual(win.dockWidgetArea(win.keys_dock), QtCore.Qt.BottomDockWidgetArea)
                self.assertEqual(win.keys_dock.allowedAreas(), QtCore.Qt.AllDockWidgetAreas)
                self.assertTrue(
                    bool(win.keys_dock.features() & QtWidgets.QDockWidget.DockWidgetVerticalTitleBar)
                )
                # Closing the right sidebar does not hide the Keys dock
                win._set_side_panel_visible(False)
                self.assertFalse(win.keys_dock.isHidden())
                # Closing Keys dock directly persists across restart
                win.keys_dock.hide()
                win._save_ui_settings()
            finally:
                win.close()

            win2 = self._make_window(ini)
            try:
                win2.show()
                win2._restore_ui_settings()
                self.assertTrue(win2.keys_dock.isHidden())
                win2.keys_dock.toggleViewAction().trigger()
                self.assertFalse(win2.keys_dock.isHidden())
            finally:
                win2.close()

    def test_dock_tabs_have_close_buttons_and_layer_tabs_do_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            win = self._make_window(os.path.join(tmp, "ui.ini"))
            try:
                win.show()
                win._reset_dock_tabs()
                QtWidgets.QApplication.processEvents()
                win._install_dock_tab_close_buttons()
                dock_bars = [
                    tb for tb in win.findChildren(QtWidgets.QTabBar, options=QtCore.Qt.FindDirectChildrenOnly)
                    if tb is not win.layer_tabs and tb.count() > 0
                ]
                self.assertTrue(dock_bars, "expected at least one dock QTabBar")
                tb = dock_bars[0]
                self.assertGreaterEqual(tb.count(), 1)
                target_btn = None
                target_title = None
                for i in range(tb.count()):
                    btn = tb.tabButton(i, QtWidgets.QTabBar.RightSide)
                    self.assertIsNotNone(btn, f"missing close button on tab {tb.tabText(i)}")
                    self.assertEqual(btn.objectName(), "DockTabCloseBtn")
                    if tb.tabText(i) == "HEX Dump":
                        target_btn = btn
                        target_title = tb.tabText(i)
                self.assertIsNotNone(target_btn, "HEX Dump tab not found")
                target_btn.click()
                self.assertTrue(win.hex_dock.isHidden(), f"{target_title} should be closed")
                for i in range(win.layer_tabs.count()):
                    self.assertIsNone(win.layer_tabs.tabButton(i, QtWidgets.QTabBar.RightSide))
            finally:
                win.close()

    def test_memory_hex_dump_toggle_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "ui.ini")
            win = self._make_window(ini)
            try:
                win.show()
                win.heatmap_dock.show()
                self.assertTrue(win.btn_heatmap_hex_toggle.isChecked())
                self.assertEqual(win.btn_heatmap_hex_toggle.text(), "HEX ▾")
                self.assertFalse(win.heatmap_hex_view.isHidden())
                win.btn_heatmap_hex_toggle.click()
                self.assertFalse(win.btn_heatmap_hex_toggle.isChecked())
                self.assertEqual(win.btn_heatmap_hex_toggle.text(), "HEX ▸")
                self.assertTrue(win.heatmap_hex_view.isHidden())
                self.assertTrue(win._btn_heatmap_hprev.isHidden())
                self.assertTrue(win._btn_heatmap_hnext.isHidden())
                win._save_ui_settings()
            finally:
                win.close()

            win2 = self._make_window(ini)
            try:
                win2.show()
                win2.heatmap_dock.show()
                win2._restore_ui_settings()
                self.assertFalse(win2.btn_heatmap_hex_toggle.isChecked())
                self.assertTrue(win2.heatmap_hex_view.isHidden())
                win2.btn_heatmap_hex_toggle.click()
                self.assertFalse(win2.heatmap_hex_view.isHidden())
            finally:
                win2.close()


if __name__ == "__main__":
    unittest.main()
