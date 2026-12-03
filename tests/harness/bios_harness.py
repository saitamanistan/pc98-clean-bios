#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Headless CPU+ROM harness for the BIOS (spec layer 0):
Unicorn Engine, 16-bit, stubbed port I/O - the same approach
and style as the BASIC harness (basic/tools/harness.py), so
the two read as one family.

The machine model is the fork's bank container, reduced to
what the minimal BIOS touches:

  - 1 MiB of RAM; banks 5-7 of the image set are placed at
    E8000h (the always-mapped window), the switchable F8000h
    window starts on bank 4 (ITF) and follows writes to the
    bank ports 43Dh/43Fh exactly as the emulator contract
    specifies (43Dh: 02h -> top bank, 00h/10h/18h -> ITF;
    43Fh with (v & F0h) == E0h -> bank (v >> 1) & 7).
  - Port stubs: text GDC status read at 60h (FIFO empty;
    the 62h read is FIFO data and returns 00h when empty),
    the 8251
    keyboard (a receive queue the case feeds), the 1 MB
    floppy interface as a small command state machine
    (SPECIFY / RECALIBRATE / SEEK / SENSE INTERRUPT /
    READ ID / READ against a one-sector media store), the
    PIC/PIT and everything else as accept-and-forget.
  - No interrupts are delivered.  A case that needs the
    keyboard ISR runs it by invoking the IVT entry directly
    (the handler is exercised; only the delivery mechanism
    is substituted, and the case record says so).

Cases are the CORE-* entries of tests/cases.json.  Results
are printed as JSON lines for tests/run_tests.py.  A case
whose bank image has not been built yet fails with that
reason - the expected state until the M0 stages land.

