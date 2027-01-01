#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""End-to-end test for the embedded Back Console MCP HTTP server."""

import argparse
import base64
import ctypes
import json
import os
import sys
import threading
import unittest
import urllib.request

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
GUI_DIR = os.path.join(os.path.dirname(HERE), "gui")
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)
import back_console  # noqa: E402


class GuiMcpServerTests(unittest.TestCase):
    def test_mcp_initialize_list_and_tools(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=False, headless_smoke=True,
        )
        win = back_console.BackConsoleWindow(args)
        core = win.lib._lib
        core.pc98_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                       ctypes.c_uint32, ctypes.c_int]
        core.pc98_port_out(win.machine, 0xA2, 0x47, 1)
        core.pc98_port_out(win.machine, 0xA0, 80, 1)
        core.pc98_port_out(win.machine, 0xA2, 0x70, 1)
        for value in (0x41, 0x00, 0x00, 0x19):
            core.pc98_port_out(win.machine, 0xA0, value, 1)
        port = win.mcp_srv.server_address[1]
        url = f"http://127.0.0.1:{port}/mcp"

        results = {}

        def client_worker():
            def rpc(method, params=None, rid=1):
                req = urllib.request.Request(
                    url,
                    data=json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    return json.loads(resp.read().decode())

            try:
                results["init"] = rpc("initialize", {}, 1)
                results["list"] = rpc("tools/list", {}, 2)
                results["guide"] = rpc("tools/call", {"name": "pc98_debug_guide"}, 12)
                results["diagnosis"] = rpc("tools/call", {
                    "name": "pc98_diagnose", "arguments": {}}, 11)
                results["state"] = rpc("tools/call", {"name": "pc98_get_state", "arguments": {}}, 3)
                results["opna"] = rpc("tools/call", {"name": "pc98_get_opna_state", "arguments": {}}, 10)
                results["gdc"] = rpc("tools/call", {"name": "pc98_get_gdc_state", "arguments": {}}, 7)
                results["settings"] = rpc("tools/call", {"name": "pc98_get_settings", "arguments": {}}, 8)
                results["set_settings"] = rpc("tools/call", {
                    "name": "pc98_set_settings",
                    "arguments": {
                        "cpu_ips_limit": 1_000_000,
                        "gdc_clock_override": 2,
                        "opna_buffer_ms": 40,
                        "fdd_latency": True,
                        "fdd_auto_save": False,
                        "boot_drive": "hdd1",
                        "dipsw": [0x3E, 0x63, 0x7B],
                        "machine_model": 1,
                        "reboot": False,
                    },
                }, 9)
                results["disasm"] = rpc("tools/call", {"name": "pc98_disassemble", "arguments": {"count": 4}}, 4)
                results["step"] = rpc("tools/call", {"name": "pc98_control", "arguments": {"action": "step_into"}}, 5)
                results["shot"] = rpc("tools/call", {"name": "pc98_screenshot", "arguments": {"layer": 0}}, 6)
            except Exception as exc:  # noqa: BLE001
                results["err"] = exc
            finally:
                QtCore.QMetaObject.invokeMethod(app, "quit", QtCore.Qt.QueuedConnection)

        th = threading.Thread(target=client_worker, daemon=True)
        th.start()
        app.exec()
        th.join(timeout=5)

        self.assertIn("mcp", win.lamps)
        self.assertGreater(win.lamps["mcp"]._intensity, 0.0)
        toolbar = win.findChild(QtWidgets.QToolBar, "ControlsToolBar")
        widgets = [toolbar.widgetForAction(action) for action in toolbar.actions()]
        self.assertEqual(widgets.count(win.lamps["mcp"]), 1)
        self.assertEqual(widgets.index(win.lamps["fdd1"]),
                         widgets.index(win.lamps["mcp"]) + 1)
        win.close()

        self.assertNotIn("err", results)
        self.assertEqual(results["init"]["result"]["serverInfo"]["name"], "pc98-back-console")
        tool_names = {t["name"] for t in results["list"]["result"]["tools"]}
        instructions = results["init"]["result"]["instructions"]
        self.assertIn("pc98_diagnose", instructions)
        self.assertIn("pc98_debug_guide", instructions)
        self.assertIn("pc98_debug_guide", tool_names)
        self.assertIn("pc98_bios_compare", tool_names)
        guide = json.loads(results["guide"]["result"]["content"][0]["text"])
        self.assertTrue(guide["available"])
        self.assertIn("pc98_memory_origin", guide["workflows"]["memory"])
        self.assertIn("pc98_get_state", tool_names)
        self.assertTrue({tool["name"] for tool in back_console.pc98_debug.TOOLS} <= tool_names)
        report = json.loads(results["diagnosis"]["result"]["content"][0]["text"])
        self.assertIn("palette_all_zero", report["display"])
        self.assertIn("pc98_get_opna_state", tool_names)
        self.assertIn("pc98_get_settings", tool_names)
        self.assertIn("pc98_set_settings", tool_names)
        self.assertIn("pc98_screenshot", tool_names)
        self.assertIn("pc98_get_gdc_state", tool_names)

        settings_before = json.loads(results["settings"]["result"]["content"][0]["text"])
        for key in (
            "cpu_ips_limit", "turbo", "machine_model", "gdc_clock_override",
            "opna_buffer_ms", "fdd_latency", "fdd_auto_save", "boot_drive",
            "dipsw", "fdd1", "fdd2", "hdd1", "hdd2",
        ):
            self.assertIn(key, settings_before)

        settings_after = json.loads(results["set_settings"]["result"]["content"][0]["text"])
        self.assertEqual(settings_after["cpu_ips_limit"], 1_000_000)
        self.assertFalse(settings_after["turbo"])
        self.assertEqual(settings_after["gdc_clock_override"], 2)
        self.assertEqual(settings_after["opna_buffer_ms"], 40)
        self.assertTrue(settings_after["fdd_latency"])
        self.assertFalse(settings_after["fdd_auto_save"])
        self.assertEqual(settings_after["boot_drive"], "hdd1")
        self.assertEqual(settings_after["dipsw"], [0x3E, 0x63, 0x7B])
        self.assertEqual(settings_after["machine_model"], 1)

        gdc = json.loads(results["gdc"]["result"]["content"][0]["text"])
        self.assertEqual(gdc["pitch"], 80)
        self.assertEqual(len(gdc["pram"]), 16)
        self.assertEqual(gdc["pram"][:4], [0x41, 0, 0, 0x19])
        self.assertEqual(len(gdc["display_areas"]), 4)
        self.assertEqual(gdc["display_areas"][0], {"start_word": 0x41, "lines": 400})
        self.assertEqual(gdc["clock_override"], -1)

        state_json = json.loads(results["state"]["result"]["content"][0]["text"])
        self.assertIn("regs_hex", state_json)
        self.assertIn("settings", state_json)
        self.assertEqual(state_json["regs_hex"]["cs_ip"], "FFFF:0000")

        opna_json = json.loads(results["opna"]["result"]["content"][0]["text"])
        for key in ("enabled", "irq12", "timers", "busy", "active", "fm", "ssg", "adpcm", "rhythm", "pcm86"):
            self.assertIn(key, opna_json)

        disasm_txt = results["disasm"]["result"]["content"][0]["text"]
        self.assertIn("FFFF:0000", disasm_txt)

        png_b64 = results["shot"]["result"]["content"][0]["data"]
        self.assertTrue(base64.b64decode(png_b64).startswith(b"\x89PNG"))

    def test_mcp_lamp_pulses_on_tool_call(self):
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            self.assertIn("mcp", win.lamps)
            win._pulse_mcp_lamp()
            self.assertEqual(win.lamps["mcp"]._intensity, 1.0)
            win.lamps["mcp"].decay()
            self.assertLess(win.lamps["mcp"]._intensity, 1.0)
            win.mcp_call_tool("pc98_get_state", {})
            self.assertEqual(win.lamps["mcp"]._intensity, 1.0)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
