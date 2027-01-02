#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lightweight local Streamable-HTTP MCP server embedded in BackConsoleWindow."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import os
from pathlib import Path
import subprocess
import sys

from PySide6 import QtCore

import pc98_debug


class _UiDispatcher(QtCore.QObject):
    """Marshals MCP tool calls safely onto the Qt main thread."""

    _invoke = QtCore.Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._invoke.connect(self._run, QtCore.Qt.QueuedConnection)

    @QtCore.Slot(object)
    def _run(self, fn):
        fn()

    def call(self, fn, timeout=5.0):
        done = threading.Event()
        box = {}

        def wrapper():
            try:
                box["res"] = fn()
            except Exception as exc:  # noqa: BLE001
                box["err"] = exc
            finally:
                done.set()

        self._invoke.emit(wrapper)
        if not done.wait(timeout):
            raise TimeoutError("UI thread dispatch timed out")
        if "err" in box:
            raise box["err"]
        return box.get("res")


TOOLS = [
    {
        "name": "pc98_get_state",
        "description": "Get live PC-98 emulator state (running/paused, CS:IP, registers, CPU mode CR0/CR3/EFLAGS, stop reason, counters, mounted FDDs).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc98_read_tvram",
        "description": "Read the current 80x25 PC-98 TVRAM text screen.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc98_read_memory",
        "description": "Read guest memory and return a formatted hex+ASCII dump (physical, or paged linear with linear=true).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "phys_addr": {"type": "integer", "description": "Physical address (e.g. 0x0500)"},
                "length": {"type": "integer", "description": "Byte count (1..4096, default 128)"},
                "linear": {"type": "boolean", "description": "Translate through the current page tables (CR0.PG/CR3)"},
            },
            "required": ["phys_addr"],
        },
    },
    {
        "name": "pc98_disassemble",
        "description": "Disassemble 16-bit x86 instructions at seg:off (defaults to current CS:IP).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seg": {"type": "integer", "description": "Code segment (optional)"},
                "off": {"type": "integer", "description": "Instruction pointer offset (optional)"},
                "count": {"type": "integer", "description": "Number of instructions (default 16)"},
                "linear": {"type": "boolean", "description": "Fetch through the current page tables (CR0.PG/CR3)"},
            },
        },
    },
    {
        "name": "pc98_screenshot",
        "description": "Capture the current 640x400 PC-98 screen as PNG (layer: 0=Composite, 1=TVRAM, 2=GVRAM).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layer": {"type": "integer", "description": "0=Composite (default), 1=TVRAM, 2=GVRAM"},
            },
        },
    },
    {
        "name": "pc98_control",
        "description": "Control execution: boot, pause, reset, reload_app, step_into, or step_over.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["boot", "pause", "reset", "reload_app", "step_into", "step_over"]},
            },
            "required": ["action"],
        },
    },
    {
        "name": "pc98_bp",
        "description": "Manage execution or I/O port breakpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["add", "remove", "clear", "io_add", "io_clear"]},
                "phys_addr": {"type": "integer"},
                "port": {"type": "integer"},
                "dir": {"type": "string", "enum": ["in", "out", "both"]},
            },
            "required": ["op"],
        },
    },
    {
        "name": "pc98_wp",
        "description": "Manage memory write watchpoints and read last watchpoint hit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["add", "remove", "clear", "last_hit"]},
                "phys_start": {"type": "integer"},
                "phys_end": {"type": "integer"},
                "wp_id": {"type": "integer"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "pc98_trace",
        "description": "Control on-demand execution & INT ring-buffer tracing and dump recent history (stop_cs stops when CS reaches value).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["enable", "disable", "clear", "dump", "stop_cs", "stop_sp"]},
                "max_trace": {"type": "integer"},
                "max_int": {"type": "integer"},
                "value": {"type": "integer", "description": "Segment for stop_cs (-1 disables)"},
                "value2": {"type": "integer", "description": "Minimum IP for stop_cs (-1 disables)"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "pc98_send_key",
        "description": "Send keyboard input to PC-98: ASCII text string, named special key (STOP, RETURN, ESC, F1..F10, CTRL+C, etc.), or raw scancode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "ASCII text to type (\\n sends Return)"},
                "key": {"type": "string", "description": "Special key name (STOP, RETURN, ESC, SPACE, TAB, BS, DEL, INS, UP, DOWN, LEFT, RIGHT, F1..F10, VF1..VF5, CTRL+C)"},
                "scancode": {"type": "integer", "description": "Raw PC-98 scancode (0x00..0x7F)"},
                "action": {"type": "string", "enum": ["tap", "make", "break"], "description": "For scancode/key: tap (default), make, or break"},
            },
        },
    },
    {
        "name": "pc98_get_gdc_state",
        "description": "Read the graphics GDC pitch, display areas, PRAM, vertical repeat, and effective clock.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc98_get_crt_info",
        "description": "Get live CRT/GDC mode (Digital8/Analog16, 200L/400L, 68h/6Ah, GRCG, 053Ch/054Ch) and top active I/O port stats.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc98_swap_media",
        "description": "Mount or eject a floppy disk image on FDD1 (drive=1) or FDD2 (drive=2).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "drive": {"type": "integer", "enum": [1, 2], "description": "Drive number (1=FDD1, 2=FDD2)"},
                "path": {"type": "string", "description": "Image file path, or empty/omit to eject"},
            },
            "required": ["drive"],
        },
    },
    {
        "name": "pc98_get_opna_state",
        "description": "Read live YM2608 (OPNA) sound state: FM, SSG/Noise, ADPCM, Rhythm, and 86PCM activity.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc98_get_settings",
        "description": "Read all emulator hardware/runtime settings (CPU speed, machine model, GDC clock, audio buffer, FDD latency/auto-save, boot drive, DIP switches, mounted media).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pc98_set_settings",
        "description": "Update one or more emulator hardware/runtime settings and return the updated settings snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cpu_ips_limit": {"type": "integer", "description": "CPU instruction limit per second (0=Unlimited, 1000000=V30 8MHz, 2500000=386SX 16MHz, 6000000=386DX 33MHz, 20000000=486DX2 66MHz)"},
                "turbo": {"type": "boolean", "description": "Shortcut for Unlimited CPU speed when true"},
                "machine_model": {"type": "integer", "enum": [0, 1, 2], "description": "0=Digital 8-color, 1=Analog 16-color, 2=256-color PEGC"},
                "gdc_clock_override": {"type": "integer", "enum": [-1, 0, 1, 2, 3], "description": "-1=Auto (Guest), 0..3=Force clock"},
                "opna_buffer_ms": {"type": "integer", "description": "Sound buffer duration in ms (20..500)"},
                "fdd_latency": {"type": "boolean", "description": "Enable/disable 2HD FDD latency emulation"},
                "fdd_auto_save": {"type": "boolean", "description": "Enable/disable automatic FDD write flushing"},
                "boot_drive": {"type": "string", "description": "'fdd1', 'hdd1', or ''/'auto'"},
                "dipsw": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 3,
                    "maxItems": 3,
                    "description": "3-byte DIPSW values [SW1, SW2, SW3] (active-low: 0=ON, 1=OFF)",
                },
                "reboot": {"type": "boolean", "description": "Cold reset when changing machine_model or dipsw (default true)"},
            },
        },
    },
]


