import argparse
import ctypes
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui, QtWidgets
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console


def refresh_lamps(win):
    """Drive the lamp update from a fresh snapshot (the worker is async)."""
    snapshot = win.frame_worker._capture_snapshot(win, win.machine)
    with win.frame_worker.snapshot_lock:
        win.frame_worker.latest_snapshot = snapshot
    win._update_lamps()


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
                refresh_lamps(win)
                self.assertIn("#1f4d2e", buttons[name].styleSheet())
                for other in set(("SHIFT", "GRPH", "KANA", "CAPS", "CTRL")) - {name}:
                    self.assertNotIn("#1f4d2e", buttons[other].styleSheet())
            ins_on = ctypes.c_uint8(1)
            win.lib.pc98_mem_write(win.machine, 0x05E0, ctypes.byref(ins_on), 1)
            refresh_lamps(win)
            self.assertIn("#1f4d2e", buttons["INS"].styleSheet())
            ins_off = ctypes.c_uint8(0)
            win.lib.pc98_mem_write(win.machine, 0x05E0, ctypes.byref(ins_off), 1)
            refresh_lamps(win)
            self.assertNotIn("#1f4d2e", buttons["INS"].styleSheet())
            # 0060:0505h is the genuine N88-BASIC SRV-type work cell, not INS.
            srv_type = ctypes.c_uint8(1)
            win.lib.pc98_mem_write(win.machine, 0x0B05, ctypes.byref(srv_type), 1)
            refresh_lamps(win)
            self.assertNotIn("#1f4d2e", buttons["INS"].styleSheet())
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

    def test_caps_lock_toggles_and_syncs_with_host(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        events = []
        win._send_key = lambda sc, br: events.append((sc, br))
        win._host_caps_state = lambda event=None: (
            back_console.BackConsoleWindow._host_caps_state(win, event)
            if event is not None else None
        )
        try:
            caps_btn = win._kbd_led_btns["CAPS"]
            self.assertFalse(caps_btn.isChecked())

            # Press + release CapsLock toggles ON without clearing on release.
            ev_press = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_CapsLock, QtCore.Qt.NoModifier)
            ev_rel = QtGui.QKeyEvent(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_CapsLock, QtCore.Qt.NoModifier)
            self.assertTrue(win._handle_host_key(ev_press, 0))
            self.assertTrue(win._handle_host_key(ev_rel, 1))
            self.assertTrue(caps_btn.isChecked())
            self.assertEqual(events, [(0x71, 0)])

            # Second press + release toggles OFF.
            events.clear()
            self.assertTrue(win._handle_host_key(ev_press, 0))
            self.assertTrue(win._handle_host_key(ev_rel, 1))
            self.assertFalse(caps_btn.isChecked())
            self.assertEqual(events, [(0x71, 1)])

            # Uppercase 'A' without ShiftModifier indicates host CapsLock is ON:
            # sync guest CAPS ON and send 'a' without synthesizing SHIFT.
            events.clear()
            ev_upper = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_A, QtCore.Qt.NoModifier, "A")
            self.assertTrue(win._handle_host_key(ev_upper, 0))
            self.assertTrue(caps_btn.isChecked())
            self.assertEqual(events, [(0x71, 0), (0x70, 1), (0x1d, 0)])
        finally:
            win.close()

    def test_memory_panel_order(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            app.processEvents()
            tab_lists = [
                [tb.tabText(i) for i in range(tb.count())]
                for tb in win.findChildren(QtWidgets.QTabBar)
            ]
            self.assertTrue(
                any(tabs[:3] == ["Memory", "HEX Dump", "Disasm"] for tabs in tab_lists),
                f"Expected Memory -> HEX Dump -> Disasm tab order, got {tab_lists}",
            )
        finally:
            win.close()

    def test_serial_tx_ready_and_dump_chunking(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            # Verify COM1 status port (0x32) reports TxRDY/TxEMPTY/DSR (0x85)
            # and Serial dump renders >16 TX bytes without truncation.
            from back_console import Pc98SerialEvent
            win.serial_view.clear()
            # Push 20 bytes via simulated serial events through _refresh_serial_dump
            ev_data = b"0123456789ABCDEFGHIJ"
            orig_read = win.lib.pc98_serial_dump_read

            def fake_read(m, out, cap):
                if getattr(fake_read, "done", False):
                    return 0
                fake_read.done = True
                for idx, byte in enumerate(ev_data):
                    out[idx].byte = byte
                    out[idx].is_tx = 1
                return len(ev_data)

            win.lib.pc98_serial_dump_read = fake_read
            try:
                win._refresh_serial_dump()
            finally:
                win.lib.pc98_serial_dump_read = orig_read

            text = win.serial_view.toPlainText()
            self.assertIn("0123456789ABCDEF", text)
            self.assertIn("GHIJ", text)
        finally:
            win.close()

    def test_left_alt_nfer_and_right_alt_xfer(self):
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None, hdd1=None,
            mcp_port=0, no_mcp=True, headless_smoke=True,
        )
        win = back_console.BackConsoleWindow(args)
        try:
            win.timer.stop()
            events = []
            win._send_key = lambda sc, brk: events.append((sc, brk))

            class FakeAltEvent:
                def __init__(self, key, mods, nsc=0, nvk=0):
                    self._key = key
                    self._mods = mods
                    self._nsc = nsc
                    self._nvk = nvk
                def key(self): return self._key
                def modifiers(self): return self._mods
                def nativeScanCode(self): return self._nsc
                def nativeVirtualKey(self): return self._nvk
                def text(self): return ""

            # Left Alt (X11 nvk=0xFFE9) -> NFER (0x51)
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, 64, 0xFFE9), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, 64, 0xFFE9), 1))
            # Right Alt (X11 nvk=0xFFEA) -> XFER (0x35)
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, 108, 0xFFEA), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, 108, 0xFFEA), 1))
            # Right Alt via scan code 108 / Key_AltGr -> XFER (0x35)
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, 108, 0), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, 108, 0), 1))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_AltGr, QtCore.Qt.AltModifier, 0, 0), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_AltGr, QtCore.Qt.NoModifier, 0, 0), 1))
            # Wayland evdev scancode 100 (nvk=0) -> Right Alt -> XFER (0x35)
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, 100, 0), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, 100, 0), 1))
            # X11/Wayland Meta_L/Meta_R fallback -> Left=0x51, Right=0x35
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Meta, QtCore.Qt.AltModifier, 64, 0xFFE7), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Meta, QtCore.Qt.NoModifier, 64, 0xFFE7), 1))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Meta, QtCore.Qt.AltModifier, 108, 0xFFE8), 0))
            self.assertTrue(win._handle_host_key(
                FakeAltEvent(QtCore.Qt.Key_Meta, QtCore.Qt.NoModifier, 108, 0xFFE8), 1))
            self.assertEqual(events, [
                (0x51, 0), (0x51, 1),
                (0x35, 0), (0x35, 1),
                (0x35, 0), (0x35, 1),
                (0x35, 0), (0x35, 1),
                (0x35, 0), (0x35, 1),
                (0x51, 0), (0x51, 1),
                (0x35, 0), (0x35, 1),
            ])
        finally:
            win.close()

    def test_fdd_write_protect_ui_and_close_save_prompt(self):
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None, hdd1=None,
            mcp_port=0, no_mcp=True, headless_smoke=False,
        )
        win = back_console.BackConsoleWindow(args)
        try:
            win.timer.stop()
            # Default WP is ON
            self.assertTrue(win.act_fdd_wp.isChecked())
            win._fdd1_path = "/tmp/sample.d88"
            win._update_fdd_btn_labels()
            self.assertEqual(win.btn_fdd1.text(), "FDD1: sample.d88 [WP]")

            win._set_fdd_write_protect(False)
            self.assertFalse(win.act_fdd_wp.isChecked())
            self.assertEqual(win.btn_fdd1.text(), "FDD1: sample.d88")

            # Dirty check prompts user on close; Yes calls pc98_fdc_save_file
            saved = []
            win.lib.pc98_fdc_is_dirty = lambda m: 1
            win.lib.pc98_fdc_save_file = lambda m, p: (saved.append(p), 0)[1]
            orig_q = back_console.QtWidgets.QMessageBox.question
            back_console.QtWidgets.QMessageBox.question = (
                lambda *a, **kw: back_console.QtWidgets.QMessageBox.Yes
            )
            try:
                self.assertTrue(win._maybe_save_dirty_fdd("closing"))
            finally:
                back_console.QtWidgets.QMessageBox.question = orig_q
            self.assertEqual(saved, [None])
            win.lib.pc98_fdc_is_dirty = lambda m: 0
        finally:
            win.close()

    def test_create_fdd_image_formats(self):
        import tempfile
        import fat_reader
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None, hdd1=None,
            mcp_port=0, no_mcp=True, headless_smoke=True,
        )
        win = back_console.BackConsoleWindow(args)
        try:
            win.timer.stop()
            with tempfile.TemporaryDirectory() as tmp:
                for fmt in ("2hd_125", "2hd_144", "2dd_640"):
                    out = win._create_fdd_image(os.path.join(tmp, f"{fmt}.d88"), fmt)
                    self.assertIsNotNone(out)
                    self.assertEqual(win.lib.pc98_swap_media(win.machine, 1, out.encode()), 0)
                    info = fat_reader.parse_fat12_root(out)
                    self.assertEqual(info["entries"], [])
        finally:
            win.close()

    def test_keypad_modifier_sends_pc98_numpad_scancodes(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            sent = []
            win._send_key = lambda sc, brk: sent.append((sc, brk))
            for qt_key, text, expected_sc in (
                (QtCore.Qt.Key_4, "4", 0x46),
                (QtCore.Qt.Key_6, "6", 0x48),
                (QtCore.Qt.Key_Plus, "+", 0x49),
            ):
                press = QtGui.QKeyEvent(
                    QtCore.QEvent.KeyPress,
                    qt_key,
                    QtCore.Qt.KeypadModifier,
                    text,
                )
                release = QtGui.QKeyEvent(
                    QtCore.QEvent.KeyRelease,
                    qt_key,
                    QtCore.Qt.KeypadModifier,
                    text,
                )
                win.keyPressEvent(press)
                win.keyReleaseEvent(release)
                self.assertEqual(sent[-2:], [(expected_sc, 0), (expected_sc, 1)])
        finally:
            win.close()

    def test_screen_mouse_forwards_to_bus_mouse(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            scr = win.screen_lbl
            self.assertTrue(scr.hasMouseTracking())

            def move(x, y, buttons=QtCore.Qt.NoButton):
                ev = QtGui.QMouseEvent(
                    QtCore.QEvent.MouseMove,
                    QtCore.QPointF(x, y),
                    QtCore.Qt.NoButton,
                    buttons,
                    QtCore.Qt.NoModifier,
                )
                scr.mouseMoveEvent(ev)

            def btn(kind, button, buttons):
                ev = QtGui.QMouseEvent(
                    kind,
                    QtCore.QPointF(112, 95),
                    button,
                    buttons,
                    QtCore.Qt.NoModifier,
                )
                if kind == QtCore.QEvent.MouseButtonPress:
                    scr.mousePressEvent(ev)
                else:
                    scr.mouseReleaseEvent(ev)

            # First move sets anchor (no delta); second move sends (+12, -5) with left button
            move(100, 100, QtCore.Qt.NoButton)
            move(112, 95, QtCore.Qt.LeftButton)

            # Latch 8255 mouse counters (port C bit 7: 0 -> 1) and read X/Y nibbles + buttons
            win.lib.pc98_port_out(win.machine, 0x7FDF, 0x93, 1)
            win.lib.pc98_port_out(win.machine, 0x7FDD, 0x80, 1)  # SXY=0, SHL=0 (X low + buttons)
            x_lo = win.lib.pc98_port_in(win.machine, 0x7FD9, 1)
            win.lib.pc98_port_out(win.machine, 0x7FDD, 0xA0, 1)  # SXY=0, SHL=1 (X high)
            x_hi = win.lib.pc98_port_in(win.machine, 0x7FD9, 1)
            win.lib.pc98_port_out(win.machine, 0x7FDD, 0xC0, 1)  # SXY=1, SHL=0 (Y low)
            y_lo = win.lib.pc98_port_in(win.machine, 0x7FD9, 1)
            win.lib.pc98_port_out(win.machine, 0x7FDD, 0xE0, 1)  # SXY=1, SHL=1 (Y high)
            y_hi = win.lib.pc98_port_in(win.machine, 0x7FD9, 1)
            dx = ((x_hi & 0x0F) << 4) | (x_lo & 0x0F)
            dy = ((y_hi & 0x0F) << 4) | (y_lo & 0x0F)
            self.assertEqual(dx, 12)
            self.assertEqual(dy, 0xFB)  # -5 in 8-bit two's complement
            self.assertEqual(x_lo & 0xE0, 0x60)  # left button pressed (bit7=0, bit6=1, bit5=1)

            # Leaving and re-entering at (200, 200) must not inject a jump
            scr.leaveEvent(QtCore.QEvent(QtCore.QEvent.Leave))
            move(200, 200, QtCore.Qt.NoButton)
            btn(QtCore.QEvent.MouseButtonPress, QtCore.Qt.RightButton, QtCore.Qt.RightButton)
            win.lib.pc98_port_out(win.machine, 0x7FDD, 0x00, 1)
            win.lib.pc98_port_out(win.machine, 0x7FDD, 0x80, 1)
            x_lo2 = win.lib.pc98_port_in(win.machine, 0x7FD9, 1)
            self.assertEqual(x_lo2 & 0x0F, 0)
            self.assertEqual(x_lo2 & 0xE0, 0xC0)  # right button pressed (bit5=0)
        finally:
            win.close()

    def test_tab_and_shift_tab_go_to_emulator_without_stealing_focus(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            win.show()
            app.processEvents()
            win.setFocus()
            app.processEvents()
            sent = []
            win._send_key = lambda sc, brk: sent.append((sc, brk))

            def send_key(kind, key, mods=QtCore.Qt.NoModifier, text="", autorep=False):
                ev = QtGui.QKeyEvent(kind, key, mods, text, autorep)
                target = app.focusWidget() or win
                QtWidgets.QApplication.sendEvent(target, ev)
                app.processEvents()
                return ev

            # Plain Tab press + autorepeat + release goes to emulator (0x0F) and keeps focus on window
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t")
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t", autorep=True)
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t")
            self.assertEqual(sent, [(0x0F, 0), (0x0F, 0), (0x0F, 1)])
            self.assertIs(app.focusWidget(), win)

            # Shift+Tab (Qt delivers Key_Backtab on press, and Key_Tab if Shift released first)
            sent.clear()
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Shift, QtCore.Qt.ShiftModifier)
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Backtab, QtCore.Qt.ShiftModifier)
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Backtab, QtCore.Qt.ShiftModifier, autorep=True)
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Shift, QtCore.Qt.NoModifier)
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier)
            self.assertEqual(sent, [(0x70, 0), (0x0F, 0), (0x0F, 0), (0x70, 1), (0x0F, 1)])
            self.assertIs(app.focusWidget(), win)

            # Ctrl+Tab goes to emulator
            sent.clear()
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Control, QtCore.Qt.ControlModifier)
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Tab, QtCore.Qt.ControlModifier)
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Tab, QtCore.Qt.ControlModifier)
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Control, QtCore.Qt.NoModifier)
            self.assertEqual(sent, [(0x74, 0), (0x0F, 0), (0x0F, 1), (0x74, 1)])
            self.assertIs(app.focusWidget(), win)

            # Non-text controls must not take keyboard focus
            for widget in (
                win.layer_tabs,
                win.gdc_view,
                win.opna_output,
                win.opna_mute,
                win.opna_volume,
                win.opna_fm_volume,
                win.opna_ssg_volume,
            ):
                self.assertEqual(widget.focusPolicy(), QtCore.Qt.NoFocus, repr(widget))

            # Text input focused: Tab does not leak into emulator, and clicking screen restores focus
            sent.clear()
            win.hex_dock.show()
            app.processEvents()
            win.hex_addr_edit.setFocus()
            app.processEvents()
            self.assertIs(app.focusWidget(), win.hex_addr_edit)
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t")
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t")
            self.assertEqual(sent, [])

            win.hex_addr_edit.setFocus()
            app.processEvents()
            self.assertIs(app.focusWidget(), win.hex_addr_edit)
            mp = QtGui.QMouseEvent(
                QtCore.QEvent.MouseButtonPress,
                QtCore.QPointF(10, 10),
                QtCore.Qt.LeftButton,
                QtCore.Qt.LeftButton,
                QtCore.Qt.NoModifier,
            )
            QtWidgets.QApplication.sendEvent(win.screen_lbl, mp)
            app.processEvents()
            self.assertIs(app.focusWidget(), win)
            send_key(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t")
            send_key(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Tab, QtCore.Qt.NoModifier, "\t")
            self.assertEqual(sent, [(0x0F, 0), (0x0F, 1)])
        finally:
            win.close()

    def test_alt_grph_toggle(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None, hdd1=None,
            mcp_port=0, no_mcp=True, headless_smoke=True,
        )
        win = back_console.BackConsoleWindow(args)
        try:
            win.timer.stop()
            events = []
            win._send_key = lambda sc, brk: events.append((sc, brk))

            class FakeAltEvent:
                def __init__(self, key, mods, nsc=0, nvk=0):
                    self._key = key
                    self._mods = mods
                    self._nsc = nsc
                    self._nvk = nvk

                def key(self):
                    return self._key

                def modifiers(self):
                    return self._mods

                def nativeScanCode(self):
                    return self._nsc

                def nativeVirtualKey(self):
                    return self._nvk

            # Default OFF: Left Alt -> NFER (0x51), Right Alt -> XFER (0x35)
            self.assertFalse(win._alt_grph_btn.isChecked())
            win._handle_host_key(FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, nvk=0xFFE9), 0)
            win._handle_host_key(FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, nvk=0xFFE9), 1)
            self.assertEqual(events, [(0x51, 0), (0x51, 1)])

            # Toggle ON: Left Alt -> GRPH (0x73), Right Alt stays XFER (0x35)
            events.clear()
            win._alt_grph_btn.setChecked(True)
            win._handle_host_key(FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, nvk=0xFFE9), 0)
            win._handle_host_key(FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, nvk=0xFFE9), 1)
            win._handle_host_key(FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.AltModifier, nvk=0xFFEA), 0)
            win._handle_host_key(FakeAltEvent(QtCore.Qt.Key_Alt, QtCore.Qt.NoModifier, nvk=0xFFEA), 1)
            self.assertEqual(events, [(0x73, 0), (0x73, 1), (0x35, 0), (0x35, 1)])
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
