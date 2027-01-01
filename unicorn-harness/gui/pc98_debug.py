# SPDX-License-Identifier: GPL-2.0-or-later
"""Back Console debugger. All state-changing calls run on the Qt thread."""
import ctypes as C
import time
from collections import deque

from PySide6 import QtCore

GUIDE_TOOL = dict(
    name="pc98_debug_guide",
    description="Read-only. Check debugger availability and get PC-98 troubleshooting workflows before running the guest.",
    inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
)


def guide(available):
    if not available:
        return dict(available=False, instructions=(
            "Start with pc98_get_state. The loaded core lacks extended debugging. "
            "Rebuild the core and restart the GUI to enable it. See pc98_debug_guide."))
    return dict(
        available=True,
        instructions="Start with pc98_diagnose before reset or resume. Call pc98_debug_guide for workflows.",
        workflows={
            "hang": "Use pc98_find_loop and pc98_io_log. A polling loop may be a normal wait.",
            "black_screen": "Check pc98_display_diagnose and pc98_screenshot for page, palette and GDC state.",
            "memory": "Check pc98_last_writer and pc98_memory_origin. For CPU writes enable pc98_history "
                      "with detail=true before reproduction. Missing history is inconclusive.",
            "disk": "Correlate pc98_disk_log with pc98_bios_log and pc98_io_log.",
            "reproduce": "Use copied media. pc98_run_until resumes the guest. Poll op=status or use op=cancel.",
            "reverse": "Pause for pc98_checkpoint and pc98_restore. pc98_reverse op=back undoes up to "
                       "eight recorded op=step calls. Host disk writes cannot be undone.",
            "compare": "Run pc98_bios_compare for paired BIOS calls. Use pc98_compare for existing event arrays.",
        },
        limits="History retains 4096 events. Recording affects timing. Restore prior recording and detail settings.",
        spec="spec/debugger.md",
    )


LIMIT = {"type": "integer", "minimum": 1, "maximum": 4096}
ADDRESS = {"type": ["integer", "string"]}
EVENTS = {"type": "array", "items": {"type": "object"}, "maxItems": 4096}
UNTIL = {"type": "array", "minItems": 1, "maxItems": 32, "items": {
    "type": "object", "required": ["event"], "properties": {
        "event": {"enum": ["execute", "memory_write", "cpu_error", "disk_error", "stall"]},
        "address": ADDRESS, "milliseconds": {"type": "integer", "minimum": 1}}}}
SPECS = {
    "history": ("Read rolling events. Enable detail before CPU/write tracing.",
                dict(limit=LIMIT, recording={"type": "boolean"}, detail={"type": "boolean"}, clear={"type": "boolean"})),
    "io_log": ("Read decoded I/O events.", dict(limit=LIMIT)),
    "bios_log": ("Read interrupts and observed returns.", dict(limit=LIMIT)),
    "disk_log": ("Read INT 1Bh, FDC and IDE events.", dict(limit=LIMIT)),
    "last_writer": ("Find latest recorded write covering address.", dict(address=ADDRESS)),
    "memory_origin": ("Trace data reads, transforms, self-modification and FDC/IDE DMA. Enable history detail before tracing CPU copies.", dict(address=ADDRESS)),
    "find_loop": ("Find a repeated instruction suffix. Uses blocks in lightweight mode.", {}),
    "display_diagnose": ("Inspect CRT pages, GDC and rendered output.", {}),
    "diagnose": ("Start here before reset or resume. Read CPU stop, events, loop and display. See pc98_debug_guide.", {}),
    "compare": ("Compare reference events with observed or current history.",
                dict(reference=EVENTS, observed=EVENTS)),
    "checkpoint": ("Save paused guest in RAM. No host file rollback.", {}),
    "restore": ("Restore paused guest checkpoint. Rejects changed disks.", {}),
    "reverse": ("Record one step or undo a recorded step while paused.",
                dict(op={"enum": ["step", "back"]})),
    "run_until": ("Start conditional run, poll status or cancel. Stops at timeout.",
                  dict(op={"enum": ["start", "status", "cancel"]}, until=UNTIL,
                       timeout_ms={"type": "integer", "minimum": 1, "maximum": 120000})),
}
TOOLS = [dict(name="pc98_" + name, description=desc, inputSchema={
    "type": "object", "properties": props, "additionalProperties": False,
    "required": [k for k in props if k in ("reference", "address") or name == "reverse"]})
    for name, (desc, props) in SPECS.items()]

