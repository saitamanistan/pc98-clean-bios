import argparse
import collections
import ctypes
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui, QtWidgets
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console
import tvram_text


def flatten(groups):
    return [event for group in groups for event in group]


class GuiClipboardTest(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(bank7=None, font=None, fdd1=None, fdd2=None,
                                  mcp_port=0, no_mcp=True, headless_smoke=True)
        self.win = back_console.BackConsoleWindow(args)
        self.win.timer.stop()
        self.win._paste_timer.stop()
        self.sent = []
        self.win._send_key = lambda sc, br: self.sent.append((sc, br))

    def tearDown(self):
        self.win.close()

    def test_text_to_key_groups(self):
        groups, typed, skipped = self.win._text_to_key_groups("aZ 1!")
        self.assertEqual((typed, skipped), (5, 0))
        self.assertEqual([list(group) for group in groups], [
            [(0x1D, 0), (0x1D, 1)],
            [(0x70, 0), (0x29, 0), (0x29, 1), (0x70, 1)],  # Z needs SHIFT
            [(0x34, 0), (0x34, 1)],
            [(0x01, 0), (0x01, 1)],
            [(0x70, 0), (0x01, 0), (0x01, 1), (0x70, 1)],  # ! needs SHIFT
        ])

    def test_text_normalization_and_skip(self):
        groups, typed, skipped = self.win._text_to_key_groups("Ａ\r\nＢ\u3000あ")
        self.assertEqual((typed, skipped), (4, 1))
        flat = flatten(groups)
        self.assertIn((0x1C, 0), flat)  # CRLF becomes one Enter make
        self.assertEqual(flat.count((0x1C, 0)), 1)
        self.assertEqual(flat.count((0x70, 0)), 2)  # one SHIFT per full-width letter
        self.assertIn((0x34, 0), flat)  # U+3000 folds to space

    def test_text_respects_latched_shift(self):
        self.win._kbd_led_btns["SHIFT"].setChecked(True)
        groups, typed, skipped = self.win._text_to_key_groups("A")
        self.assertEqual((typed, skipped), (1, 0))
        self.assertEqual([list(group) for group in groups],
                         [[(0x1D, 0), (0x1D, 1)]])

    def test_paste_pump_respects_guest_buffer(self):
        self.win.running = True
        self.win._paste_groups = collections.deque(
            [[(0x1D, 0), (0x1D, 1)] for _ in range(5)])
        self.win._paste_done = 0
        self.win._paste_skipped = 0
        self.win._kb_queue_count = lambda: 14  # two free slots
        self.win._paste_pump()
        self.assertEqual(self.sent, [(0x1D, 0), (0x1D, 1)] * 2)
        self.win._paste_pump()
        self.assertEqual(len(self.sent), 8)
        self.win._paste_pump()
        self.assertEqual(len(self.sent), 10)
        self.assertFalse(self.win._paste_groups)
        self.assertEqual(self.win._paste_done, 5)

    def test_paste_pump_keeps_character_group_atomic(self):
        self.win.running = True
        self.win._paste_groups = collections.deque(
            [[(0x70, 0), (0x1D, 0), (0x1D, 1), (0x70, 1)]])
        self.win._paste_done = 0
        self.win._kb_queue_count = lambda: 15  # one free slot
        self.win._paste_pump()
        self.assertEqual(self.sent, [(0x70, 0), (0x1D, 0), (0x1D, 1), (0x70, 1)])
        self.assertFalse(self.win._paste_groups)

    def test_paste_pump_waits_for_resume(self):
        self.win.running = False
        self.win._paste_groups = collections.deque([[(0x1D, 0), (0x1D, 1)]])
        self.win._kb_queue_count = lambda: 0
        self.win._paste_pump()
        self.assertEqual(self.sent, [])
        self.assertTrue(self.win._paste_groups)

    def test_paste_from_clipboard(self):
        self.app.clipboard().setText("dir\r\n")
        self.win.running = True
        self.win._kb_queue_count = lambda: 0
        typed = self.win._paste_from_clipboard()
        self.assertEqual(typed, 4)
        self.assertEqual(len(self.sent), 8)
        self.assertFalse(self.win._paste_groups)
        self.assertFalse(self.win._paste_timer.isActive())

    def test_paste_skips_untypeable_text(self):
        self.app.clipboard().setText("あ")
        self.win.running = True
        self.win._kb_queue_count = lambda: 0
        self.assertEqual(self.win._paste_from_clipboard(), 0)
        self.assertEqual(self.sent, [])

    def test_paste_releases_host_modifiers(self):
        self.app.clipboard().setText("dir")
        self.win.running = True
        self.win._kb_queue_count = lambda: 0
        self.win._active_host_keys[QtCore.Qt.Key_Control] = (0x74, None)
        self.win._active_host_keys[QtCore.Qt.Key_Shift] = (0x70, None)
        self.win._paste_from_clipboard()
        self.assertEqual(self.sent[:2], [(0x74, 1), (0x70, 1)])
        self.assertEqual(self.sent[2:], [
            (0x1F, 0), (0x1F, 1),  # d
            (0x17, 0), (0x17, 1),  # i
            (0x13, 0), (0x13, 1),  # r
        ])

    def test_copy_screen_text(self):
        data = bytearray(0x4000)

        def put(row, col, lo, hi=0):
            off = (row * 80 + col) * 2
            data[off] = lo
            data[off + 1] = hi

        put(0, 0, ord("A"))
        put(0, 1, ord(">"))
        put(0, 2, 0x04, 0x22)  # JIS 2422 "あ"
        put(0, 3, 0x04, 0xA2)  # right half
        put(0, 4, 0x14, 0x41)  # JIS 3441 "漢"
        put(0, 5, 0x14, 0xC1)  # right half
        put(1, 0, 0xB1)        # ANK "ｱ"
        put(2, 0, 0x0B, 0x24)  # 2Bh/4 = U+2500
        put(2, 1, 0x0B, 0xA4)  # right half
        buf = (ctypes.c_uint8 * len(data))(*data)
        self.assertEqual(
            self.win.lib.pc98_mem_write(
                self.win.machine, 0xA0000, buf, len(data)), 0)
        text = self.win._copy_screen_text()
        self.assertEqual(text, "A>あ漢\nｱ\n─")
        self.assertEqual(self.app.clipboard().text(), text)

    def test_tvram_to_text_fullwidth_space_and_keisen(self):
        data = bytearray(0x4000)

        def put(row, col, lo, hi=0):
            off = (row * 80 + col) * 2
            data[off] = lo
            data[off + 1] = hi

        put(0, 0, 0x01, 0x21)  # U+3000
        put(0, 1, 0x01, 0xA1)
        put(0, 2, ord("X"))
        put(1, 0, 0x0B, 0x24)  # 11ku ten 4 = U+2500
        put(1, 1, 0x0B, 0xA4)
        self.assertEqual(tvram_text.tvram_to_text(bytes(data)), "　X\n─")

    def test_tvram_to_text_nec_special_and_fullwidth_keisen(self):
        data = bytearray(0x4000)

        def put(row, col, lo, hi=0):
            off = (row * 80 + col) * 2
            data[off] = lo
            data[off + 1] = hi

        put(0, 0, 0x0D, 0x21)  # 13ku ten 1 = U+2460
        put(0, 1, 0x0D, 0xA1)
        put(0, 2, 0x0D, 0x35)  # 13ku ten 21 = U+2160
        put(0, 3, 0x0D, 0xB5)
        put(0, 4, 0x0D, 0x66)  # 13ku ten 70 = U+32A4
        put(0, 5, 0x0D, 0xE6)
        put(1, 0, 0x0C, 0x24)  # 12ku ten 4 = U+2500
        put(1, 1, 0x0C, 0xA4)
        self.assertEqual(
            tvram_text.tvram_to_text(bytes(data)), "\u2460\u2160\u32a4\n\u2500")

    def test_save_screenshot_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            saved = self.win._save_screenshot(os.path.join(tmp, "shot"))
            self.assertEqual(saved, os.path.join(tmp, "shot.png"))
            with open(saved, "rb") as f:
                self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_copy_screen_image(self):
        img = self.win._copy_screen_image()
        self.assertIsNotNone(img)
        self.assertFalse(img.isNull())
        self.assertEqual((img.width(), img.height()), (640, 400))
        clip_img = self.app.clipboard().image()
        self.assertFalse(clip_img.isNull())
        self.assertEqual((clip_img.width(), clip_img.height()), (640, 400))

    def test_copy_screen_image_renderer_failure(self):
        self.app.clipboard().setText("keep-me")
        orig = self.win.lib.pc98_render_frame_rgb24
        self.win.lib.pc98_render_frame_rgb24 = lambda *a, **kw: 0
        try:
            self.assertIsNone(self.win._copy_screen_image())
            self.assertEqual(self.app.clipboard().text(), "keep-me")
        finally:
            self.win.lib.pc98_render_frame_rgb24 = orig

    def test_clipboard_shortcuts_do_not_reach_guest(self):
        calls = []
        self.win._copy_screen_text = lambda: calls.append("copy")
        self.win._paste_from_clipboard = lambda: calls.append("paste")

        def press(key):
            event = QtGui.QKeyEvent(
                QtCore.QEvent.KeyPress, key,
                QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier)
            self.win.keyPressEvent(event)

        press(QtCore.Qt.Key_C)
        press(QtCore.Qt.Key_V)
        self.assertEqual(calls, ["copy", "paste"])
        self.assertEqual(self.sent, [])

    def test_menu_actions_rout_to_handlers(self):
        actions = {
            action.text().split("\t")[0]: action
            for action in self.win.findChildren(QtGui.QAction)
        }
        calls = []
        self.win._save_screenshot = lambda: calls.append("screenshot")
        self.win._copy_screen_text = lambda: calls.append("copy")
        self.win._copy_screen_image = lambda: calls.append("copy_image")
        self.win._paste_from_clipboard = lambda: calls.append("paste")
        self.win._cancel_paste = lambda: calls.append("cancel")
        actions["Save Screenshot (PNG)..."].trigger()
        actions["Copy Screen Text"].trigger()
        actions["Copy as Image"].trigger()
        actions["Paste Text to Guest"].trigger()
        actions["Cancel Paste"].trigger()
        self.assertEqual(calls, ["screenshot", "copy", "copy_image", "paste", "cancel"])

    def test_underscore_maps_to_shifted_0x33(self):
        self.assertEqual(back_console.BackConsoleWindow._CHAR_TO_PC98["_"], (0x33, True))


if __name__ == "__main__":
    unittest.main()
