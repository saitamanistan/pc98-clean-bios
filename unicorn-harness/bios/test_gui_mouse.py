import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console


class GuiMouseScalingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _make_screen(self, width, height, *, pixel_1to1=False, aspect_4_3=False):
        s = back_console.Pc98Screen()
        s.pixel_1to1 = pixel_1to1
        s.aspect_4_3 = aspect_4_3
        s.resize(width, height)
        return s

    def test_zoomed_2x_scales_and_accumulates_fractional_deltas(self):
        s = self._make_screen(1280, 800, pixel_1to1=False, aspect_4_3=False)
        self.assertEqual(s._scale_mouse_delta(1, 1), (0, 0))
        self.assertEqual(s._scale_mouse_delta(1, 1), (1, 1))
        self.assertEqual(s._scale_mouse_delta(-1, -1), (0, 0))
        self.assertEqual(s._scale_mouse_delta(-1, -1), (-1, -1))

    def test_aspect_4_3_keeps_uniform_scale_when_uncaptured(self):
        s = self._make_screen(640, 480, pixel_1to1=True, aspect_4_3=True)
        self.assertEqual(s._scale_mouse_delta(6, 6), (6, 6))

    def test_captured_mouse_ignores_window_scale_and_aspect(self):
        s = self._make_screen(1280, 960, pixel_1to1=False, aspect_4_3=True)
        s.mouse_captured = True
        self.assertEqual(s._scale_mouse_delta(3, 5), (3, 5))

    def test_leave_event_clears_pending_remainder(self):
        s = self._make_screen(1280, 800, pixel_1to1=False, aspect_4_3=False)
        self.assertEqual(s._scale_mouse_delta(1, 1), (0, 0))
        s.leaveEvent(QtCore.QEvent(QtCore.QEvent.Leave))
        self.assertEqual(s._scale_mouse_delta(1, 1), (0, 0))

    def test_sensitivity_and_y_scale_apply_with_remainder(self):
        s = self._make_screen(640, 400, pixel_1to1=True, aspect_4_3=False)
        s.mouse_sensitivity = 0.5
        s.mouse_y_scale = 2.0
        self.assertEqual(s._scale_mouse_delta(1, 1), (0, 1))
        self.assertEqual(s._scale_mouse_delta(1, 1), (1, 1))
        self.assertEqual(s._scale_mouse_delta(-1, -1), (0, -1))
        self.assertEqual(s._scale_mouse_delta(-1, -1), (-1, -1))

    def test_mouse_capture_toggle_updates_state_and_cursor(self):
        s = self._make_screen(640, 400, pixel_1to1=True, aspect_4_3=False)
        s.set_mouse_captured(True)
        self.assertTrue(s.mouse_captured)
        self.assertEqual(s.cursor().shape(), QtCore.Qt.BlankCursor)
        s.set_mouse_captured(False)
        self.assertFalse(s.mouse_captured)
        self.assertNotEqual(s.cursor().shape(), QtCore.Qt.BlankCursor)

    def test_mouse_irq_rate_normalization(self):
        self.assertEqual(back_console._normalize_mouse_irq_rate(120), 120)
        self.assertEqual(back_console._normalize_mouse_irq_rate(60), 60)
        self.assertEqual(back_console._normalize_mouse_irq_rate(30), 30)
        self.assertEqual(back_console._normalize_mouse_irq_rate(15), 15)
        self.assertEqual(back_console._normalize_mouse_irq_rate(0), 120)
        self.assertEqual(back_console._normalize_mouse_irq_rate(999), 120)


if __name__ == "__main__":
    unittest.main()