REGS = "ax bx cx dx si di bp sp cs ds es ss ip flags".split()
KINDS = ("", "int", "in", "out", "code", "write", "error", "fdc", "ide", "read", "gap")
SERVICES = {0x18: "keyboard/display", 0x1b: "disk", 0x1c: "clock",
            0x1f: "extended BIOS", 0x21: "DOS", 0x33: "mouse", 0xad: "GPUT2"}
DOS = {0x3d: "open", 0x3e: "close", 0x3f: "read", 0x40: "write",
       0x48: "allocate", 0x49: "free", 0x4a: "resize", 0x4c: "exit"}


class Event(C.Structure):
    _fields_ = [("seq", C.c_uint64), ("ticks", C.c_uint64)] + [
        (key, C.c_uint32) for key in ("kind", "address", "value", "size", "aux")
    ] + [(key, C.c_uint16) for key in REGS]


def bind(lib):
    if not hasattr(lib, "pc98_debug_read"):
        return
    for name, types in {
        "blocks": [C.POINTER(C.c_uint32), C.c_uint],
        "flags": [], "read": [C.POINTER(Event), C.c_uint],
        "config": [C.c_int, C.c_int], "trap": [C.c_int], "slot": [C.c_uint, C.c_int],
    }.items():
        fn = getattr(lib, "pc98_debug_" + name)
        fn.argtypes = [C.c_void_p, *types]
        fn.restype = None if name == "trap" else C.c_int


def decode(events, ports):
    pending = []
    for e in events:
        kind = KINDS[e.kind]
        row = dict(seq=e.seq, ticks=e.ticks, kind=kind, cs=e.cs, ip=e.ip,
                   address=e.address, value=e.value, size=e.size)
        if kind in ("in", "out"):
            row["device"] = ports.get(e.address, "OPNA" if 0x188 <= e.address <= 0x18e else "unknown")
        else:
            row["regs"] = {k: getattr(e, k) for k in REGS}
        if kind == "code":
            row["bytes"] = (e.value | (e.aux << 32)).to_bytes(8, "little")[:e.size].hex()
        if kind == "read":
            row.pop("value")  # address observation, never issue an extra MMIO read
        if kind == "int":
            row["service"] = SERVICES.get(e.address, "interrupt/exception")
            row["ah"] = ah = e.ax >> 8
            if e.address == 0x21:
                row["operation"] = DOS.get(ah, "unknown")
            if e.address == 0x1b:
                row.update(operation={5: "write", 6: "read"}.get(ah & 15, "other"),
                           daua=e.ax & 255, buffer=f"{e.es:04X}:{e.bp:04X}", count=e.bx)
            pending.append(row)
        elif kind == "code" and pending:
            call = pending[-1]
            if (e.cs, e.ip, e.ss, e.sp) == (call["cs"], call["ip"],
                                          call["regs"]["ss"], call["regs"]["sp"]):
                pending.pop()["return"] = dict(regs=row["regs"], carry=bool(e.flags & 1))
        elif kind == "ide":
            cmd = e.value & 255
            row.update(operation={0x20: "read", 0x30: "write", 0xc8: "read", 0xca: "write",
                                  0xec: "identify", 0x40: "verify"}.get(cmd, "other"),
                       command=cmd, drive=1 + ((e.value >> 8) & 1), lba=e.aux)
            if e.size:
                row.update(phase="dma", sector_offset=e.value >> 16)
            else:
                row.update(phase="pio_end" if e.value & 512 else "command", status=e.value >> 16)
        elif kind == "fdc":
            row.update(operation="read" if e.value & 255 == 6 else "write",
                       drive=1 + ((e.value >> 8) & 3), status=e.value >> 16,
                       chrn=list(e.aux.to_bytes(4, "little")))
        yield row