Debug: --verbose prints the port-access log of each case.
"""
import argparse
import json
import os
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE, UC_HOOK_INSN
from unicorn.x86_const import (
    UC_X86_INS_IN, UC_X86_INS_OUT,
    UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX,
    UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP, UC_X86_REG_SP,
    UC_X86_REG_IP, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES,
    UC_X86_REG_SS, UC_X86_REG_EFLAGS,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BANKS_DIR = os.path.join(ROOT, "build", "banks")
RESULT_PHYS = 0x70000
BUDGET = 20_000_000


def load_banks():
    banks = []
    for b in range(8):
        path = os.path.join(BANKS_DIR, "pc98bank%d.bin" % b)
        if not os.path.exists(path):
            return None
        data = open(path, "rb").read()
        if len(data) != 32768:
            return None
        banks.append(data)
    return banks


class FDStub:
    """The 1 MB floppy interface, command level (ports 90h
    MSR, 92h data, 94h status/control).  Media is a single
    sector store: {(c, h, r): bytes} plus its size code N."""

    def __init__(self, media):
        self.media = media  # None = no disk
        self.reset()

    def reset(self):
        self.cmd = None
        self.params = []
        self.need = 0
        self.data_out = bytearray()
        self.result = bytearray()
        self.seek_done = False

    def msr(self):
        if self.data_out or self.result:
            return 0xD0  # RQM | DIO | BUSY
        return 0x80      # RQM

    def status(self):
        val = 0x04 | 0x40
        if self.media is not None:
            val |= 0x10  # READY
        return val

    def write_data(self, byte):
        if self.cmd is None:
            self.cmd = byte
            self.params = []
            self.need = {0x03: 2, 0x07: 1, 0x0F: 2, 0x08: 0,
                         0x0A: 1, 0x4A: 1, 0x06: 8, 0x46: 8}.get(byte, 0)
            if byte == 0x08:  # SENSE INTERRUPT completes at once
                self.result = bytearray([0x20, 0x00])
                self.cmd = None
            elif self.need == 0:
                self.cmd = None
            return
        self.params.append(byte)
        if len(self.params) < self.need:
            return
        cmd, p = self.cmd, self.params
        self.cmd = None
        self.execute(cmd, p)

    def execute(self, cmd, p):
        if cmd == 0x03:      # SPECIFY: accept
            return
        if cmd in (0x07, 0x0F):  # RECALIBRATE / SEEK: complete
            self.seek_done = True
            return
        if cmd in (0x0A, 0x4A):  # READ ID
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, 0, 0, 0, 0])
            else:
                n = self.media["n"]
                self.result = bytearray([0, 0, 0, 0, 0, 1, n])
            return
        if cmd in (0x06, 0x46):  # READ
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, 0, 0, 0, 0])
                return
            c, h, r, n = p[1], p[2], p[3], p[4]
            data = self.media["sectors"].get((c, h, r))
            if data is None:
                self.result = bytearray([0x40, 0x04, 0, c, h, r, n])
                return
            self.data_out = bytearray(data)
            self.result = bytearray([0, 0, 0, c, h, r, n])
            return
        # anything else: no result, treated as accepted

    def read_data(self):
        if self.data_out:
            byte = self.data_out.pop(0)
            if not self.data_out:
                pass  # result bytes follow on the next reads
            return byte
        if self.result:
            return self.result.pop(0)
        return 0xFF


class Machine:
    def __init__(self, banks, media=None, verbose=False):
        self.banks = banks
        self.verbose = verbose
        self.port_log = []
        self.uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc = self.uc
        uc.mem_map(0, 0x100000)
        uc.mem_write(0xE8000, banks[5] + banks[6] + banks[7])
        self.window = 4
        uc.mem_write(0xF8000, banks[4])
        self.fdc = FDStub(media)
        self.kbd_rx = bytearray()
        self.stop_addrs = set()
        self.stop_on_magic = False
        self.stopped = None
        uc.hook_add(UC_HOOK_CODE, self._code_hook)
        uc.hook_add(UC_HOOK_INSN, self._in_hook, None, 1, 0, UC_X86_INS_IN)
        uc.hook_add(UC_HOOK_INSN, self._out_hook, None, 1, 0, UC_X86_INS_OUT)

    # -- ports ------------------------------------------------------
    def _set_window(self, bank):
        self.window = bank
        self.uc.mem_write(0xF8000, self.banks[bank])

    def port_in(self, port):
        self.port_log.append(("in", port))
        if port == 0x60:
            return 0x04  # text GDC status: FIFO empty
        if port == 0x62:
            return 0x00  # text GDC FIFO data: empty
        if port == 0x43:
            val = 0x85   # TXRDY | TXEMPTY | DSR
            if self.kbd_rx:
                val |= 0x02  # RXRDY
            return val
        if port == 0x41:
            return self.kbd_rx.pop(0) if self.kbd_rx else 0
        if port == 0x90:
            return self.fdc.msr()
        if port == 0x92:
            return self.fdc.read_data()
        if port == 0x94:
            return self.fdc.status()
        if port == 0xBE:
            return 0xFC  # 1 MB interface selected
        return 0xFF

    def port_out(self, port, value):
        self.port_log.append(("out", port, value))
        if port == 0x43D:
            if value in (0x02, 0x12):
                self._set_window(7)
            elif value in (0x00, 0x10, 0x18):
                self._set_window(4)
        elif port == 0x43F:
            if (value & 0xF0) == 0xE0:
                self._set_window((value >> 1) & 7)
        elif port == 0x92:
            self.fdc.write_data(value)
        elif port == 0x94:
            if not (value & 0x80):
                self.fdc.reset()

    def _in_hook(self, uc, port, size, _ud):
        val = self.port_in(port)
        return val & (0xFF if size == 1 else 0xFFFF)

    def _out_hook(self, uc, port, size, value, _ud):
        self.port_out(port, value & (0xFF if size == 1 else 0xFFFF))

    # -- execution ----------------------------------------------------
    def _code_hook(self, uc, address, size, _ud):
        if address in self.stop_addrs:
            self.stopped = address
            uc.emu_stop()
            return
        if self.stop_on_magic:
            if uc.mem_read(RESULT_PHYS, 2) == b"\x0d\xd0":
                self.stopped = "magic"
                uc.emu_stop()

    def run(self, cs, ip, budget=BUDGET):
        uc = self.uc
        uc.reg_write(UC_X86_REG_CS, cs)
        uc.reg_write(UC_X86_REG_IP, ip)
        try:
            uc.emu_start(cs * 16 + ip, 0, count=budget)
        except Exception:
            pass  # HLT and friends: the assertions decide

    def invoke(self, seg, off, regs=None, budget=BUDGET):
        """Far-call seg:off as an interrupt handler would be
        entered: FLAGS/CS/IP pushed, return to a HLT cell."""
        uc = self.uc
        ret_seg, ret_off = 0x0800, 0x0000
        uc.mem_write(ret_seg * 16 + ret_off, b"\xf4")
        ss, sp = 0x0900, 0x8000
        flags = 0x0202
        stack = struct.pack("<HHH", ret_off, ret_seg, flags)
        uc.mem_write(ss * 16 + sp - 6, stack)
        uc.reg_write(UC_X86_REG_SS, ss)
        uc.reg_write(UC_X86_REG_SP, sp - 6)
        for reg, val in (regs or {}).items():
            uc.reg_write(reg, val)
        self.stop_addrs = {ret_seg * 16 + ret_off}
        self.run(seg, off, budget)
        self.stop_addrs = set()

    def word(self, phys):
        return struct.unpack("<H", self.uc.mem_read(phys, 2))[0]

    def byte(self, phys):
        return self.uc.mem_read(phys, 1)[0]


# ---------------------------------------------------------------- cases

def build_probe_ipl():
    """Assemble tests/mb/probe-ipl.S with the gcc-ia16
    toolchain (the same probe the fork leg boots).  Returns
    the binary, or None when the toolchain is unavailable."""
    src = os.path.join(ROOT, "tests", "mb", "probe-ipl.S")
    outdir = os.path.join(ROOT, "build", "harness-probes")
    os.makedirs(outdir, exist_ok=True)
    obj = os.path.join(outdir, "probe-ipl.o")
    elf = os.path.join(outdir, "probe-ipl.elf")
    binp = os.path.join(outdir, "probe-ipl.bin")
    env = dict(os.environ)
    if os.environ.get("IA16_BIN"):
        env["PATH"] = os.environ["IA16_BIN"] + ":" + env["PATH"]
    if os.environ.get("IA16_LIB"):
        env["LD_LIBRARY_PATH"] = os.environ["IA16_LIB"]
    try:
        subprocess.run(["ia16-elf-gcc", "-march=i8086", "-c", src, "-o", obj],
                       check=True, env=env, capture_output=True)
        subprocess.run(["ia16-elf-ld", "-Ttext", "0x0", "-o", elf, obj],
                       check=True, env=env, capture_output=True)
        subprocess.run(["ia16-elf-objcopy", "-O", "binary", elf, binp],
                       check=True, env=env, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return open(binp, "rb").read()


def case_selftest():
    """Synthetic ROM through the loader and the port hooks:
    read the GDC status, switch the F8000h window to bank 7,
    leave a marker, halt."""
    code = bytes([
        0xB8, 0x00, 0x70,        # mov ax, 7000h
        0x8E, 0xD8,              # mov ds, ax
        0xE4, 0x60,              # in al, 60h
        0xA2, 0x00, 0x00,        # mov [0], al
        0xBA, 0x3D, 0x04,        # mov dx, 043dh
        0xB0, 0x02,              # mov al, 2
        0xEE,                    # out dx, al
        0xF4,                    # hlt
    ])
    banks = [bytes(32768) for _ in range(8)]
    banks[5] = code + bytes(32768 - len(code))
    m = Machine(banks)
    m.run(0xE800, 0x0000, budget=1000)
    if m.byte(RESULT_PHYS) != 0x04:
        return "fail", "GDC status stub returned 0x%02x, want 0x04" \
            % m.byte(RESULT_PHYS)
    if m.window != 7:
        return "fail", "port 43dh write did not switch the window to bank 7"
    return "pass", "loader, IN/OUT hooks and the bank window switch work"


def run_post(m):
    """Run from the reset vector until POST hands over to the
    BASIC bank (F8000h reached with bank 2 in the window).
    The machine's own code hook stays registered alongside;
    this adds the hand-over stop condition."""
    def hook(uc, address, size, ud):
        if address == 0xF8000 and m.window == 2:
            m.stopped = "basic"
            uc.emu_stop()

    m.uc.hook_add(UC_HOOK_CODE, hook)
    m.run(0xF800, 0x7FF0)
    return m.stopped


def ivt(m, vector):
    off = m.word(vector * 4)
    seg = m.word(vector * 4 + 2)
    return seg, off


def need_banks(banks):
    if banks is None:
        return "bank image not built (build/banks missing)"
    return None


def case_post_wa(banks):
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    problems = []
    seg18, _ = ivt(m, 0x18)
    seg1b, _ = ivt(m, 0x1B)
    seg1e, off1e = ivt(m, 0x1E)
    if seg18 != 0xE800:
        problems.append("IVT[18h] segment %04x want e800" % seg18)
    if seg1b != 0xE800:
        problems.append("IVT[1bh] segment %04x want e800" % seg1b)
    if (seg1e, off1e) != (0xE800, 0x000A):
        problems.append("IVT[1eh] = %04x:%04x want e800:000a" % (seg1e, off1e))
    if m.byte(0x0500) != 0:
        problems.append("[0500] = %02x want 00" % m.byte(0x0500))
    head, tail = m.word(0x0524), m.word(0x0526)
    if head != tail or not (0x0502 <= head <= 0x0521):
        problems.append("key buffer head/tail %04x/%04x not an empty "
                        "in-range pair" % (head, tail))
    if m.byte(0x0528) != 0:
        problems.append("KB_COUNT = %d want 0" % m.byte(0x0528))
    if m.byte(0x0584) != 0:
        problems.append("[0584] = %02x want 00 (no boot)" % m.byte(0x0584))
    # The 04b0h registration table stays empty in M0: FD class
    # registration is part of the deferred FD stage (kaz,
    # 2026-12-03; the M0 target is the FDD-less original model).
    # The registration assertion lives in CORE-IPL-HANDOFF,
    # deferred with that stage.
    detail = "CRT_MODE recorded %02x (UNVERIFIED, not asserted)" \
        % m.byte(0x053C)
    if problems:
        return "fail", "; ".join(problems) + " | " + detail
    return "pass", "POST work-area contract published; " + detail


def case_disp_clear(banks):
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1600,
                             UC_X86_REG_DX: 0xE120})
    raw = m.uc.mem_read(0xA0000, 0x4000)
    for i in range(4096):
        if raw[i * 2] != 0x20 or raw[i * 2 + 1] != 0:
            return "fail", "char plane word %d is %02x%02x want 0020" \
                % (i, raw[i * 2 + 1], raw[i * 2])
        aoff = 0x2000 + i * 2
        if raw[aoff] != 0xE1 or raw[aoff + 1] != 0:
            return "fail", "attribute plane word %d is %02x%02x want 00e1" \
                % (i, raw[aoff + 1], raw[aoff])
    return "pass", "AH=16h filled both planes (char 0020h, attribute 00e1h)"


def case_kbd_read(banks):
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    m.kbd_rx += b"\x1d"  # the A key make code, device side
    seg, off = ivt(m, 0x09)
    m.invoke(seg, off)  # the keyboard ISR, delivery substituted
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0000})
    al = m.uc.reg_read(UC_X86_REG_AX) & 0xFF
    if al != 0x61:
        return "fail", "AH=00h returned AL=%02x want 61" % al
    if m.byte(0x0528) != 0:
        return "fail", "KB_COUNT = %d after the read, want 0" % m.byte(0x0528)
    return "pass", "queued make code 1dh read back as ASCII 61h via AH=00h"



def case_disp_mode(banks):
    """AH=0Ah stores AL at [053Ch]; AH=0Bh returns the stored
    byte in AL (the data-book contract the display module is
    built against; see src/spike-display/)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A01})
    if m.byte(0x053C) != 0x01:
        return "fail", "AH=0Ah AL=01h did not store 01h at [053Ch]"
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0B00})
    if m.uc.reg_read(UC_X86_REG_AX) & 0xFF != 0x01:
        return "fail", "AH=0Bh returned AL=%02x, want the stored 01h" \
            % (m.uc.reg_read(UC_X86_REG_AX) & 0xFF)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A00})
    if m.byte(0x053C) != 0x00:
        return "fail", "AH=0Ah AL=00h did not store 00h at [053Ch]"
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0B00})
    if m.uc.reg_read(UC_X86_REG_AX) & 0xFF != 0x00:
        return "fail", "AH=0Bh returned AL=%02x, want the stored 00h" \
            % (m.uc.reg_read(UC_X86_REG_AX) & 0xFF)
    return "pass", "mode byte round-trips through [053Ch]"