TOOLS.append(dict(
    name="pc98_get_midi_state",
    description="Read MPU-401 MIDI enable state, winmm.dll open status, TX byte/message counters, and recent MIDI events.",
    inputSchema={"type": "object", "properties": {}},
))
TOOLS.append(dict(
    name="pc98_bios_compare",
    description="Run fixed genuine vs clean BIOS calls on local disposable Unicorn sessions. "
                "Requires the source tree, local ROMs and built differential rig. Does not resume the GUI.",
    inputSchema={"type": "object", "additionalProperties": False,
                 "properties": {"suite": {"type": "string", "enum": ["keyboard", "display"]}}},
))
TOOLS.append(pc98_debug.GUIDE_TOOL)
BASE_TOOLS = TOOLS.copy()
TOOLS.extend(pc98_debug.TOOLS)

DIRECT_READ_TOOLS = frozenset({
    "pc98_get_state",
    "pc98_get_opna_state",
    "pc98_get_midi_state",
    "pc98_get_settings",
    "pc98_read_tvram",
    "pc98_read_memory",
    "pc98_disassemble",
    "pc98_get_crt_info",
    "pc98_get_gdc_state",
})


_comparison_lock = threading.Lock()


def compare_bios(args):
    suite = args.get("suite", "keyboard")
    if suite not in ("keyboard", "display") or set(args) - {"suite"}:
        raise ValueError("expected keyboard or display suite only")
    root = Path(__file__).resolve().parents[2]
    script = Path("unicorn-harness/diff/bios_compare.py")
    if getattr(sys, "frozen", False) or not (root / script).is_file():
        return dict(status="unavailable", reason="Run the debugger from the source checkout.")
    cmd = [sys.executable, str(script), "--suite", suite]
    if sys.platform == "win32":
        cmd = ["wsl.exe", "--cd", str(root), "--exec", ".venv/bin/python",
               script.as_posix(), "--suite", suite]
        if os.getenv("PC98_GENUINE_DIR"):
            directory = Path(os.environ["PC98_GENUINE_DIR"]).resolve()
            if not directory.is_relative_to(root):
                return dict(status="unavailable", reason="Choose a local ROM directory under the checkout for WSL.")
            cmd.extend(["--genuine-dir", directory.relative_to(root).as_posix()])
    elif os.getenv("PC98_GENUINE_DIR"):
        cmd.extend(["--genuine-dir", str(Path(os.environ["PC98_GENUINE_DIR"]).resolve())])
    if not _comparison_lock.acquire(blocking=False):
        return dict(status="busy")
    try:
        result = subprocess.run(cmd, cwd=root, capture_output=True, timeout=60,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode in (0, 2):
            return json.loads(result.stdout)
        return dict(status="incomplete", reason="Probe process failed")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return dict(status="incomplete", reason="Probe unavailable or timed out")
    finally:
        _comparison_lock.release()


def start_mcp_server(window, host="127.0.0.1", port=9800):
    dispatcher = _UiDispatcher(window)
    available = hasattr(getattr(window, "lib", None), "pc98_debug_read")
    guide = pc98_debug.guide(available)
    advertised = TOOLS if available else BASE_TOOLS

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # noqa: A002
            return  # keep terminal clean

        def _send_json(self, status, obj):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path == "/health":
                self._send_json(200, {"ok": True, "server": "pc98-back-console"})
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                req = json.loads(raw.decode("utf-8"))
            except Exception:  # noqa: BLE001
                self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                return
            try:
                QtCore.QMetaObject.invokeMethod(
                    window, "_pulse_mcp_lamp", QtCore.Qt.QueuedConnection)
            except Exception:  # noqa: BLE001
                pass

            req_id = req.get("id")
            method = req.get("method", "")
            params = req.get("params") or {}

            if method == "initialize":
                self._send_json(200, {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "instructions": guide["instructions"],
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "pc98-back-console", "version": "0.1.0"},
                    },
                })
                return

            if method.startswith("notifications/"):
                self.send_response(202)
                self.end_headers()
                return

            if method == "tools/list":
                self._send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {"tools": advertised}})
                return

            if method == "tools/call":
                name = params.get("name", "")
                args = params.get("arguments") or {}
                try:
                    if name == "pc98_debug_guide":
                        res = guide
                    elif name == "pc98_bios_compare":
                        res = compare_bios(args)
                    elif name in DIRECT_READ_TOOLS:
                        res = window.mcp_call_tool(name, args)
                    else:
                        res = dispatcher.call(lambda: window.mcp_call_tool(name, args))
                    if isinstance(res, dict) and res.get("_image_png"):
                        b64 = base64.b64encode(res["_image_png"]).decode("ascii")
                        content = [{"type": "image", "data": b64, "mimeType": "image/png"}]
                    else:
                        text = json.dumps(res, indent=2) if not isinstance(res, str) else res
                        content = [{"type": "text", "text": text}]
                    self._send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {"content": content}})
                except Exception as exc:  # noqa: BLE001
                    self._send_json(200, {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]},
                    })
                return

            self._send_json(200, {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })

    srv = ThreadingHTTPServer((host, port), Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True, name="pc98-mcp-http")
    th.start()
    return srv, th
