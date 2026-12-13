#!/usr/bin/env python3
"""One-shot CLI debugger for pc98_core (#59).

Supports execution breakpoints, memory write watchpoints, on-demand C-side
instruction/INT ring-buffer dumps, automatic hang/garbage-opcode detection,
disassembly, memory dumps, and TVRAM capture in a single fast run.
"""

import argparse
import ctypes
import glob
import os
import sys

import capstone
import unicorn

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE_LIB = os.path.join(REPO_ROOT, "unicorn-harness", "core", "libunicorn_pc98.so")


class Pc98Config(ctypes.Structure):
    _fields_ = [
        ("ext_mib", ctypes.c_uint32),
        ("a20_enabled", ctypes.c_int),
        ("gdc_vsync", ctypes.c_int),
        ("gdc_vsync_period", ctypes.c_int),
        ("timer_irq", ctypes.c_int),
        ("timer_cpu_hz", ctypes.c_uint32),
        ("ide_present", ctypes.c_int),
        ("pp1284_present", ctypes.c_int),
        ("prt_ready", ctypes.c_int),
        ("gfx_enabled", ctypes.c_int),
        ("log_ports", ctypes.c_int),
        ("fd_drives_mask", ctypes.c_uint32),
    ]


class Pc98Regs(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint16) for n in (
        "ax", "bx", "cx", "dx", "si", "di", "bp", "sp",
        "cs", "ds", "es", "ss", "ip", "flags",
    )]


class Pc98StopInfo(ctypes.Structure):
    _fields_ = [
        ("reason", ctypes.c_uint32),
        ("phys_addr", ctypes.c_uint32),
        ("port", ctypes.c_uint16),
        ("value", ctypes.c_uint16),
        ("is_out", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


class Pc98WpHit(ctypes.Structure):
    _fields_ = [
        ("phys_addr", ctypes.c_uint32),
        ("value", ctypes.c_uint32),
        ("cs", ctypes.c_uint16),
        ("ip", ctypes.c_uint16),
        ("size", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


class Pc98TraceEntry(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint16) for n in (
        "cs", "ip", "ax", "bx", "cx", "dx", "ss", "sp",
    )]


class Pc98IntLogEntry(ctypes.Structure):
    _fields_ = [
        ("ticks", ctypes.c_uint64),
        ("cs", ctypes.c_uint16),
        ("ip", ctypes.c_uint16),
        ("ax", ctypes.c_uint16),
        ("bx", ctypes.c_uint16),
        ("cx", ctypes.c_uint16),
        ("dx", ctypes.c_uint16),
        ("intno", ctypes.c_uint8),
        ("pad", ctypes.c_uint8 * 3),
    ]


def load_core():
    uc_lib_dir = os.path.join(os.path.dirname(unicorn.__file__), "lib")
    for so in glob.glob(os.path.join(uc_lib_dir, "libunicorn.so*")):
        ctypes.CDLL(so, mode=ctypes.RTLD_GLOBAL)
        break
    lib = ctypes.CDLL(CORE_LIB)
    lib.pc98_config_default.argtypes = [ctypes.POINTER(Pc98Config)]
    lib.pc98_create_standalone.argtypes = [ctypes.POINTER(Pc98Config)]
    lib.pc98_create_standalone.restype = ctypes.c_void_p
    lib.pc98_destroy.argtypes = [ctypes.c_void_p]
    lib.pc98_load_bank.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
    lib.pc98_load_ide_rom.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
    lib.pc98_load_font.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
    lib.pc98_swap_media.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    lib.pc98_swap_media.restype = ctypes.c_int
    lib.pc98_reset_cpu.argtypes = [ctypes.c_void_p]
    lib.pc98_run_continue.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    lib.pc98_get_regs.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98Regs)]
    lib.pc98_mem_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32]
    lib.pc98_bp_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.pc98_wp_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    lib.pc98_wp_add.restype = ctypes.c_int
    lib.pc98_last_stop_reason.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98StopInfo)]
    lib.pc98_wp_last_hit.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98WpHit)]
    lib.pc98_trace_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.pc98_trace_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98TraceEntry), ctypes.c_uint32]
    lib.pc98_trace_read.restype = ctypes.c_uint32
    lib.pc98_int_log_read.argtypes = [ctypes.c_void_p, ctypes.POINTER(Pc98IntLogEntry), ctypes.c_uint32]
    lib.pc98_int_log_read.restype = ctypes.c_uint32
    return lib


def parse_addr(spec):
    if ":" in spec:
        seg_s, off_s = spec.split(":", 1)
        return ((int(seg_s, 16) << 4) + int(off_s, 16)) & 0xFFFFF
    return int(spec, 0) & 0xFFFFF