def _assert_curs(m, addr, who):
    cmds = [i for i, e in enumerate(m.port_log)
            if e[0] == "out" and e[1] == 0x62 and e[2] == 0x49]
    if not cmds:
        return "%s did not issue the GDC CURS command" % who
    i = cmds[-1]
    params = [e[2] for e in m.port_log[i:]
              if e[0] == "out" and e[1] == 0x60][:3]
    chars = addr >> 1   # the GDC cursor address is in characters
    expect = [chars & 0xFF, (chars >> 8) & 0x3F, 0]
    if params != expect:
        return "%s CURS parameters %s, want %s" % (who, params, expect)
    return None


def case_disp_cursor(banks):
    """AH=13h programs the GDC CURS command with the cursor
    address; AH=11h re-issues it (the data-book CURS parameter
    format; see src/spike-display/: the command byte first,
    then the address in character units and the dot address).
    AH=13h takes the byte address in DX."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x18)
    addr = 0x0140                      # byte address of cell 160
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1300, UC_X86_REG_DX: addr})
    bad = _assert_curs(m, addr, "AH=13h")
    if bad:
        return "fail", bad
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1100})
    bad = _assert_curs(m, addr, "AH=11h")
    if bad:
        return "fail", bad
    return "pass", "CURS issued with address %04xh by AH=13h and AH=11h" % addr


def case_disp_start(banks):
    """AH=0Dh stops the text display (GDC STOP, 6Dh) and
    AH=0Ch starts it (GDC START, 6Bh) - the data-book command
    bytes."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x18)
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0D00})
    if ("out", 0x62, 0x6D) not in m.port_log:
        return "fail", "AH=0Dh did not issue GDC STOP (6Dh)"
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0C00})
    if ("out", 0x62, 0x6B) not in m.port_log:
        return "fail", "AH=0Ch did not issue GDC START (6Bh)"
    return "pass", "STOP and START command bytes observed"


