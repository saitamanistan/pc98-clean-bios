# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import ctypes
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gui"))
import back_console as gui


class DebuggerTests(unittest.TestCase):
    def setUp(self):
        self.app = gui.QtWidgets.QApplication.instance() or gui.QtWidgets.QApplication([])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = gui.QtCore.QSettings(str(Path(tmp.name) / "debug.ini"), gui.QtCore.QSettings.IniFormat)
        self.win = gui.BackConsoleWindow(argparse.Namespace(settings=settings,
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True))
        self.addCleanup(self.win.close)
        self.win.on_stop()
        self.win.lib.pc98_worker_set_running(self.win.machine, 0, 0)
        self.win.lib._lib.pc98_run.argtypes = [
            ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint64]

    def call(self, tool, **args):
        return self.win.mcp_call_tool("pc98_" + tool, args)

    def code(self, hexcode, count=1):
        data = bytes.fromhex(hexcode)
        self.win.lib.pc98_mem_write(self.win.machine, 0x10000, data, len(data))
        self.win.lib.pc98_run(self.win.machine, 0x1000, 0, count)

    def test_observe(self):
        self.call("history", detail=True, clear=True)
        self.code("90 b0 21 e6 5f a2 00 04 eb fe", 21)
        self.assertEqual(self.call("last_writer", address="0x400")["writer"]["value"], 33)
        self.assertEqual(self.call("io_log")["events"][-1]["address"], 95)
        self.assertEqual(self.call("find_loop")["period"], 1)
        self.assertIn("display", self.call("diagnose"))
        events = self.call("history")["events"]
        self.assertTrue(self.call("compare", reference=events)["equal"])
        self.assertEqual(self.call("compare", reference=[])["index"], 0)
        self.assertEqual(self.call("history", limit=1)["events"], events[-1:])

    def test_display_checkpoint(self):
        self.win.lib._lib.pc98_port_out.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.win.lib.pc98_port_out(self.win.machine, 0xa2, 0x0c, 1)
        self.call("checkpoint")
        self.win.lib.pc98_port_out(self.win.machine, 0xa2, 0x0d, 1)
        self.assertTrue(self.call("display_diagnose")["graphics_enabled"])
        self.call("restore")
        self.assertFalse(self.call("display_diagnose")["graphics_enabled"])

    def test_reverse_depth(self):
        self.code("90 " * 16)
        for _ in range(10):
            self.call("reverse", op="step")
        for ip in range(10, 2, -1):
            self.assertEqual(self.call("reverse", op="back")["ip"], ip)
        with self.assertRaises(ValueError):
            self.call("reverse", op="back")

    def test_display(self):
        self.assertTrue(self.call("display_diagnose")["graphics_enabled"])
        self.win.lib._lib.pc98_port_out.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
        self.win.lib.pc98_port_out(self.win.machine, 0xa2, 0x0c, 1)
        self.assertFalse(self.call("display_diagnose")["graphics_enabled"])

    def test_menu(self):
        self.win.debug_detail.trigger()
        self.assertTrue(self.call("history")["detail"])
        self.win.debug_detail.trigger()
        self.assertFalse(self.call("history")["detail"])

    def test_interrupt_return(self):
        self.win.lib.pc98_mem_write(self.win.machine, 0x84, bytes.fromhex("20 00 00 10"), 4)
        self.win.lib.pc98_mem_write(self.win.machine, 0x10020, bytes.fromhex("cf"), 1)
        self.call("history", detail=True, clear=True)
        self.code("bc 00 80 b4 3f cd 21 90 f4", 6)
        call = self.call("bios_log")["events"][-1]
        self.assertEqual(call["operation"], "read")
        self.assertEqual(call["return"]["regs"]["ip"], 7)

    def test_transformed_origin(self):
        self.call("history", detail=True, clear=True)
        # Write seed, LODSB, XOR, STOSB, MOVSB.
        self.code("c6 06 00 04 41 be 00 04 bf 00 05 ac 34 20 aa be 00 05 bf 00 06 a4 f4", 10)
        r = self.call("memory_origin", address=0x600)
        self.assertEqual([e["address"] for e in r["chain"]], [0x600, 0x500, 0x400])
        self.assertIn("xor", r["chain"][1]["transforms"])
        self.assertEqual(r["chain"][1]["value"], 0x61)

    def test_self_modify(self):
        self.call("history", detail=True, clear=True)
        # Replace already executed NOP with HLT and jump back.
        self.code("90 2e c6 06 00 00 f4 eb f7", 8)
        row = self.call("last_writer", address=0x10000)["writer"]
        self.assertTrue(row["previously_executed"])
        self.assertTrue(row["executed_after"])

    def test_rle_and_clobber(self):
        self.call("history", detail=True, clear=True)
        self.code("c6 06 00 04 41 be 00 04 bf 00 05 ac b9 04 00 f3 aa b0 30 aa f4", 20)
        self.assertEqual(self.call("memory_origin", address=0x503)["chain"][-1]["address"], 0x400)
        self.assertEqual(len(self.call("memory_origin", address=0x504)["chain"]), 1)

    def test_no_stale_links_after_gap(self):
        self.call("history", detail=True, clear=True)
        self.code("c6 06 00 04 41 f4", 2)
        self.call("history", detail=False)
        self.call("history", detail=True)
        self.assertEqual(self.call("memory_origin", address=0x400)["status"], "unknown")

    def test_source_overwritten_after_load(self):
        self.call("history", detail=True, clear=True)
        self.code("c6 06 00 04 41 a0 00 04 c6 06 00 04 42 a2 00 05 f4", 5)
        chain = self.call("memory_origin", address=0x500)["chain"]
        self.assertEqual([r["value"] for r in chain], [65, 65])

    def test_lane(self):
        self.call("history", detail=True, clear=True)
        self.code("c6 06 01 04 23 a1 00 04 88 e3 88 1e 00 05 f4", 5)
        self.assertEqual(self.call("memory_origin", address=0x500)["chain"][-1]["address"], 0x401)

    def test_movs(self):
        self.call("history", detail=True, clear=True)
        self.code("b0 42 a2 00 04 be 00 04 bf 00 05 a4 f4", 6)
        chain = self.call("memory_origin", address=0x500)["chain"]
        self.assertEqual([r["address"] for r in chain], [0x500, 0x400])

    def test_back(self):
        self.code("90 b8 34 12 40 f4")
        self.call("checkpoint")
        self.call("reverse", op="step")
        self.assertEqual(self.call("get_state")["regs"]["ax"], 0x1234)
        self.call("reverse", op="back")
        self.assertEqual(self.call("get_state")["regs"]["ip"], 1)
        self.call("restore")
        with self.assertRaises(ValueError):
            self.call("reverse", op="back")

    def test_until(self):
        self.code("90 b8 34 12 eb fe")
        self.assertEqual(self.wait_for([dict(event="execute", address=0x10004)]), "execute")
        self.assertFalse(self.win.running)

    def test_repeat(self):
        self.code("90 eb fe")
        for _ in range(3):
            self.assertEqual(self.wait_for([dict(event="stall", milliseconds=30)]), "stall")
            self.assertEqual(self.wait_for([dict(event="cpu_error")], 35), "timeout")

    def test_until_write(self):
        self.code("90 b0 42 a2 00 04 eb fe")
        self.assertEqual(self.wait_for([dict(event="cpu_error"),
                                        dict(event="memory_write", address=1024)]), "memory_write")

    def test_until_error(self):
        self.code("90 0f 0b")
        self.assertEqual(self.wait_for([dict(event="cpu_error")]), "cpu_error")
        self.assertIn("STOP:", self.win.bp_status_lbl.text())

    def test_recording_off(self):
        self.call("history", detail=True)
        self.call("history", clear=True, recording=False)
        self.code("90 e4 33 0f 0b", 10)
        state = self.call("history")
        self.assertFalse(state["recording"])
        self.assertFalse(state["detail"])
        self.assertEqual((state["blocks"], state["events"]), ([], []))
        self.assertEqual(self.call("get_state")["stop"]["reason"], 7)
        self.call("history", recording=True)
        self.code("90 e4 33 0f 0b", 10)
        self.assertEqual(self.call("history")["events"][-1]["kind"], "error")

    def test_default_blocks(self):
        self.code("90 eb fe", 120)
        self.assertEqual(self.call("find_loop")["period"], 1)
        self.assertEqual(self.call("history", limit=2)["blocks"], [0x10001]*2)
        self.assertEqual(self.call("history", clear=True)["blocks"], [])

    def test_until_preserves_bp(self):
        self.code("90 90 90 eb fe")
        self.win.lib.pc98_bp_add(self.win.machine, 0x10002)
        self.assertEqual(self.wait_for([dict(event="execute", address=0x10002)]), "execute")
        self.assertEqual(self.win.lib.pc98_bp_remove(self.win.machine, 0x10002), 0)

    def test_unknown_writer(self):
        self.call("history", recording=False, clear=True)
        result = self.call("last_writer", address=0x400)
        self.assertFalse(result["recording"])
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["writer"])
        self.call("history", detail=True)
        result = self.call("memory_origin", address=0x400)
        self.assertTrue(result["detail"])
        self.assertEqual(result["status"], "unknown")

    def test_wrap(self):
        self.call("history", detail=True, clear=True)
        self.code("90 eb fe", 4200)
        rows = self.call("history", limit=4096)["events"]
        self.assertEqual(len(rows), 4096)
        self.assertEqual(rows[-1]["seq"] - rows[0]["seq"], 4095)
        self.assertEqual(self.call("history", clear=True)["events"], [])

    def wait_for(self, conditions, timeout=500):
        self.call("run_until", until=conditions, timeout_ms=timeout)
        end = time.monotonic() + 2
        while time.monotonic() < end:
            self.app.processEvents()
            result = self.call("run_until", op="status")
            if not result["active"]:
                break
            time.sleep(.01)
        return result["reason"]


if __name__ == "__main__":
    unittest.main()
