import os
import signal
import sys
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets  # noqa: E402

GUI_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "gui"))
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)
import back_console  # noqa: E402


class GuiSigintHandlerTest(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_first_sigint_requests_quit_and_starts_watchdog(self):
        quit_calls = []
        exit_codes = []
        prev = signal.getsignal(signal.SIGINT)
        ctl = back_console._install_sigint_handler(
            self.app,
            on_quit=lambda: quit_calls.append(True),
            force_exit=lambda code: exit_codes.append(code),
            force_exit_timeout=5.0,
        )
        try:
            self.assertIsNotNone(ctl.timer)
            self.assertTrue(ctl.timer.isActive())
            # Simulate first SIGINT delivery and wait for the 100ms poll timer.
            ctl.handler(signal.SIGINT, None)
            for _ in range(30):
                self.app.processEvents()
                if quit_calls:
                    break
                threading.Event().wait(0.01)
            self.assertEqual(quit_calls, [True])
            self.assertEqual(exit_codes, [])
            self.assertIsNotNone(ctl.watchdog)
            self.assertTrue(ctl.watchdog.daemon)
        finally:
            ctl.cleanup()
            signal.signal(signal.SIGINT, prev)

    def test_second_sigint_forces_immediate_exit_130(self):
        exit_codes = []
        prev = signal.getsignal(signal.SIGINT)
        ctl = back_console._install_sigint_handler(
            self.app,
            on_quit=lambda: None,
            force_exit=lambda code: exit_codes.append(code),
            force_exit_timeout=5.0,
        )
        try:
            ctl.handler(signal.SIGINT, None)
            self.assertEqual(exit_codes, [])
            ctl.handler(signal.SIGINT, None)
            self.assertEqual(exit_codes, [130])
        finally:
            ctl.cleanup()
            signal.signal(signal.SIGINT, prev)

    def test_watchdog_forces_exit_when_ui_is_frozen(self):
        done = threading.Event()
        exit_codes = []

        def _fake_exit(code):
            exit_codes.append(code)
            done.set()

        prev = signal.getsignal(signal.SIGINT)
        ctl = back_console._install_sigint_handler(
            self.app,
            on_quit=lambda: None,
            force_exit=_fake_exit,
            force_exit_timeout=0.05,
        )
        try:
            # Never call app.processEvents() -> simulates a hung Qt main thread.
            ctl.handler(signal.SIGINT, None)
            self.assertTrue(done.wait(timeout=1.0))
            self.assertEqual(exit_codes, [130])
        finally:
            ctl.cleanup()
            signal.signal(signal.SIGINT, prev)

    def test_cleanup_cancels_watchdog_and_restores_handler(self):
        exit_codes = []
        prev = signal.getsignal(signal.SIGINT)
        ctl = back_console._install_sigint_handler(
            self.app,
            on_quit=lambda: None,
            force_exit=lambda code: exit_codes.append(code),
            force_exit_timeout=0.1,
        )
        ctl.handler(signal.SIGINT, None)
        ctl.cleanup()
        threading.Event().wait(0.2)
        self.assertEqual(exit_codes, [])
        self.assertFalse(ctl.timer.isActive())
        self.assertIs(signal.getsignal(signal.SIGINT), prev)

    def test_main_installs_and_cleans_up_sigint_handler(self):
        fake_ctl = mock.Mock()
        fake_win = mock.Mock()
        with mock.patch.object(sys, "argv", ["pc98-gui", "--no-mcp"]), \
             mock.patch.object(QtWidgets, "QApplication", return_value=self.app), \
             mock.patch.object(back_console, "BackConsoleWindow", return_value=fake_win), \
             mock.patch.object(back_console, "_install_sigint_handler", return_value=fake_ctl) as install, \
             mock.patch.object(self.app, "exec", return_value=0):
            rc = back_console.main()
        self.assertEqual(rc, 0)
        install.assert_called_once()
        fake_ctl.cleanup.assert_called_once()


if __name__ == "__main__":
    unittest.main()
