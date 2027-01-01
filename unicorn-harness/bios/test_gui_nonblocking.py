import argparse
import json
import os
import sys
import threading
import unittest
import urllib.request
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets  # noqa: E402

GUI_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "gui"))
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)
import back_console  # noqa: E402
import mcp_server  # noqa: E402


class _FakeLib:
    def __init__(self, destroy_gate=None):
        self.lock = threading.RLock()
        self.destroy_gate = destroy_gate
        self.destroyed = []
        self.destroy_threads = []

    def set_machine(self, _m):
        pass

    def pc98_create_standalone(self, _cfg):
        return object()

    def pc98_destroy(self, m):
        self.destroy_threads.append(threading.current_thread().name)
        if self.destroy_gate is not None:
            self.destroy_gate.wait(timeout=2.0)
        self.destroyed.append(m)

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


class GuiNonBlockingTest(unittest.TestCase):
    def test_mcp_read_tools_bypass_ui_dispatcher(self):
        class _DummyWindow(QtCore.QObject):
            @QtCore.Slot()
            def _pulse_mcp_lamp(self):
                pass

            def mcp_call_tool(self, name, args):
                return {"tool": name, "args": args, "direct": True}

        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        win = _DummyWindow()
        # Simulate a deadlocked/unresponsive Qt UI thread by never calling app.exec().
        srv, th = mcp_server.start_mcp_server(win, port=0)
        port = srv.server_address[1]
        url = f"http://127.0.0.1:{port}/mcp"
        try:
            self.assertIn("pc98_get_state", mcp_server.DIRECT_READ_TOOLS)
            self.assertIn("pc98_read_tvram", mcp_server.DIRECT_READ_TOOLS)
            self.assertIn("pc98_read_memory", mcp_server.DIRECT_READ_TOOLS)
            self.assertIn("pc98_disassemble", mcp_server.DIRECT_READ_TOOLS)
            self.assertIn("pc98_get_crt_info", mcp_server.DIRECT_READ_TOOLS)
            self.assertIn("pc98_get_gdc_state", mcp_server.DIRECT_READ_TOOLS)

            req = urllib.request.Request(
                url,
                data=json.dumps({
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "pc98_get_state", "arguments": {}},
                }).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                body = json.loads(resp.read().decode())
            self.assertNotIn("isError", body["result"])
            payload = json.loads(body["result"]["content"][0]["text"])
            self.assertEqual(payload["tool"], "pc98_get_state")
            self.assertTrue(payload["direct"])
            for method in ("tools/list", "tools/call"):
                req.data = json.dumps({
                    "jsonrpc": "2.0", "id": 2, "method": method,
                    "params": {"name": "pc98_debug_guide"} if method == "tools/call" else {},
                }).encode()
                with urllib.request.urlopen(req, timeout=2.0) as resp:
                    result = json.load(resp)["result"]
                if method == "tools/list":
                    names = {tool["name"] for tool in result["tools"]}
                    self.assertIn("pc98_debug_guide", names)
                    self.assertNotIn("pc98_diagnose", names)
                else:
                    self.assertFalse(json.loads(result["content"][0]["text"])["available"])
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

    def test_on_reset_destroys_old_machine_off_ui_thread(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        gate = threading.Event()
        fake = _FakeLib(destroy_gate=gate)
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None, hdd1=None, hdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        with mock.patch.object(back_console, "load_core", return_value=fake), \
             mock.patch.object(back_console.BackConsoleWindow, "_load_initial_roms_and_media"):
            win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        orig_machine = win.machine
        try:
            with mock.patch.object(win, "_load_initial_roms_and_media"), \
                 mock.patch.object(win, "_refresh_screen"), \
                 mock.patch.object(win, "_update_status"), \
                 mock.patch.object(win, "_refresh_debugger"), \
                 mock.patch.object(win, "_refresh_hex_dump"), \
                 mock.patch.object(win, "_refresh_disk_explorer"):
                # Must return immediately even though pc98_destroy is blocked on gate!
                win.on_reset()
            self.assertIsNot(win.machine, orig_machine)
            self.assertEqual(fake.destroyed, [])
            gate.set()
            # Wait briefly for the background destroy thread to finish.
            for _ in range(50):
                if orig_machine in fake.destroyed:
                    break
                threading.Event().wait(0.02)
            self.assertEqual(fake.destroyed, [orig_machine])
            self.assertEqual(fake.destroy_threads, ["pc98-machine-destroy"])
        finally:
            gate.set()
            win.close()


if __name__ == "__main__":
    unittest.main()