def parse_range(spec):
    if "-" in spec:
        a, b = spec.split("-", 1)
        return parse_addr(a), parse_addr(b)
    addr = parse_addr(spec)
    return addr, addr


def parse_addr_len(spec, default_len=64):
    parts = spec.split(":")
    if len(parts) == 3:
        return parse_addr(f"{parts[0]}:{parts[1]}"), int(parts[2], 0)
    if len(parts) == 2 and not parts[0].lower().startswith("0x") and len(parts[0]) <= 4 and len(parts[1]) <= 4:
        return parse_addr(spec), default_len
    if len(parts) == 2:
        return parse_addr(parts[0]), int(parts[1], 0)
    return parse_addr(spec), default_len


def read_mem(lib, m, phys, size):
    buf = (ctypes.c_uint8 * size)()
    lib.pc98_mem_read(m, phys, buf, size)
    return bytes(buf)


def dump_tvram(lib, m):
    tv = read_mem(lib, m, 0xA0000, 4000)
    for row in range(25):
        line = tv[row * 160:(row + 1) * 160]
        chars = [
            chr(line[j]) if (line[j + 1] == 0 and 0x20 <= line[j] < 0x7F)
            else (" " if line[j] in (0, 0x20) else "?")
            for j in range(0, 160, 2)
        ]
        s = "".join(chars).rstrip()
        if s:
            print(f"Row {row:2d}: {s}")