def loop(pcs):
    for n in range(1, min(256, len(pcs) // 3) + 1):
        if pcs[-3*n:] == pcs[-n:] * 3:
            count = 3
            while (count+1)*n <= len(pcs) and pcs[-(count+1)*n:-count*n] == pcs[-n:]:
                count += 1
            return dict(period=n, repetitions=count, path=pcs[-n:], suspected_wait=True)
    return dict(period=None, samples=len(pcs))


def address(value):
    a = int(value, 0) if isinstance(value, str) else value
    if type(a) is not int or not 0 <= a <= 0xffffffff:
        raise ValueError("expected a 32-bit address")
    return a


def lane(name, offset):
    """Map aliased x86 byte lanes to a register family."""
    if name in ("ah", "bh", "ch", "dh", "al", "bl", "cl", "dl"):
        return name[0] + "x", offset + int(name.endswith("h"))
    return name.removeprefix("e"), offset


def writes_lane(name, target):
    family, start = lane(name, 0)
    if family != target[0]:
        return False
    width = 4 if name.startswith("e") else 2
    if len(name) == 2 and name[1] in "hl":
        width = 1
    return start <= target[1] < start + width


def dependency(rows, index, offset, md):
    """Walk backwards from a store, stopping at an unknown register definition."""
    import capstone as cs
    target = None
    transforms = []
    reads = []
    for i in range(index-1, -1, -1):
        row = rows[i]
        if row["kind"] == "read":
            reads.append(row)
            continue
        if row["kind"] in ("gap", "int", "error"):
            break
        if row["kind"] != "code":
            continue
        if row["size"] > 8 or not row["size"]:
            break
        ins = next(md.disasm(bytes.fromhex(row["bytes"]), 0, 1), None)
        if not ins or ins.size != row["size"]:
            break
        op = ins.mnemonic.split()[-1]
        operands = ins.operands
        if target is None:
            if (row["cs"], row["ip"]) != (rows[index]["cs"], rows[index]["ip"]):
                break
            if op.startswith("stos"):
                target = ("ax", offset)
                reads.clear()
                continue
        else:
            family, pos = target
            written = [ins.reg_name(reg) for reg in ins.regs_access()[1]]
            if not any(writes_lane(reg, target) for reg in written):
                reads.clear()
                continue
            if not operands or operands[0].type != cs.CS_OP_REG:
                break
            dest, start = lane(ins.reg_name(operands[0].reg), 0)
            if dest != family or not start <= pos < start + operands[0].size:
                break
            offset = pos - start
        if op in ("xor", "add", "sub", "and", "or", "inc", "dec", "not",
                  "neg", "rol", "ror", "shl", "shr", "sar"):
            if len(operands) > 1 and operands[1].type != cs.CS_OP_IMM:
                break
            if operands[0].size != 1 and op not in ("xor", "and", "or", "not"):
                break
            transforms.append(op)
            if target is not None:
                reads.clear()
                continue
        elif op == "mov" or op.startswith(("movs", "lods")) or op == "movzx":
            if len(operands) < 2:
                break
            source = operands[1]
            if source.size <= offset:
                break
            if source.type == cs.CS_OP_REG:
                target = lane(ins.reg_name(source.reg), offset)
                reads.clear()
                continue
            if source.type != cs.CS_OP_MEM:
                break
        else:
            break
        if len(reads) == 1 and offset < reads[0]["size"]:
            return reads[0]["address"] + offset, i, transforms[::-1]
        break
    return None, index, transforms[::-1]


def writer_index(rows, end, addr):
    for i in range(end - 1, -1, -1):
        row = rows[i]
        if row["kind"] == "gap":
            return None
        if row["kind"] != "write" and not (
                row["kind"] in ("fdc", "ide") and row["operation"] == "read"):
            continue
        if 0 <= addr - row["address"] < row["size"]:
            return i
    return None


def origin(rows, addr, follow):
    import capstone as cs
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_16)
    md.detail = True
    chain = []
    # Retain the historical order of reads: overwriting a source between a
    # load and a later store must not change the value's original dependency.
    start = next((j+1 for j in range(len(rows)-1, -1, -1) if rows[j]["kind"] == "gap"), 0)
    rows = rows[start:]
    end = len(rows)
    truncated = False
    while (i := writer_index(rows, end, addr)) is not None:
        if len(chain) == 64:
            truncated = True
            break
        r = rows[i]
        hits = [j for j, e in enumerate(rows) if e["kind"] == "code" and
                0 < e["size"] <= 15 and 0 <= addr-e["address"] < e["size"]]
        event = dict(r, byte=addr, previously_executed=any(j < i for j in hits),
                     executed_after=any(j > i for j in hits))
        chain.append(event)
        if r["kind"] != "write":
            event["offset"] = r.get("sector_offset", 0) + addr-r["address"]
            break
        if not follow:
            break
        src, end, ops = dependency(rows, i, addr-r["address"], md)
        event["transforms"] = ops
        if src is None:
            break
        event["source"] = addr = src
    return dict(writer=chain[0] if chain else None, chain=chain,
                truncated=truncated, scope="recorded events only")


def compare(left, right):
    def normalized(row):
        return {k: v for k, v in row.items() if k not in ("seq", "ticks")}
    for i in range(max(len(left), len(right))):
        a = left[i] if i < len(left) else None
        b = right[i] if i < len(right) else None
        if a is None or b is None or normalized(a) != normalized(b):
            return dict(equal=False, index=i, reference=a, observed=b)
    return dict(equal=True, count=len(left))


class Debugger:
    def __init__(self, window, ports, reg_type, stop_type):
        self.w = window
        self.lib = window.lib
        self.m = window.machine
        self.ports = ports
        self.regs = reg_type()
        self.stop = stop_type()
        self.stack = deque(maxlen=8)
        self.recording = True
        self.detail = False
        self.result = dict(active=False, reason="idle")
        self.temporary = []
        self.timer = QtCore.QTimer(window)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self.poll)

    def blocks(self, limit):
        buf = (C.c_uint32 * limit)()
        n = self.lib.pc98_debug_blocks(self.m, buf, limit)
        return buf[:n]

    def find_loop(self, rows):
        if self.detail:
            pcs = [(r["cs"], r["ip"]) for r in rows if r["kind"] == "code"]
            return dict(source="instructions", **loop(pcs))
        return dict(source="blocks", **loop(self.blocks(4096)))

    def history(self, limit=4096):
        buf = (Event * limit)()
        n = self.lib.pc98_debug_read(self.m, buf, limit)
        if n < 0:
            raise RuntimeError("history unavailable")
        return list(decode(buf[:n], self.ports))

    def display(self, rows=None):
        flags = self.lib.pc98_debug_flags(self.m)
        if rows is None:
            rows = self.history()
        writes = [r for r in rows if r["kind"] == "write" and
                  (0xa0000 <= r["address"] < 0xa4000 or
                   0xa8000 <= r["address"] < 0xc0000 or
                   0xe0000 <= r["address"] < 0xe8000)]
        crt = self.w.mcp_call_tool("pc98_get_crt_info", {})["gfx"]
        gdc = self.w.mcp_call_tool("pc98_get_gdc_state", {})
        buf = (C.c_uint8 * (640 * 400 * 3))()
        size = self.lib.pc98_render_frame_rgb24(self.m, buf, len(buf), 0)
        return dict(text_enabled=bool(flags & 1), graphics_enabled=bool(flags & 2),
                    palette_all_zero=bool(flags & 4), recent_vram_writes=len(writes),
                    last_vram_write=writes[-1] if writes else None, detail=self.detail,
                    crt=crt, gdc=gdc, pages_differ=crt["draw_bank"] != crt["disp_bank"],
                    all_black=not bytes(buf).strip(b"\0") if size else None)

    def slot(self, name, args):
        if self.w.running or self.timer.isActive():
            raise ValueError("pause before using checkpoints")
        self.lib.pc98_worker_set_running(self.m, 0, 0)
        step = name == "reverse" and args.get("op") == "step"
        if name == "reverse":
            if not step and (args.get("op") != "back" or not self.stack):
                raise ValueError("no recorded step or invalid op")
            slot = (self.stack[-1] % 8 + 1 if self.stack else 1) if step else self.stack[-1]
        else:
            slot = 0
        rc = self.lib.pc98_debug_slot(self.m, slot, int(step or name == "checkpoint"))
        if rc:
            raise ValueError({-3: "disk changed", -4: "audio configuration changed"}.get(
                rc, "checkpoint unavailable"))
        if step:
            self.stack.append(slot)
            self.lib.pc98_step_into(self.m)
        elif slot:
            self.stack.pop()
        elif name == "restore":
            self.stack.clear()
        self.w._refresh_debugger()
        self.w._refresh_screen()
        self.lib.pc98_get_regs(self.m, C.byref(self.regs))
        return dict(depth=len(self.stack), cs=self.regs.cs, ip=self.regs.ip)

    def cleanup(self):
        self.timer.stop()
        if self.w.machine == self.m:
            self.lib.pc98_debug_trap(self.m, -1)
            for remove, key in self.temporary:
                remove(self.m, key)
        self.temporary.clear()
        with self.lib.lock:
            self.w._debug_running = False

    def finish(self, reason):
        self.lib.pc98_worker_set_running(self.m, 0, 0)
        self.lib.pc98_worker_take_stop(self.m, C.byref(self.stop))
        self.w.running = False
        self.cleanup()
        self.w.on_stop()
        self.lib.pc98_last_stop_reason(self.m, C.byref(self.stop))
        self.result = dict(active=False, reason=reason, stop_code=self.stop.reason,
                           history=self.history(32), blocks=self.blocks(32))
        return self.result

    def poll(self):
        if not self.timer.isActive():
            return
        if self.w.machine != self.m:
            self.cleanup()
            return
        self.lib.pc98_last_stop_reason(self.m, C.byref(self.stop))
        now = time.monotonic()
        if self.stop.reason in (2, 3, 4, 6, 7, 8):
            self.finish({2: "execute", 3: "io", 4: "magic", 6: "memory_write",
                         7: "cpu_error", 8: "disk_error"}[self.stop.reason])
        elif not self.w.running:
            self.finish("paused")
        elif now >= self.deadline:
            self.finish("timeout")
        elif self.stall:
            self.lib.pc98_get_regs(self.m, C.byref(self.regs))
            pc = self.regs.cs, self.regs.ip
            if pc != self.pc:
                self.pc, self.since = pc, now
            elif now - self.since >= self.stall:
                self.finish("stall")

    def run(self, args):
        op = args.get("op", "start")
        if op == "status":
            return self.result
        if op == "cancel":
            return self.finish("cancelled") if self.timer.isActive() else self.result
        if op != "start" or self.timer.isActive():
            raise ValueError("invalid op or run already active")
        timeout = args.get("timeout_ms", 30000)
        conditions = args.get("until", [])
        if not 1 <= len(conditions) <= 32 or type(timeout) is not int or not 1 <= timeout <= 120000:
            raise ValueError("invalid until or timeout_ms")
        traps, stalls = [], []
        for c in conditions:
            event = c["event"]
            if event in ("execute", "memory_write"):
                traps.append((event, address(c.get("address"))))
            elif event == "stall":
                ms = c.get("milliseconds")
                if type(ms) is not int or ms < 1:
                    raise ValueError("invalid stall duration")
                stalls.append(ms / 1000)
            elif event not in ("disk_error", "cpu_error"):
                raise ValueError("unknown condition")
        with self.lib.lock:
            self.w._debug_running = True
            self.w.running = False
            self.lib.pc98_worker_set_running(self.m, 0, 0)
            self.w.frame_worker.stop_pending = False
            self.lib.pc98_worker_take_stop(self.m, C.byref(self.stop))
        try:
            for event, addr in traps:
                if event == "execute":
                    rc = self.lib.pc98_bp_add(self.m, addr)
                    if rc == 0:
                        self.temporary.append((self.lib.pc98_bp_remove, addr))
                else:
                    rc = self.lib.pc98_wp_add(self.m, addr, addr)
                    if rc >= 0:
                        self.temporary.append((self.lib.pc98_wp_remove, rc))
                if rc < 0:
                    raise RuntimeError("cannot install trap")
            self.lib.pc98_debug_trap(self.m, int(any(c["event"] == "disk_error" for c in conditions)))
            self.stall = min(stalls, default=None)
            self.pc = None
            self.deadline = time.monotonic() + timeout / 1000
            self.result = dict(active=True)
            self.w.on_boot()
            self.lib.pc98_worker_set_running(self.m, 1, self.w.cpu_ips_limit)
            self.timer.start()
            return self.result
        except Exception:
            self.w.running = False
            self.cleanup()
            self.result = dict(active=False, reason="setup_error")
            raise

    def call(self, name, args):
        if not hasattr(self.lib, "pc98_debug_read"):
            raise RuntimeError("rebuild the PC-98 core for debugger support")
        if name == "run_until":
            return self.run(args)
        if name in ("checkpoint", "restore", "reverse"):
            return self.slot(name, args)
        if name == "display_diagnose":
            return self.display()
        limit = args.get("limit", 128)
        if type(limit) is not int or not 1 <= limit <= 4096:
            raise ValueError("limit must be 1..4096")
        if name == "history":
            detail = args.get("detail", self.detail)
            clear = args.get("clear", False)
            recording = args.get("recording", self.recording or detail)
            if any(type(value) is not bool for value in (recording, detail, clear)):
                raise ValueError("expected boolean")
            detail = recording and detail
            if self.lib.pc98_debug_config(self.m, int(detail) if recording else -1, int(clear)):
                raise RuntimeError("cannot install debug hooks")
            self.recording = recording
            self.w.debug_recording.setChecked(recording)
            self.detail = detail
            self.w.debug_detail.setChecked(detail)
            return dict(recording=recording, detail=detail, events=self.history(limit),
                        blocks=self.blocks(limit))
        if name == "compare" and "observed" in args:
            return compare(args["reference"], args["observed"])
        rows = self.history()
        if name == "compare":
            return compare(args["reference"], rows[-len(args["reference"]):])
        if name in ("last_writer", "memory_origin"):
            result = origin(rows, address(args.get("address")), name == "memory_origin")
            return dict(result, recording=self.recording, detail=self.detail,
                        status="observed" if result["writer"] else "unknown")
        if name == "find_loop":
            return self.find_loop(rows)
        if name == "diagnose":
            state = self.w.mcp_call_tool("pc98_get_state", {})
            return dict(stop=state["stop"], regs=state["regs_hex"], counters=state["counters"],
                        loop=self.find_loop(rows), display=self.display(rows), blocks=self.blocks(32), history=rows[-16:],
                        detail=self.detail, recording=self.recording)
        if name == "disk_log":
            rows = [r for r in rows if r["kind"] in ("fdc", "ide") or
                    (r["kind"] == "int" and r["address"] == 0x1b)]
        elif name == "bios_log":
            rows = [r for r in rows if r["kind"] == "int"]
        elif name == "io_log":
            rows = [r for r in rows if r["kind"] in ("in", "out")]
        return dict(events=rows[-limit:])