def case_kbd_block(banks):
    """AH=00h with an empty buffer must not return (minimal-boot
    section 5; the E5 leg of tests/minimal-boot.md MB-5).
    After a key is delivered through the interrupt handler,
    the same call returns it."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    m.stopped = None   # run_post's hand-over marker; start clean
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0000}, budget=200000)
    if m.stopped is not None:
        return "fail", "AH=00h returned with an empty key buffer"
    m.kbd_rx += b"\x1d"  # the A key make code, device side
    seg, off = ivt(m, 0x09)
    m.invoke(seg, off)  # the keyboard ISR, delivery substituted
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0000})
    al = m.uc.reg_read(UC_X86_REG_AX) & 0xFF
    if al != 0x61:
        return "fail", "AH=00h after delivery returned AL=%02x, want 61" % al
    return "pass", "blocked on the empty buffer; returned 61h after ISR delivery"


def case_kbd_dequeue(banks):
    """AH=05h: BH=0 on an empty buffer; otherwise AX = key code
    and BH=1, in FIFO order (minimal-boot section 5)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0500})
    if m.uc.reg_read(UC_X86_REG_BX) >> 8 != 0:
        return "fail", "AH=05h on an empty buffer returned BH=%d" \
            % (m.uc.reg_read(UC_X86_REG_BX) >> 8)
    for make in (0x1D, 0x2D):          # A, B make codes
        m.kbd_rx += bytes([make])
        s9, o9 = ivt(m, 0x09)
        m.invoke(s9, o9)
    for want in (0x61, 0x62):
        m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0500})
        if m.uc.reg_read(UC_X86_REG_BX) >> 8 != 1:
            return "fail", "AH=05h returned BH=0 with keys queued"
        al = m.uc.reg_read(UC_X86_REG_AX) & 0xFF
        if al != want:
            return "fail", "AH=05h returned AL=%02x, want %02x" % (al, want)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0500})
    if m.uc.reg_read(UC_X86_REG_BX) >> 8 != 0:
        return "fail", "AH=05h did not report the drained buffer"
    if m.byte(0x0528) != 0:
        return "fail", "KB_COUNT = %d after draining, want 0" % m.byte(0x0528)
    return "pass", "BH flag and FIFO order conform"