def main():
    ap = argparse.ArgumentParser(description="One-shot PC-98 Unicorn trace CLI")
    ap.add_argument("--fdd1", default=None)
    ap.add_argument("--fdd2", default=None)
    ap.add_argument("--hdd1", default=None)
    ap.add_argument("--ext-mib", type=int, default=15)
    ap.add_argument("--bp", action="append", default=[], help="Breakpoint (0xPHYS or SEG:OFF)")
    ap.add_argument("--wp", action="append", default=[], help="Write watchpoint (ADDR or START-END)")
    ap.add_argument("--trace", action="store_true", help="Enable C instruction/INT ring buffer")
    ap.add_argument("--auto-hang", action="store_true", help="Stop on repeated CS:IP or 0000/FFFF opcode")
    ap.add_argument("--slices", type=int, default=2000)
    ap.add_argument("--budget", type=int, default=50000)
    ap.add_argument("--last-trace", type=int, default=40)
    ap.add_argument("--last-ints", type=int, default=20)
    ap.add_argument("--disasm", action="append", default=[], help="Disasm SEG:OFF[:LEN] or 0xPHYS[:LEN]")
    ap.add_argument("--mem", action="append", default=[], help="Hex dump SEG:OFF[:LEN] or 0xPHYS[:LEN]")
    ap.add_argument("--tvram", action="store_true", help="Print TVRAM text rows")
    args = ap.parse_args()

    lib = load_core()
    cfg = Pc98Config()
    lib.pc98_config_default(ctypes.byref(cfg))
    cfg.ext_mib = args.ext_mib
    cfg.timer_irq = 1
    cfg.gdc_vsync = 1
    cfg.gfx_enabled = 1
    cfg.fd_drives_mask = 3
    m = lib.pc98_create_standalone(ctypes.byref(cfg))
    try:
        for idx in range(8):
            p = os.path.join(REPO_ROOT, "dist", "roms", f"pc98bank{idx}.bin")
            if os.path.isfile(p):
                d = open(p, "rb").read()
                lib.pc98_load_bank(m, idx, (ctypes.c_uint8 * len(d))(*d), len(d))
        ide_p = os.path.join(REPO_ROOT, "dist", "roms", "pc98ide.bin")
        if os.path.isfile(ide_p):
            d = open(ide_p, "rb").read()
            lib.pc98_load_ide_rom(m, (ctypes.c_uint8 * len(d))(*d), len(d))
        font_p = os.path.join(REPO_ROOT, "dist", "roms", "pc98font.bin")
        if os.path.isfile(font_p):
            d = open(font_p, "rb").read()
            lib.pc98_load_font(m, (ctypes.c_uint8 * len(d))(*d), len(d))
        for drv, path in ((1, args.fdd1), (2, args.fdd2), (3, args.hdd1)):
            if path:
                rc = lib.pc98_swap_media(m, drv, path.encode())
                if rc != 0:
                    print(f"swap drive {drv} failed: rc={rc}", file=sys.stderr)
                    return 2
        lib.pc98_reset_cpu(m)

        for spec in args.bp:
            lib.pc98_bp_add(m, parse_addr(spec))
        for spec in args.wp:
            s, e = parse_range(spec)
            lib.pc98_wp_add(m, s, e)
        if args.trace:
            lib.pc98_trace_enable(m, 1)

        stop = Pc98StopInfo()
        r = Pc98Regs()
        prev_pc = None
        same_count = 0
        stop_note = "budget_exhausted"
        for idx in range(args.slices):
            lib.pc98_run_continue(m, args.budget)
            lib.pc98_last_stop_reason(m, ctypes.byref(stop))
            if stop.reason in (2, 3, 4, 6):
                stop_note = f"stop_reason={stop.reason} at slice={idx}"
                break
            if args.auto_hang:
                lib.pc98_get_regs(m, ctypes.byref(r))
                pc = (r.cs << 16) | r.ip
                op2 = read_mem(lib, m, ((r.cs << 4) + r.ip) & 0xFFFFF, 2)
                if op2 in (b"\x00\x00", b"\xFF\xFF") and idx > 2:
                    stop_note = f"auto_hang(opcode={op2.hex()}) at slice={idx}"
                    break
                same_count = same_count + 1 if pc == prev_pc else 0
                prev_pc = pc
                if same_count >= 10:
                    stop_note = f"auto_hang(stuck_pc={r.cs:04X}:{r.ip:04X}) at slice={idx}"
                    break

        lib.pc98_get_regs(m, ctypes.byref(r))
        print(f"STOP: {stop_note}")
        print(
            f"REGS: CS:IP={r.cs:04X}:{r.ip:04X} AX={r.ax:04X} BX={r.bx:04X} "
            f"CX={r.cx:04X} DX={r.dx:04X} SI={r.si:04X} DI={r.di:04X} "
            f"BP={r.bp:04X} SS:SP={r.ss:04X}:{r.sp:04X} FL={r.flags:04X}"
        )
        if stop.reason == 6:
            hit = Pc98WpHit()
            lib.pc98_wp_last_hit(m, ctypes.byref(hit))
            print(
                f"WP_HIT: phys=0x{hit.phys_addr:05X} size={hit.size} "
                f"val=0x{hit.value:X} writer={hit.cs:04X}:{hit.ip:04X}"
            )

        stk = read_mem(lib, m, ((r.ss << 4) + r.sp) & 0xFFFFF, 16)
        print("STACK:", " ".join(f"{stk[j] | (stk[j + 1] << 8):04X}" for j in range(0, 16, 2)))

        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
        cur_phys = ((r.cs << 4) + r.ip) & 0xFFFFF
        print("DISASM @ PC:")
        for insn in list(md.disasm(read_mem(lib, m, cur_phys, 32), r.ip))[:8]:
            print(f"  {r.cs:04X}:{insn.address:04X}  {insn.mnemonic} {insn.op_str}")

        for spec in args.disasm:
            phys, ln = parse_addr_len(spec, 64)
            print(f"DISASM @ 0x{phys:05X} ({ln}B):")
            for insn in md.disasm(read_mem(lib, m, phys, ln), phys & 0xFFFF):
                print(f"  0x{insn.address:04X}  {insn.mnemonic} {insn.op_str}")

        for spec in args.mem:
            phys, ln = parse_addr_len(spec, 64)
            raw = read_mem(lib, m, phys, ln)
            print(f"MEM @ 0x{phys:05X} ({ln}B):")
            for off in range(0, len(raw), 16):
                print(f"  +0x{off:04X}: " + " ".join(f"{b:02X}" for b in raw[off:off + 16]))

        if args.trace:
            tbuf = (Pc98TraceEntry * args.last_trace)()
            nt = lib.pc98_trace_read(m, tbuf, args.last_trace)
            print(f"TRACE (last {nt}):")
            for k in range(nt):
                e = tbuf[k]
                print(f"  {e.cs:04X}:{e.ip:04X} AX={e.ax:04X} BX={e.bx:04X} CX={e.cx:04X} DX={e.dx:04X} SS:SP={e.ss:04X}:{e.sp:04X}")
            ibuf = (Pc98IntLogEntry * args.last_ints)()
            ni = lib.pc98_int_log_read(m, ibuf, args.last_ints)
            print(f"INTS (last {ni}):")
            for k in range(ni):
                e = ibuf[k]
                print(f"  INT {e.intno:02X}h at {e.cs:04X}:{e.ip:04X} AX={e.ax:04X} BX={e.bx:04X} CX={e.cx:04X} DX={e.dx:04X}")

        if args.tvram:
            dump_tvram(lib, m)
    finally:
        lib.pc98_destroy(m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