def case_ipl_handoff(banks):
    err = need_banks(banks)
    if err:
        return "fail", err
    probe = build_probe_ipl()
    if probe is None:
        return "skip", "gcc-ia16 toolchain not available for the probe"
    sector = probe + bytes(1024 - len(probe))
    sector = sector[:510] + b"\x5a" + sector[511:]
    sector = sector[:1022] + b"\xa5" + sector[1023:]
    media = {"n": 3, "sectors": {(0, 0, 1): sector}}
    m = Machine(banks, media=media)
    m.stop_on_magic = True
    m.run(0xF800, 0x7FF0)
    blk = m.uc.mem_read(RESULT_PHYS, 64)
    if struct.unpack_from("<H", blk, 0)[0] != 0xD00D:
        return "fail", "probe IPL never ran (no result magic)"
    words = struct.unpack_from("<13H", blk, 2)
    names = ["AX", "BX", "CX", "DX", "SI", "DI", "BP", "SP", "SS",
             "DS", "ES", "CS", "FLAGS"]
    st = dict(zip(names, words))
    problems = []
    if st["CS"] != 0x1FE0:
        problems.append("CS=%04x want 1fe0" % st["CS"])
    if st["DS"] != 0:
        problems.append("DS=%04x want 0000" % st["DS"])
    if st["BP"] != 0:
        problems.append("BP=%04x want 0000" % st["BP"])
    if not (st["FLAGS"] & 0x200):
        problems.append("IF clear at entry")
    if blk[0x1C] != 0x90:
        problems.append("[0584]=%02x want 90" % blk[0x1C])
    if blk[0x1F] != 1:
        problems.append("512-byte load sentinel missing")
    if blk[0x1E] != 0:
        problems.append("load reached offset 1022; measured load is 512")
    desc = "CS=%04x DS=%04x [0584]=%02x" % (st["CS"], st["DS"], blk[0x1C])
    if problems:
        return "fail", "; ".join(problems) + " | " + desc
    return "pass", "IPL hand-off matches the measured contract: " + desc


CASE_FUNCS = {
    "CORE-SELFTEST": lambda banks: case_selftest(),
    "CORE-POST-WA": case_post_wa,
    "CORE-DISP-CLEAR": case_disp_clear,
    "CORE-DISP-MODE": case_disp_mode,
    "CORE-DISP-CURSOR": case_disp_cursor,
    "CORE-DISP-START": case_disp_start,
    "CORE-KBD-READ": case_kbd_read,
    "CORE-KBD-BLOCK": case_kbd_block,
    "CORE-KBD-DEQUEUE": case_kbd_dequeue,
    "CORE-IPL-HANDOFF": case_ipl_handoff,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    banks = load_banks()
    for cid in [c.strip() for c in args.cases.split(",") if c.strip()]:
        func = CASE_FUNCS.get(cid)
        if func is None:
            status, detail = "fail", "unknown core case"
        else:
            try:
                status, detail = func(banks)
            except Exception as exc:  # harness error: report, do not hide
                status, detail = "fail", "harness error: %r" % (exc,)
        print(json.dumps({"case": cid, "status": status,
                          "detail": detail}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
