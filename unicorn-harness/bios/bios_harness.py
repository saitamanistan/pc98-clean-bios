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
  - Port stubs: the CG window (A1h/A3h code, A5h line/half,
    A9h pattern) serving the project font image with a RAM
    gaiji store, the KCG mode tracked from port 68h writes,
    text GDC status read at 60h (FIFO empty;
    the 62h read is FIFO data and returns 00h when empty),
    graphics GDC status read at A0h (FIFO empty; the A2h
    read is FIFO data and returns 00h when empty; the
    optional gdc_vsync model toggles status bit 5, which a
    DOS display delay polls),
    the 8251
    keyboard (a receive queue the case feeds), the 1 MB
    floppy interface as a small command state machine
    (SPECIFY / RECALIBRATE / SEEK / SENSE INTERRUPT /
    READ ID / READ against a one-sector media store), the
    NP21W IDE task-file and 16-bit data port for IDENTIFY cases
    (deterministic identify words; no disk-write model), the
    printer's IEEE STD 1284 block at 140h-14Eh (a stateful
    register model, absent unless a case installs it), the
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
from concurrent.futures import ProcessPoolExecutor, as_completed
import ctypes
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import weakref

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE, UC_HOOK_INSN, \
    UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_PROT_ALL
from unicorn.x86_const import (
    UC_X86_INS_IN, UC_X86_INS_OUT,
    UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX,
    UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP, UC_X86_REG_SP,
    UC_X86_REG_IP, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES,
    UC_X86_REG_SS, UC_X86_REG_EFLAGS,
    UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
    UC_X86_REG_EIP, UC_X86_REG_FS, UC_X86_REG_GS,
    UC_X86_REG_CR0, UC_X86_REG_GDTR, UC_X86_REG_IDTR,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pc98_gfx_hw import Pc98GfxDevice
from pc98_c_backend import (
    load_core_library as _load_core_lib,
    Pc98Config as _Pc98Config,
    Pc98PortLogEntry as _Pc98PortLogEntry,
    Pc98PicState as _Pc98PicState,
    PORT_IN_CB as _PORT_IN_CB,
    PORT_OUT_CB as _PORT_OUT_CB,
)
BANKS_DIR = os.path.join(ROOT, "dist", "banks")
RESULT_PHYS = 0x70000
BUDGET = 20_000_000


def _read_project_version() -> str:
    """Return the release version from VERSION (single source of truth)."""
    path = os.path.join(ROOT, "VERSION")
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError as exc:
        raise RuntimeError(f"cannot read project version from {path}") from exc


PROJECT_VERSION = _read_project_version()
ITF_BANNER_ROW0 = "M26-ITF  Ver " + PROJECT_VERSION
BIOS_BANNER_ROW0 = "M26-BIOS  Ver " + PROJECT_VERSION


def load_banks(banks_dir=None):
    banks = []
    for b in range(8):
        path = os.path.join(banks_dir or BANKS_DIR, "pc98bank%d.bin" % b)
        if not os.path.exists(path):
            return None
        with open(path, "rb") as fh:
            data = fh.read()
        if len(data) != 32768:
            return None
        banks.append(data)
    return banks


IDE_PATH = os.path.join(ROOT, "dist", "banks", "pc98ide.bin")


def load_ide_rom():
    """The project's IDE option ROM image
    (spec/option-rom/spec-ide-rom.md): the 8 KiB
    pc98ide.bin from build/banks, or None when unbuilt."""
    if not os.path.exists(IDE_PATH):
        return None
    data = open(IDE_PATH, "rb").read()
    return data if len(data) == 8192 else None


FONT_PATH = os.path.join(ROOT, "dist", "font", "pc98font.bin")


def load_font():
    """The project font image (spec/font/font.md), the CG
    source for the font-access cases; None when unbuilt."""
    if not os.path.exists(FONT_PATH):
        return None
    with open(FONT_PATH, "rb") as fh:
        data = fh.read()
    return data if len(data) == 0x46800 else None


def font_ank(code, eight):
    """The image's ANK pattern bytes for a code: the 8x8 set
    (offset code*8) or the 8x16 set (0x800 + code*16)."""
    font = load_font()
    if eight:
        return bytes(font[code * 8:code * 8 + 8])
    return bytes(font[0x800 + code * 16:0x800 + code * 16 + 16])


def font_kanji(row, cell):
    """The image's 16x16 pattern for a JIS (row, cell), in
    the AH=14h buffer order: row-interleaved (left, right)
    per row, transposed from the image's split-half storage
    (font.md section 3)."""
    font = load_font()
    off = 0x1800 + (row - 0x21) * 0xC00 + (cell - 0x20) * 32
    raw = font[off:off + 32]
    out = bytearray()
    for r in range(16):
        out += bytes((raw[r], raw[16 + r]))
    return bytes(out)


def _sector_n(size):
    return {128: 0, 256: 1, 512: 2, 1024: 3}.get(size, 3)


def load_fdi(path):
    """Load an Anex86 .fdi image into the FDStub media dict."""
    raw = open(path, "rb").read()
    hdr_size, _data_size, sec_size, spt, heads, cyls = struct.unpack_from(
        "<IIIIII", raw, 0x08)
    n = _sector_n(sec_size)
    sectors = {}
    off = hdr_size
    for c in range(cyls):
        for h in range(heads):
            for r in range(1, spt + 1):
                if off + sec_size <= len(raw):
                    sectors[(c, h, r)] = raw[off:off + sec_size]
                off += sec_size
    return {"n": n, "sectors": sectors}


def load_d88(path):
    """Load a D88 image into the FDStub media dict, preserving
    per-track/per-sector N for mixed-sector-size formats."""
    raw = open(path, "rb").read()
    disk_size = struct.unpack_from("<I", raw, 0x1C)[0]
    sectors = {}
    first_n = None
    for trk_idx in range(164):
        trk_off = struct.unpack_from("<I", raw, 0x20 + trk_idx * 4)[0]
        if trk_off == 0 or trk_off >= disk_size or trk_off >= len(raw):
            continue
        pos = trk_off
        while pos + 16 <= len(raw):
            c, h, r, n, n_sec, _den, _del, _st = struct.unpack_from(
                "<BBBBBBBB", raw, pos)
            data_size = struct.unpack_from("<H", raw, pos + 14)[0]
            pos += 16
            if pos + data_size > len(raw):
                break
            sectors[(c, h, r)] = raw[pos:pos + data_size]
            if first_n is None:
                first_n = n
            pos += data_size
            if len([k for k in sectors if k[0] == c and k[1] == h]) >= n_sec:
                break
    return {"n": 3 if first_n is None else first_n, "sectors": sectors}


_RAW_FD_FALLBACK_GEOMETRY = {
    1261568: (1024, 8, 2, 1232),  # PC-98 2HD (77/2/8/1024)
    1474560: (512, 18, 2, 2880),  # 2HD 1.44M (80/2/18/512)
    1228800: (512, 15, 2, 2400),  # 2HC 1.2M  (80/2/15/512)
    737280: (512, 9, 2, 1440),    # 2DD 720K  (80/2/9/512)
    655360: (512, 8, 2, 1280),    # 2DD 640K  (80/2/8/512)
}


def load_raw_fd(path):
    """Load a raw floppy image into the FDStub media dict.

    The image carries a PC-98 BPB in its first sector (bytes per
    sector at 0Bh, total sectors at 13h, sectors per track at 18h,
    heads at 1Ah); the FAT12/FAT16 content is opaque to the FDC.
    If the BPB is unusable (e.g. non-DOS proprietary IPL images such
    as .HDM), fall back to standard PC-98 raw image geometries by size.
    Sectors are laid out CHS with the head changing fastest, as the
    PC-98 2HD format is, and each sector is stored at its
    (cylinder, head, record) key.
    """
    with open(path, "rb") as fh:
        raw = fh.read()
    if len(raw) < 512:
        raise ValueError("%s is not a floppy image (too short)" % path)
    bps = struct.unpack_from("<H", raw, 0x0B)[0]
    spt = raw[0x18]
    heads = struct.unpack_from("<H", raw, 0x1A)[0]
    total = struct.unpack_from("<H", raw, 0x13)[0]
    if bps not in (128, 256, 512, 1024) or not spt or heads not in (1, 2):
        fallback = _RAW_FD_FALLBACK_GEOMETRY.get(len(raw))
        if fallback is None:
            raise ValueError("%s has an unusable BPB (bps=%d spt=%d heads=%d)"
                             % (path, bps, spt, heads))
        bps, spt, heads, total = fallback
    if total == 0 or total * bps > len(raw):
        total = len(raw) // bps
    sectors = {}
    for idx in range(total):
        off = idx * bps
        if off + bps > len(raw):
            break
        track, rec = divmod(idx, spt)
        c, h = divmod(track, heads)
        sectors[(c, h, rec + 1)] = raw[off:off + bps]
    return {"n": _sector_n(bps), "sectors": sectors}


class _DMAChannel:
    """One uPD71071 channel's register state: the base
    address/count pair as programmed (the count holds
    N-1 for an N-byte transfer), the transferred count,
    the mode byte, the page byte and the bank-boundary
    wrap mask (port 29h, reset value 0)."""

    def __init__(self):
        self.base_addr = 0
        self.base_count = 0
        self.now_count = 0
        self.mode = 0
        self.page = 0
        self.bank_wrap = 0

    @property
    def dir(self):
        return -1 if (self.mode & 0x20) else 1

    def cur_addr(self):
        return (self.base_addr + self.now_count * self.dir) & 0xFFFF

    def phys(self):
        return (self.page << 16) | self.cur_addr()


class DMAC:
    """uPD71071 DMA controller, at the register contract
    of the fork device model (hw/dma/pc98-dma.c): four
    channels, address/count pairs at the odd ports
    01h-0Fh behind one shared byte flip-flop (writing the
    high byte of a pair re-arms the channel), controller
    registers at 11h-1Fh, page registers at 21h/23h/
    25h/27h naming channels 1, 2, 3, 0, and the
    bank-boundary register at 29h.

    Register rules, as the device model defines them:
    the current address reads back as base + transferred
    (times the mode's direction) and the current count as
    base - transferred; reading the status register (11h)
    returns the TC bits (0-3) and request bits (4-7) and
    clears the TC bits; a master clear (1Bh) masks every
    channel.  A data phase runs when a device raises its
    channel's request (dev_write / dev_read): bytes move
    between the device and memory until the device side
    is satisfied or the programmed count expires; expiry
    raises the channel's TC bit and drops the request.
    Verify mode advances the count without moving data,
    autoinit reloads the channel at expiry and continues,
    and a masked channel's phase cannot run at all.  With
    the bank-boundary register at its reset value the
    16-bit address wraps inside the page, as on the
    device -- the behaviour the FD handler's bounce
    buffer exists to avoid.  The high page registers
    (E05h-E0Bh) and the access-control register (439h)
    are outside the contract this project's BIOS uses
    and are not modelled."""

    def __init__(self, uc):
        self.uc = uc
        self.chan = [_DMAChannel() for _ in range(4)]
        self.reset()

    def reset(self):
        self.status = 0
        self.command = 0
        self.mask = 0xFF
        self.flip_flop = 0
        for ch in self.chan:
            ch.now_count = 0

    # -- register file ------------------------------------
    def _ff(self):
        ff = self.flip_flop
        self.flip_flop ^= 1
        return ff

    def write_chan(self, iport, data):
        ch = self.chan[iport >> 1]
        data &= 0xFF
        if iport & 1:                       # count pair
            if self._ff():
                ch.base_count = (ch.base_count & 0x00FF) | (data << 8)
                ch.now_count = 0
            else:
                ch.base_count = (ch.base_count & 0xFF00) | data
        else:                               # address pair
            if self._ff():
                ch.base_addr = (ch.base_addr & 0x00FF) | (data << 8)
                ch.now_count = 0
            else:
                ch.base_addr = (ch.base_addr & 0xFF00) | data

    def read_chan(self, iport):
        ch = self.chan[iport >> 1]
        if iport & 1:
            val = (ch.base_count - ch.now_count) & 0xFFFF
        else:
            val = ch.cur_addr()
        return (val >> (self._ff() << 3)) & 0xFF

    def write_cont(self, iport, data):
        data &= 0xFF
        if iport == 0:                      # command
            self.command = data
        elif iport == 1:                    # request
            if data & 4:
                self.status |= 1 << ((data & 3) + 4)
            else:
                self.status &= ~(1 << ((data & 3) + 4))
            self.status &= ~(1 << (data & 3))
        elif iport == 2:                    # single mask
            if data & 4:
                self.mask |= 1 << (data & 3)
            else:
                self.mask &= ~(1 << (data & 3))
        elif iport == 3:                    # mode
            self.chan[data & 3].mode = data
        elif iport == 4:                    # clear flip-flop
            self.flip_flop = 0
        elif iport == 5:                    # master clear
            self.reset()
        elif iport == 6:                    # clear all masks
            self.mask = 0
        elif iport == 7:                    # write all masks
            self.mask = data

    def read_cont(self, iport):
        if iport == 0:                      # status
            val = self.status
            self.status &= 0xF0             # TC bits clear on read
            return val
        if iport == 7:                      # mask readback
            return self.mask
        return 0

    def write_page(self, port, data):
        self.chan[((port >> 1) + 1) & 3].page = data & 0xFF

    def read_page(self, port):
        return self.chan[((port >> 1) + 1) & 3].page

    def write_bank(self, data):
        wraps = (0, 0x0F, 0, 0xFF)
        self.chan[data & 3].bank_wrap = wraps[(data >> 2) & 3]

    # -- data phase -----------------------------------------
    def _step(self, ch):
        before = ch.cur_addr()
        ch.now_count += 1
        if ch.bank_wrap:
            after = ch.cur_addr()
            if ch.dir > 0 and after < before:
                ch.page = ((ch.page + 1) & ch.bank_wrap) | \
                    (ch.page & (~ch.bank_wrap & 0xFF))
            elif ch.dir < 0 and after > before:
                ch.page = ((ch.page - 1) & ch.bank_wrap) | \
                    (ch.page & (~ch.bank_wrap & 0xFF))

    def _phase(self, chan, nbytes, fetch, store):
        """Run one data phase of up to nbytes device bytes
        on a channel.  fetch(i) yields the device byte for
        a device -> memory phase; store(i, byte) consumes
        a byte pulled from memory for the reverse.  The
        channel mode's transfer type decides which of them
        the phase serves (verify, and a direction the mode
        does not serve, advance the count only).  Returns
        the bytes moved, or None when the channel is
        masked and the phase cannot run at all."""
        ch = self.chan[chan]
        if self.mask & (1 << chan):
            return None
        self.status |= 1 << (chan + 4)      # request raised
        total = ch.base_count + 1
        ttype = ch.mode & 0x0C
        moved = 0
        expired = False
        min_p = None
        max_p = 0
        while moved < nbytes:
            if ch.now_count >= total:
                expired = True
                if ch.mode & 0x10:          # autoinit reload
                    ch.now_count = 0
                else:
                    break
            if ttype == 0x04 and fetch is not None:
                p = ch.phys()
                self.uc.mem_write(p, fetch(moved))
                if min_p is None or p < min_p:
                    min_p = p
                if p + 1 > max_p:
                    max_p = p + 1
            elif ttype == 0x08 and store is not None:
                store(moved, self.uc.mem_read(ch.phys(), 1))
            self._step(ch)
            moved += 1
            if ch.now_count >= total:
                expired = True
        if min_p is not None and min_p < max_p:
            self.uc.ctl_remove_cache(min_p, max_p)
        if expired:
            self.status |= 1 << chan        # TC reached
        self.status &= ~(1 << (chan + 4))   # request drops
        return moved

    def dev_write(self, chan, data):
        """Device -> memory phase: the device delivers
        `data` (the FDC's read data, on channel 2).
        Returns the bytes that landed in memory, or None
        when the channel is masked."""
        return self._phase(chan, len(data),
                           fetch=lambda i: data[i:i + 1],
                           store=None)

    def dev_read(self, chan, nbytes):
        """Memory -> device phase: pull up to nbytes from
        the channel's programmed range (the FDC's write
        data, on channel 2).  Returns the bytes pulled, or
        None when the channel is masked."""
        pulled = bytearray()
        moved = self._phase(chan, nbytes, fetch=None,
                            store=lambda i, b: pulled.extend(b))
        if moved is None:
            return None
        return bytes(pulled)


class FDStub:
    """The 1 MB floppy interface, command level (ports 90h
    MSR, 92h data, 94h status/control).  Media is a sector
    store: {(c, h, r): bytes} plus default size code N."""

    def __init__(self, media, drives=(0,), dma=None):
        self.media = media  # None = no disk
        self.drives = tuple(drives)  # units with a drive attached
        self.dma = dma      # the DMAC model (channel 2 is the FDC's)
        # NP21W-faithful interface model (spec/bios/spec-1b-fdd.md,
        # "The 1-MiB FDC interface"): the 90h/92h/94h window answers
        # only after BEh bit 0 selects it; 94h reads carry no READY
        # bit on this window.
        self.mode = 0
        self.ctrl = 0
        self.reset()

    def reset(self):
        # The SPECIFY state returns to its power-on form
        # with the stub: DMA mode (NDMA clear), the mode
        # every BIOS path in this project specifies anyway.
        self.ndma = False
        self.dma_stalled = False
        self.cmd = None
        self.params = []
        self.need = 0
        self.data_out = bytearray()
        self.data_in = bytearray()
        self.data_in_need = 0
        self.data_in_ctx = None
        self.result = bytearray()
        self.cyl = [0, 0, 0, 0]
        self.last_cyl = [0, 0, 0, 0]
        self.last_unit = 0
        self.seek_done = False

    def msr(self):
        if not (self.mode & 1):
            return 0xFF      # window not selected
        if self.dma_stalled:
            return 0x10  # BUSY only: execution phase awaiting
            # a DMA phase that cannot run (masked channel)
        if self.data_out:
            return 0xF0  # RQM | DIO | NDM | BUSY (FDC -> CPU, PIO data phase)
        if self.result:
            return 0xD0  # RQM | DIO | BUSY (FDC -> CPU, result phase)
        if self.data_in_need:
            return 0xB0  # RQM | NDM | BUSY, DIO=0 (CPU -> FDC, PIO data phase)
        return 0x80      # RQM

    def status(self):
        return 0x04 | 0x40   # type + interrupt line; no READY bit

    def write_data(self, byte):
        if not (self.mode & 1):
            return           # window not selected
        if self.dma_stalled:
            return           # wedged mid-command until reset
        if self.data_in_need:
            self.data_in.append(byte)
            if len(self.data_in) >= self.data_in_need:
                self._finish_data_in()
            return
        if self.cmd is None:
            self.cmd = byte
            self.params = []
            self.need = {0x03: 2, 0x04: 1, 0x07: 1, 0x0F: 2, 0x08: 0,
                         0x0A: 1, 0x4A: 1, 0x06: 8, 0x46: 8,
                         0x05: 8, 0x45: 8, 0x0D: 5, 0x4D: 5}.get(byte, 0)
            if byte == 0x08:  # SENSE INTERRUPT completes at once
                u = self.last_unit
                self.result = bytearray([0x20 | u, self.cyl[u]])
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

    def _finish_data_in(self):
        kind, info = self.data_in_ctx
        buf = bytes(self.data_in)
        self.data_in = bytearray()
        self.data_in_need = 0
        self.data_in_ctx = None
        if kind == "write":
            c, h, r, n = info
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, c, h, r, n])
                return
            self.media["sectors"][(c, h, r)] = buf
            self.result = bytearray([0, 0, 0, c, h, r, n])
        elif kind == "format":
            spt, fill = info
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, 0, 0, 0, 0])
                return
            last = (0, 0, 0, 0)
            for i in range(spt):
                c, h, r, n = buf[i * 4:(i + 1) * 4]
                self.media["sectors"][(c, h, r)] = bytes([fill]) * (128 << n)
                last = (c, h, r, n)
            self.result = bytearray([0, 0, 0, last[0], last[1], last[2], last[3]])

    def _dma_phase_in(self, data):
        """READ data phase through DMAC channel 2: the
        sector bytes land in memory at the programmed
        address.  False when the phase cannot run at all
        (masked channel): the controller then stays in
        its execution phase and no result phase follows,
        so the handler's bounded waits fail the call, as
        on the device."""
        if self.dma is None:
            self.dma_stalled = True
            return False
        if self.dma.dev_write(2, bytes(data)) is None:
            self.dma_stalled = True
            return False
        return True

    def _dma_phase_out(self, nbytes):
        """WRITE data phase through DMAC channel 2: pull
        nbytes from the programmed address.  None when the
        phase cannot run at all (see _dma_phase_in)."""
        if self.dma is None:
            self.dma_stalled = True
            return None
        return self.dma.dev_read(2, nbytes)

    def execute(self, cmd, p):
        if cmd == 0x03:      # SPECIFY: record the NDMA bit
            self.ndma = bool(p[1] & 0x01)
            return
        if cmd == 0x04:      # SENSE DRIVE STATUS: ST3
            unit = p[0] & 3
            st3 = 0x08 | unit    # two-sided
            if unit not in self.drives:
                st3 |= 0x80      # FAULT: nothing attached
            elif unit == 0 and self.media is not None:
                st3 |= 0x20      # READY: a medium is in unit 0
            self.result = bytearray([st3])
            return
        if cmd == 0x07:      # RECALIBRATE
            unit = p[0] & 3
            self.last_unit = unit
            self.cyl[unit] = 0
            self.seek_done = True
            return
        if cmd == 0x0F:      # SEEK
            unit = p[0] & 3
            self.last_unit = unit
            self.cyl[unit] = p[1]
            self.last_cyl[unit] = self.cyl[unit]
            self.seek_done = True
            return
        if cmd in (0x0A, 0x4A):  # READ ID
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, 0, 0, 0, 0])
                return
            unit = p[0] & 3
            head = (p[0] >> 2) & 1
            cur_c = self.cyl[unit]
            for (c, h, r), data in self.media["sectors"].items():
                if c == cur_c and h == head:
                    self.result = bytearray([0, 0, 0, c, h, r, _sector_n(len(data))])
                    return
            n = self.media["n"]
            self.result = bytearray([0, 0, 0, cur_c, head, 1, n])
            return
        if cmd in (0x06, 0x46):  # READ
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, 0, 0, 0, 0])
                return
            c, h, r, n = p[1], p[2], p[3], p[4]
            unit = p[0] & 3
            head = (p[0] >> 2) & 1
            # Slot rule (mirrors the C core): the searched
            # track is the seek position plus the command's
            # head-select bit; a position left stale by
            # RECALIBRATE re-syncs from the command's C.  An
            # ID whose home track is not the addressed slot
            # keeps the not-found error.
            if self.last_cyl[unit] != self.cyl[unit]:
                self.cyl[unit] = c
            if c * 2 + h != self.cyl[unit] * 2 + head:
                self.result = bytearray([0x40, 0x04, 0, c, h, r, n])
                return
            data = self.media["sectors"].get((c, h, r))
            if data is None or _sector_n(len(data)) != n:
                self.result = bytearray([0x40, 0x04, 0, c, h, r, n])
                return
            if self.ndma:
                self.data_out = bytearray(data)
            elif not self._dma_phase_in(data):
                return       # phase cannot run: no result phase
            self.result = bytearray([0, 0, 0, c, h, r, n])
            return
        if cmd in (0x05, 0x45):  # WRITE
            c, h, r, n = p[1], p[2], p[3], p[4]
            if self.ndma:
                self.data_in = bytearray()
                self.data_in_need = 128 << n
                self.data_in_ctx = ("write", (c, h, r, n))
                return
            # DMA form: the sector is pulled through the
            # channel before the result phase.
            if self.media is None:
                self.result = bytearray([0x40, 0x01, 0, c, h, r, n])
                return
            got = self._dma_phase_out(128 << n)
            if got is None:
                return       # phase cannot run: no result phase
            if len(got) != (128 << n):
                # The programmed count expired mid-phase
                # (EOP): the command terminates abnormally.
                # Unreachable from this BIOS, whose count is
                # always the sector size - 1.
                self.result = bytearray([0x40, 0x20, 0, c, h, r, n])
                return
            self.media["sectors"][(c, h, r)] = got
            self.result = bytearray([0, 0, 0, c, h, r, n])
            return
        if cmd in (0x0D, 0x4D):  # FORMAT TRACK
            # The handler feeds the ID stream through the
            # data port itself and never arms the DMAC for
            # it, so this phase is served in PIO form
            # whatever the SPECIFY mode says.
            n, spt, fill = p[1], p[2], p[4]
            self.data_in = bytearray()
            self.data_in_need = 4 * spt
            self.data_in_ctx = ("format", (spt, fill))
            return
        # anything else: no result, treated as accepted

    def read_data(self):
        if not (self.mode & 1):
            return 0xFF
        if self.data_out:
            return self.data_out.pop(0)
        if self.result:
            return self.result.pop(0)
        return 0xFF

class CMTStub:
    """The cassette interface board (PC-9801-03), port level:
    91h data, 93h command/status, 95h/97h the control latch
    (the project assignment in spec/bios/spec-1a-cmt.md).
    The bench supplies the byte stream a tape would deliver;
    the status register is computed from the stream state:
    RxRDY while bytes remain, and once the supply is
    exhausted a framing error stands in for the end of the
    tape (the spec's bench presentation of end-of-stream).
    Transmit is always ready; transmitted bytes and the
    latch bytes are captured for the cases to assert."""

    def __init__(self, stream):
        self.stream = stream      # bytes, or None = no supply
        self.pos = 0
        self.tx = bytearray()
        self.latch_lo = None
        self.latch_hi = None

    def status(self):
        val = 0x01 | 0x04         # TxRDY | TxEMPTY
        if self.stream is not None:
            if self.pos < len(self.stream):
                val |= 0x02       # RxRDY
            else:
                val |= 0x20       # FE: the supplied stream is spent
        return val

    def read_data(self):
        if self.stream is not None and self.pos < len(self.stream):
            byte = self.stream[self.pos]
            self.pos += 1
            return byte
        return 0

    def write_data(self, byte):
        self.tx.append(byte)


class IDEStub:
    """Minimal primary-master ATA PIO model for IDE POST cases.

    The identify payload is deterministic test data, not a disk image
    descriptor.  Cases assert device presence and transfer completion only.
    """

    def __init__(self, present=False, _is_slave=False):
        self.present = present
        self.is_slave = _is_slave
        self.slave = None if _is_slave else IDEStub(False, _is_slave=True)
        self.device = 0
        self.status = 0x40 if present else 0x00
        self.command = 0
        self.commands = []
        self.words = [0] * 256
        self.words[0] = 0x0040
        # Geometry from the 100 MB HDI header used by the NP21W
        # compatibility contract; tests may override these words.
        self.words[1] = 1505
        self.words[3] = 8
        self.words[6] = 17
        self.pos = 0
        self.identify_words_read = 0
        self.regs = {0x644: 1, 0x646: 1, 0x648: 0, 0x64A: 0}
        self.sectors = {}
        self.transfer_lba = 0
        self.transfer_pos = 0
        self.transfer_write = False
        self.transfer_words = []
        self.sector_size = 512
        self.fail_data_command = False
        self.busy_data_command = False
        self.verifies = []

    def attach_slave(self):
        """Present a second drive on the same channel (ATA unit 1)."""
        self.slave.present = True
        self.slave.status = 0x40
        self.slave.words[0] = 0x0040
        self.slave.words[1] = 1505
        self.slave.words[3] = 8
        self.slave.words[6] = 17
        return self.slave

    def _target(self):
        if self.slave is not None and (self.device & 0x10):
            self.slave.device = self.device
            return self.slave
        return self

    def write_register(self, port, value):
        if port in self.regs:
            self.regs[port] = value & 0xFF
            if self.slave is not None:
                self.slave.regs[port] = value & 0xFF
        if port == 0x64C:
            self.device = value & 0xFF
            if self.slave is not None:
                self.slave.device = self.device
            return
        if self.slave is not None and (self.device & 0x10):
            return self.slave.write_register(port, value)
        if port == 0x64E:
            self.command = value & 0xFF
            self.commands.append(self.command)
            if (self.command == 0xEC and self.present and
                    ((self.device >> 4) & 1) == (1 if self.is_slave else 0)):
                self.pos = 0
                self.status = 0x48  # DRDY | DRQ
            elif self.command == 0x40 and self.present:
                # VERIFY SECTORS: no data phase; completes
                # at once, ERR when the range leaves the
                # disk.  Recorded for the service tests.
                if self.device & 0x40:
                    vlba = (((self.device & 0x0F) << 24) |
                            (self.regs[0x64A] << 16) |
                            (self.regs[0x648] << 8) |
                            self.regs[0x646])
                else:
                    vcyl = self.regs[0x648] | (self.regs[0x64A] << 8)
                    vhead = self.device & 0x0F
                    vsec = self.regs[0x646] - 1
                    vlba = (vcyl * self.words[3] + vhead) * self.words[6] + vsec
                vcount = self.regs[0x644] or 256
                self.verifies.append((vlba, vcount))
                vcap = self.words[1] * self.words[3] * self.words[6]
                self.status = 0x40 if vlba + vcount <= vcap else 0x41
            elif self.command in (0x20, 0x30) and self.present:
                self.transfer_write = self.command == 0x30
                if self.device & 0x40:
                    self.transfer_lba = (((self.device & 0x0F) << 24) |
                                         (self.regs[0x64A] << 16) |
                                         (self.regs[0x648] << 8) |
                                         self.regs[0x646])
                else:
                    cyl = self.regs[0x648] | (self.regs[0x64A] << 8)
                    head = self.device & 0x0F
                    sec = self.regs[0x646] - 1
                    self.transfer_lba = (cyl * self.words[3] + head) * self.words[6] + sec
                self.transfer_pos = 0
                self.transfer_words = []
                if self.busy_data_command:
                    self.status = 0x80  # BSY does not clear
                elif self.fail_data_command:
                    self.status = 0x41  # DRDY | ERR
                elif self.transfer_write or self.transfer_lba in self.sectors:
                    self.status = 0x48
                else:
                    self.status = 0x41
            else:
                self.status = 0x00

    def read_register(self, port):
        t = self._target()
        if t is not self:
            return t.read_register(port)
        if port == 0x64E:
            if self.command in (0x20, 0x30) and self.busy_data_command:
                return 0x80
            return self.status
        return 0x00 if self.present else 0xFF

    def read_data_word(self):
        t = self._target()
        if t is not self:
            return t.read_data_word()
        if self.command == 0x20 and self.status & 0x08:
            data = self.sectors.get(self.transfer_lba, bytes(self.sector_size))
            off = self.transfer_pos * 2
            value = data[off] | (data[off + 1] << 8)
            self.transfer_pos += 1
            if self.transfer_pos == self.sector_size // 2:
                self.status = 0x40
            return value
        if not self.present or self.status & 0x08 == 0 or self.pos >= 256:
            return 0xFFFF
        value = self.words[self.pos]
        self.pos += 1
        self.identify_words_read += 1
        if self.pos == 256:
            self.status = 0x40
        return value

    def write_data_word(self, value):
        t = self._target()
        if t is not self:
            return t.write_data_word(value)
        if self.command != 0x30 or not self.transfer_write or not (self.status & 0x08):
            return
        self.transfer_words.append(value & 0xFFFF)
        self.transfer_pos += 1
        if self.transfer_pos == self.sector_size // 2:
            self.sectors[self.transfer_lba] = b"".join(
                struct.pack("<H", word) for word in self.transfer_words)
            self.status = 0x40
class ClockStub:
    """The calendar clock (uPD4990A), port level: the
    command/data/clock/strobe composite byte on port 20h and
    serial data in on port 33h bit 0 (the protocol measured
    in spec/bios/spec-1c-00.md).  The bench programs a time
    as the 6-byte block of the INT 1Ch AH=00h layout; the
    chip serialises it second-first, LSB first per byte.  A
    command phase is the 4 DATA bits clocked in before an
    STB pulse (port 20h bit 3): 1 = SHIFT, 2 = TIMESET,
    3 = TIMEREAD.  TIMESET commits the 48 shifted-in bits
    as the new time."""

    def __init__(self, time_block=None):
        self.time = bytearray(time_block or bytes(6))
        self.clk = 0
        self.stream = []       # DATA bits since the last STB
        self.mode = None       # None/read-pending/read/write
        self.out_bits = []
        self.out_pos = 0
        self.in_bits = []

    def _serialize(self):
        bits = []
        for byte in reversed(self.time):   # second first
            for i in range(8):
                bits.append((byte >> i) & 1)
        return bits

    def write_ctrl(self, value):
        clk = (value >> 4) & 1
        if value & 0x08:                   # STB pulse
            cmd = 0
            for i, b in enumerate(self.stream[-4:]):
                cmd |= b << i
            if cmd == 3:                   # TIMEREAD
                self.out_bits = self._serialize()
                self.mode = "read-pending"
            elif cmd == 1:                 # SHIFT
                if self.mode == "read-pending":
                    self.mode = "read"
                    self.out_pos = 0
                else:
                    self.mode = "write"
                    self.in_bits = []
            elif cmd == 2:                 # TIMESET
                if self.mode == "write" and len(self.in_bits) >= 48:
                    block = bytearray(6)
                    for j in range(6):     # chip order: second first
                        byte = 0
                        for i in range(8):
                            byte |= self.in_bits[j * 8 + i] << i
                        block[5 - j] = byte
                    self.time = block
                self.mode = None
            self.stream = []
        elif clk and not self.clk:         # CLK rising edge
            bit = (value >> 5) & 1
            self.stream.append(bit)
            if self.mode == "write":
                self.in_bits.append(bit)
            elif self.mode == "read":
                self.out_pos += 1
        self.clk = clk

    def read_data(self):
        if self.mode == "read" and self.out_pos < len(self.out_bits):
            return self.out_bits[self.out_pos]
        return 0



class PP1284Stub:
    """The printer interface's IEEE STD 1284 block (ports
    140h-14Eh), register level (spec/bios/spec-parallel-
    1284.md): 140h data, 141h status, 142h control, 149h
    the mode register, 14Bh-14Eh the EPP/ECP side.  The
    register semantics follow the NP2kai printif model:
    the data port reads back the last written byte; the
    status port composes the printer state (bit 7 = not
    busy, bit 6 = nAck, bit 5 = paper end, bit 4 = select
    while the control port's SELECTIN is set, bit 3 = no
    error) and a status read restores the ACK line after
    a strobe cleared it; a strobe rising edge on the
    control port hands the data byte to the printer and
    clears the ACK line; the mode register is a plain
    latch whose bit 4 (1 = bidirectional/extended mode,
    0 = simple Centronics) carries the presence test: it
    must flip both ways under write/read-back (the
    FreeBSD/pc98 ppc driver's probe).

    present=False models a machine without the block:
    the ports are an open bus (reads FFh, writes dropped)
    and the bit-4 flip test fails, as on hardware without
    the block.  The printer behind the block is
    configurable: busy, paper_end, error and select
    state (or raw_status, a forced status byte for
    bit-sweep measurements), plus rx, the byte queue the
    printer delivers
    on the bidirectional data path (consumed by data-port
    reads while the control port's direction bit is
    set); bytes printed through the block accumulate in
    tx for the cases to assert."""

    def __init__(self, present=False):
        self.present = present
        self.data = 0xFF
        self.control = 0x00
        self.mode = 0x00
        self.r14b = 0xFF
        self.r14d = 0x00
        self.r14e = 0x01
        self.ack = 1
        self.busy = False
        self.paper_end = False
        self.error = False
        self.select = True
        self.rx = bytearray()
        self.tx = bytearray()
        self.raw_status = None
        self.status_script = []
        self.status_reads = 0

    def read(self, port):
        if not self.present:
            return 0xFF
        if port == 0x140:
            if (self.control & 0x20) and self.rx:
                return self.rx.pop(0)
            return self.data
        if port == 0x141:
            self.status_reads += 1
            if self.status_script:
                self.ack = 1
                return self.status_script.pop(0)
            if self.raw_status is not None:
                self.ack = 1
                return self.raw_status
            val = 0x00
            if not self.busy:
                val |= 0x80
            if self.ack:
                val |= 0x40
            if self.paper_end:
                val |= 0x20
            if self.select and (self.control & 0x08):
                val |= 0x10
            if not self.error:
                val |= 0x08
            self.ack = 1      # a status read restores ACK
            return val
        if port == 0x142:
            return self.control
        if port == 0x149:
            return self.mode
        if port == 0x14B:
            return self.r14b
        if port == 0x14C:
            return 0xFF
        if port == 0x14D:
            return self.r14d
        if port == 0x14E:
            return self.r14e
        return 0xFF           # 143h-148h, 14Ah: no register

    def write(self, port, value):
        if not self.present:
            return
        if port == 0x140:
            self.data = value
        elif port == 0x142:
            if not (self.control & 0x01) and (value & 0x01):
                self.tx.append(self.data)   # strobe rising edge
                self.ack = 0
            self.control = value
        elif port == 0x149:
            self.mode = value
        elif port == 0x14B:
            self.r14b = value
        elif port == 0x14D:
            self.r14d = value
        elif port == 0x14E:
            self.r14e = (value & 0xFC) | (self.r14e & 0x03)
        # 141h (status) and 14Ch writes have no register
        # effect in the printif model.


class _PythonMachine:
    def __init__(self, banks, media=None, verbose=False,
                 cmt=None, fd_drives=(0,), ide_present=False,
                 ext_mib=0, ide_rom=None, gdc_vsync=False,
                 gdc_vsync_period=200, timer_irq=False,
                 timer_cpu_hz=8_000_000, gfx_enabled=True,
                 log_ports=True, audio_enabled=False):
        self.banks = banks
        self.verbose = verbose
        self.port_log = []
        # A20 gate model (the fork device model's ports
        # F2h/F6h): the gate starts masked at reset; a
        # write to F2h opens it, F6h takes 02h = open and
        # 03h = mask, and reads return the strap pattern
        # with bit 0 set while the gate is masked.
        self.a20_open = False
        # Periodic interval timer model (PIT channel 0 at
        # 77h/71h and the master PIC's IRQ0).  The harness has no
        # wall clock, so time is counted in emulated instructions:
        # a tick is due every timer_cpu_hz * divisor / 2457600
        # instructions (the PIT input is 2.4576 MHz).  The timer
        # is opt-in so the function-contract cases keep their
        # direct-invocation semantics.
        self.timer_irq = bool(timer_irq)
        self.timer_cpu_hz = max(1, int(timer_cpu_hz))
        self.timer_ticks = 0
        self.pit_divisor = 0x10000
        self.pit_access = 3
        self.pit_latch = None
        self.pit_elapsed = 0
        self.irq0_in_service = False
        self.irq0_pending = False
        self._timer_suspend = False
        # 8259 pair model (ports 00h/02h master, 08h/0Ah
        # slave): a command-port write with bit 4 set is
        # ICW1; the next three data-port writes are ICW2,
        # ICW3 and ICW4 (every sequence in this project uses
        # ICW1 = 11h: cascade, ICW4 follows); data writes
        # after that are OCW1 (the mask).  Each entry holds
        # the last full programming, so a case can read the
        # pair's state at a hand-over.
        self.pic = {dp: {"stage": 0, "base": None, "icw3": None,
                         "icw4": None, "mask": None}
                    for dp in (0x02, 0x0A)}
        # Calendar clock model (the fork device, hw/misc/
        # pc98-sys.c): the mode register (port 22h) resets to
        # FFh; its bit 5 (20h) selects the uPD4993A extended
        # format, in which the latched time stream is shifted
        # left four bits ahead of the 48-bit block.  Port 20h
        # is the bit-serial command interface (commands are
        # captured on the STB falling edge, bits shift on the
        # CLK falling edge); port 33h bit 0 is the serial
        # output bit.  cal_time holds the device's current
        # time as the latch fields (year BCD, month, weekday,
        # day BCD, hour BCD, minute BCD, second BCD).
        self.cal_mode = 0xFF
        self.cal_port = 0
        self.cal_cmd = 0
        self.cal_out = 0
        self.cal_shift = 0
        self.cal_shift_count = 0
        self.cal_cmd_shift = 0
        self.cal_time = (0x26, 1, 4, 0x01, 0x00, 0x00, 0x00)
        self.uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc = self.uc
        # Conventional memory is a host buffer so the A20 mask can
        # alias it at 100000h.  Guest RAM and the alias share the
        # bytes: the mask wraps the real-mode address space at 1 MiB,
        # and 16-bit code can only reach up to 10FFEFh, so the first
        # 64 KiB above 1 MiB is the whole observable wrap window.
        self._low_buf = ctypes.create_string_buffer(0x100000)
        uc.mem_map_ptr(0, 0x100000, UC_PROT_ALL,
                       ctypes.addressof(self._low_buf))
        self._ext_buf = None
        self._ext_low_mapped = False
        if ext_mib:
            self._ext_buf = ctypes.create_string_buffer(
                ext_mib * 0x100000)
            ext_base = ctypes.addressof(self._ext_buf)
            uc.mem_map_ptr(0x110000, ext_mib * 0x100000 - 0x10000,
                           UC_PROT_ALL, ext_base + 0x10000)
        # A20 starts masked: 100000h-10FFFFh aliases the low bytes.
        uc.mem_map_ptr(0x100000, 0x10000, UC_PROT_ALL,
                       ctypes.addressof(self._low_buf))
        self._a20_alias_mapped = True
        # Extended-memory hole model: an access above the
        # mapped RAM faults, and the invalid-access hook maps
        # the faulting page as an alias of one shared scratch
        # page.  A pattern written anywhere in the hole thus
        # reads back at every hole address, so a sizing probe
        # that tests two points per block (as POST does) sees
        # a hole block as absent and emulation continues,
        # instead of dying on the fault.  The ext_mib map is
        # real, unaliased RAM and tests as present.
        self.hole_pages = set()
        self._hole_buf = ctypes.create_string_buffer(0x1000)
        uc.hook_add(UC_HOOK_MEM_INVALID, self._mem_invalid)
        uc.mem_write(0xE8000, banks[5] + banks[6] + banks[7])
        self.window = 4
        uc.mem_write(0xF8000, banks[4])
        # IDE option ROM (spec/option-rom/spec-ide-rom.md):
        # the image at D8000h, where the fork's loader maps
        # bank 3 once the window gate is open; the harness
        # models that post-gate state unconditionally.
        if ide_rom is not None:
            uc.mem_write(0xD8000, ide_rom)
        self.dmac = DMAC(uc)
        self.fdc = FDStub(media, fd_drives, dma=self.dmac)
        self.cmt = CMTStub(cmt)
        self.ide = IDEStub(ide_present)
        self.clock = ClockStub()
        self.pp1284 = PP1284Stub()
        self.prt_ready = True
        self.prt_data = bytearray()
        self.pic1_mask = 0xFF
        # CG window model (spec/bios/spec-18-14.md): the code
        # register (A1h high byte / A3h low byte), the line +
        # half register (A5h) and the pattern port (A9h),
        # serving the project font image; the gaiji rows are a
        # RAM store, blank at reset.  The KCG mode (port 68h:
        # 0Ah code access / 0Bh dot access) selects which ANK
        # area the window serves, as in the machine's CG
        # addressing.
        self.font = load_font()
        self.cg_code = 0
        self.cg_line = 0
        self.cg_right = 0
        self.kcg_dot = 0
        # Mode register 1 (port 68h) flip-flops, indexed by
        # register: 0 ATRSEL, 1 GRAPHIC, 2 COLUMN, 3 FONTSEL,
        # 4 200LINE, 5 KAC, 6 MEMSW, 7 DISP.  The port is
        # bit-addressed (value = register * 2 + bit).
        self.mode1 = [0] * 8
        self.gaiji = bytearray(2 * 0xC00)
        self.kbd_rx = bytearray()
        self.com_rx = bytearray()
        self.stop_addrs = set()
        self.stop_on_magic = False
        self.stopped = None
        self.gfx = Pc98GfxDevice()
        self.gfx.attach(uc)
        # GDC status bit 5 (VSYNC): the static 04h status is
        # enough for the BIOS's own display setup, but a DOS
        # display delay polls for the bit to fall and rise.
        # The model has no wall-clock timing, so the bit is a
        # square wave in status reads: every gdc_vsync_period
        # reads it flips.  Off by default, so the existing
        # function-contract cases keep the static status.
        self.gdc_vsync = bool(gdc_vsync)
        self.gdc_vsync_period = max(1, int(gdc_vsync_period))
        self.gdc_vsync_high = [False, False]
        self.gdc_status_reads = [0, 0]
        uc.hook_add(UC_HOOK_CODE, self._code_hook)
        uc.hook_add(UC_HOOK_INTR, self._intr_hook)
        uc.hook_add(UC_HOOK_INSN, self._in_hook, None, 1, 0, UC_X86_INS_IN)
        uc.hook_add(UC_HOOK_INSN, self._out_hook, None, 1, 0, UC_X86_INS_OUT)

    def _set_a20(self, enable):
        """Drive the A20 mask, including the 1 MiB wrap alias.

        While masked, 100000h-10FFFFh aliases the first 64 KiB of
        conventional RAM (the whole real-mode reach above 1 MiB is
        10FFEFh).  Opening the gate restores real extended RAM when
        ext_mib is mapped; with no extended RAM the region is left
        unmapped so the hole model reports it absent.
        """
        if enable == self.a20_open:
            return
        self.a20_open = enable
        if enable:
            if self._a20_alias_mapped:
                self.uc.mem_unmap(0x100000, 0x10000)
                self._a20_alias_mapped = False
            if self._ext_buf is not None and not self._ext_low_mapped:
                self.uc.mem_map_ptr(0x100000, 0x10000, UC_PROT_ALL,
                                    ctypes.addressof(self._ext_buf))
                self._ext_low_mapped = True
        else:
            if self._ext_low_mapped:
                self.uc.mem_unmap(0x100000, 0x10000)
                self._ext_low_mapped = False
            # With ext_mib=0 a probe above 1 MiB maps a hole page;
            # those pages must give way to the wrap alias.
            for page in [p for p in self.hole_pages
                         if 0x100000 <= p < 0x110000]:
                self.uc.mem_unmap(page, 0x1000)
                self.hole_pages.discard(page)
            if not self._a20_alias_mapped:
                self.uc.mem_map_ptr(0x100000, 0x10000, UC_PROT_ALL,
                                    ctypes.addressof(self._low_buf))
                self._a20_alias_mapped = True

    def _mem_invalid(self, uc, access, address, size, value, _ud):
        if not (0x100000 <= address < 0x10000000):
            return False
        page = address & ~0xFFF
        if page not in self.hole_pages:
            uc.mem_map_ptr(page, 0x1000, UC_PROT_ALL,
                           ctypes.addressof(self._hole_buf))
            self.hole_pages.add(page)
        return True

    # -- ports ------------------------------------------------------
    def _gdc_status(self, which):
        """The uPD7220 status byte at 60h (text) / A0h (graphics).

        Bit 2 (FIFO empty) is always set.  With gdc_vsync enabled,
        bit 5 toggles every gdc_vsync_period reads of that GDC's
        status port; the guest's polling then advances without a
        real frame clock (see the class docstring).
        """
        if not self.gdc_vsync:
            return 0x04
        self.gdc_status_reads[which] += 1
        if self.gdc_status_reads[which] >= self.gdc_vsync_period:
            self.gdc_status_reads[which] = 0
            self.gdc_vsync_high[which] = not self.gdc_vsync_high[which]
        return 0x04 | (0x20 if self.gdc_vsync_high[which] else 0)

    def _set_window(self, bank):
        self.window = bank
        self.uc.mem_write(0xF8000, self.banks[bank])
        # The device switches what the CPU fetches at F8000h,
        # so translations cached from the previous bank's
        # bytes must not survive the switch.  Unicorn keys its
        # translation cache by physical address and a raw
        # mem_write does not invalidate it: without this flush
        # the CPU keeps executing the outgoing bank's code at
        # F800:0000 (seen when BASIC pages bank 2 in for its
        # extension modules and runs bank 7 bytes
        # instead).
        self.uc.ctl_flush_tb()

    def port_in(self, port, size=1):
        self.port_log.append(("in", port))
        if port == 0x640:
            return self.ide.read_data_word() if size == 2 else 0xFF
        if port in (0x642, 0x644, 0x646, 0x648, 0x64A, 0x64C, 0x64E):
            return self.ide.read_register(port)
        if port in (0x430, 0x432):
            return 0x01 if port == 0x430 and self.ide.present else 0x00
        if port == 0x60:
            return self._gdc_status(0)  # text GDC status
        if port == 0x62:
            return 0x00  # text GDC FIFO data: empty
        if port == 0xA0:
            return self._gdc_status(1)  # graphics GDC status
        if port == 0xA2:
            return 0x00  # graphics GDC FIFO data: empty
        if port == 0x43:
            val = 0x85   # TXRDY | TXEMPTY | DSR
            if self.kbd_rx:
                val |= 0x02  # RXRDY
            return val
        if port == 0x41:
            return self.kbd_rx.pop(0) if self.kbd_rx else 0
        if port == 0x32:
            return 0x02 if self.com_rx else 0x00
        if port == 0x30:
            return self.com_rx.pop(0) if self.com_rx else 0
        if port == 0x42:
            return 0x04 if self.prt_ready else 0x00
        if port == 0x91:
            return self.cmt.read_data()
        if port == 0x93:
            return self.cmt.status()
        if port == 0x90:
            return self.fdc.msr()
        if port == 0x92:
            return self.fdc.read_data()
        if port == 0x94:
            return self.fdc.status()
        if port == 0xBE:
            return 0xFC  # 1 MB interface selected
        if port == 0xA9:
            return self._cg_read()
        if 0x140 <= port <= 0x14E:
            return self.pp1284.read(port)
        if port in (0x02, 0x0A):
            # 8259 data port: a read returns the interrupt
            # mask register the model tracks (a real 8259
            # returns the IMR once the ICW sequence has run);
            # before any OCW1 the tracked value is None and
            # the bus floats high, as with unmodelled ports.
            mask = self.pic[port]["mask"]
            return 0xFF if mask is None else mask
        if port in (0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x0D, 0x0F):
            return self.dmac.read_chan((port >> 1) & 7)
        if port in (0x11, 0x13, 0x15, 0x17, 0x19, 0x1B, 0x1D, 0x1F):
            return self.dmac.read_cont((port >> 1) & 7)
        if port in (0x21, 0x23, 0x25, 0x27):
            return self.dmac.read_page(port)
        if port == 0x22:
            return self.cal_mode
        if port == 0x33:
            # System port B readback: only bit 0 (the calendar
            # serial output bit) is modelled; the upper bits
            # mirror the fork device's readback pattern.
            return 0xF0 | (self.cal_out & 1)
        if port == 0xF6:
            return 0x5E | (0 if self.a20_open else 1)
        if port == 0xF2:
            return 0x2E | (0 if self.a20_open else 1)
        return 0xFF

    # -- CG window ----------------------------------------------------
    def _cg_offset(self, row, cell):
        base = (row - 0x21) * 0xC00 + (cell - 0x20) * 32
        return base + (16 if self.cg_right else 0) + (self.cg_line & 0x0F)

    def _cg_read(self):
        if self.font is None:
            return 0xFF
        hi = (self.cg_code >> 8) & 0xFF   # JIS cell (ten)
        lo = self.cg_code & 0xFF          # JIS row (ku) - 20h
        if hi == 0:                       # ANK: the low byte is the code
            if self.kcg_dot:
                return self.font[0x800 + lo * 16 + (self.cg_line & 0x0F)]
            return self.font[lo * 8 + (self.cg_line & 0x07)]
        row = lo + 0x20
        if lo in (0x56, 0x57):            # gaiji rows 76h/77h: RAM store
            off = self._cg_offset(row, hi) - (0x76 - 0x21) * 0xC00
            return self.gaiji[off] if 0 <= off < len(self.gaiji) else 0
        if not (0x21 <= row <= 0x7C and 0x21 <= hi <= 0x7E):
            return 0
        if lo in (0x09, 0x0A, 0x0B):      # half-width rows 29h-2Bh
            if self.cg_right:
                return 0
            off = (row - 0x21) * 0xC00 + (hi - 0x20) * 32 \
                + (self.cg_line & 0x0F)
            return self.font[0x1800 + off]
        return self.font[0x1800 + self._cg_offset(row, hi)]

    def _cg_write(self, value):
        # The window accepts pattern writes for the gaiji area
        # only (code low byte 56h/57h, the hardware gate).
        if (self.cg_code & 0x7E) != 0x56:
            return
        hi = (self.cg_code >> 8) & 0xFF
        row = (self.cg_code & 0xFF) + 0x20
        off = self._cg_offset(row, hi) - (0x76 - 0x21) * 0xC00
        if 0 <= off < len(self.gaiji):
            self.gaiji[off] = value

    def port_out(self, port, value, size=1):
        self.port_log.append(("out", port, value))
        if port == 0x77:
            # 8253 control: channel/access/mode.  The BIOS's POST
            # arm is 36h: channel 0, LSB+MSB, mode 3.
            self.pit_access = (value >> 4) & 3
            self.pit_latch = None
        elif port == 0x71:
            if self.pit_access == 1:
                self.pit_divisor = value or 0x10000
            elif self.pit_access == 2:
                self.pit_divisor = (value << 8) or 0x10000
            else:
                if self.pit_latch is None:
                    self.pit_latch = value
                else:
                    self.pit_divisor = ((self.pit_latch | (value << 8))
                                        or 0x10000)
                    self.pit_latch = None
        if port in (0x00, 0x08):
            if value & 0x10:    # ICW1: ICW2/3/4 follow
                self.pic[port + 2]["stage"] = 1
            elif port == 0x00 and value & 0x20:
                # OCW2 end-of-interrupt.  Only IRQ0 uses the
                # in-service state in this model.
                if not (value & 0x40) or (value & 0x07) == 0:
                    self.irq0_in_service = False
        elif port in (0x02, 0x0A):
            pic = self.pic[port]
            if pic["stage"] == 1:
                pic["base"] = value
                pic["stage"] = 2
            elif pic["stage"] == 2:
                pic["icw3"] = value
                pic["stage"] = 3
            elif pic["stage"] == 3:
                pic["icw4"] = value
                pic["stage"] = 0
            else:
                pic["mask"] = value
        if port in (0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x0D, 0x0F):
            self.dmac.write_chan((port >> 1) & 7, value)
        elif port in (0x11, 0x13, 0x15, 0x17, 0x19, 0x1B, 0x1D, 0x1F):
            self.dmac.write_cont((port >> 1) & 7, value)
        elif port in (0x21, 0x23, 0x25, 0x27):
            self.dmac.write_page(port, value)
        elif port == 0x29:
            self.dmac.write_bank(value)
        if port == 0x22:
            self.cal_mode = value
        elif port == 0x20:
            self._cal_serial_write(value)
        if port == 0xF2:
            self._set_a20(True)
        elif port == 0xF6:
            if value == 0x02:
                self._set_a20(True)
            elif value == 0x03:
                self._set_a20(False)
        if port == 0x640:
            if size == 2:
                self.ide.write_data_word(value)
            return
        if port in (0x430, 0x432):
            return
        if port in (0x642, 0x644, 0x646, 0x648, 0x64A, 0x64C, 0x64E):
            self.ide.write_register(port, value)
            return
        if port == 0x68:
            if value <= 0x0F:
                self.mode1[value >> 1] = value & 1
            if value in (0x0A, 0x0B):
                self.kcg_dot = value & 1
        elif port == 0xA1:
            self.cg_code = (value << 8) | (self.cg_code & 0xFF)
        elif port == 0xA3:
            self.cg_code = (self.cg_code & 0xFF00) | value
        elif port == 0xA5:
            self.cg_line = value & 0x1F
            self.cg_right = 0 if (value & 0x20) else 1
        elif port == 0xA9:
            self._cg_write(value)
        elif port == 0x43D:
            if value in (0x02, 0x12):
                self._set_window(7)
            elif value in (0x00, 0x10, 0x18):
                self._set_window(4)
        elif port == 0x43F:
            if (value & 0xF0) == 0xE0:
                self._set_window((value >> 1) & 7)
        elif port == 0x40:
            self.prt_data.append(value)
        elif port == 0x91:
            self.cmt.write_data(value)
        elif port == 0x95:
            self.cmt.latch_lo = value
        elif port == 0x97:
            self.cmt.latch_hi = value
        elif port == 0x92:
            self.fdc.write_data(value)
        elif port == 0x94:
            self.fdc.ctrl = value
            if not (value & 0x80):
                self.fdc.reset()
        elif port == 0xBE:
            self.fdc.mode = value
        elif 0x140 <= port <= 0x14E:
            self.pp1284.write(port, value)
        self.gfx.handle_port_out(port, value)

    def _cal_latch(self):
        """Latch cal_time into the serial output register,
        packed as the fork device packs it (BCD fields, month
        and weekday raw); the 4993 format shifts the block
        left four bits."""
        year, mon, wday, day, hour, minute, sec = self.cal_time
        v = sec | (minute << 8) | (hour << 16) | (day << 24) \
            | (wday << 32) | (mon << 36) | (year << 40)
        if self.cal_mode & 0x20:
            v <<= 4
        self.cal_out = v

    def _cal_serial_write(self, value):
        """Port 20h write, mirroring the fork device: a
        command is captured on the STB falling edge from the
        low three bits of the previous port value; each CLK
        falling edge shifts one bit out of the output
        register (and one bit in, into the shift register
        while the REGISTER SHIFT command is active)."""
        if (self.cal_port & 0x08) and not (value & 0x08):
            self.cal_cmd = self.cal_port & 0x07
            if self.cal_cmd == 0x03:        # TIME READ
                self._cal_latch()
            elif self.cal_cmd == 0x01:      # REGISTER SHIFT
                self.cal_shift = 0
                self.cal_shift_count = 0
            elif self.cal_cmd == 0x07:      # EXTEND
                self.cal_cmd = self.cal_cmd_shift & 0x0F
                if self.cal_cmd == 0x03:
                    self._cal_latch()
        if (self.cal_port & 0x10) and not (value & 0x10):
            data_in = 1 if (self.cal_port & 0x20) else 0
            if self.cal_cmd == 0x01 and self.cal_shift_count < 64:
                self.cal_shift |= data_in << self.cal_shift_count
                self.cal_shift_count += 1
            else:
                self.cal_cmd_shift = \
                    ((self.cal_cmd_shift | (data_in << 4)) >> 1) & 0xFF
            self.cal_out >>= 1
        self.cal_port = value

    def _in_hook(self, uc, port, size, _ud):
        val = self.port_in(port, size)
        return val & (0xFF if size == 1 else 0xFFFF)

    def _out_hook(self, uc, port, size, value, _ud):
        self.port_out(port, value & (0xFF if size == 1 else 0xFFFF), size)

    def _intr_hook(self, uc, intno, _ud):
        """Unicorn does not dispatch real-mode software
        interrupts (the int instruction raises
        UC_ERR_EXCEPTION), so emulate the IVT dispatch:
        push FLAGS/CS/IP (IP in the hook is the return
        address), clear IF/TF, and jump through the vector.
        The handler's iret is a plain instruction and runs
        natively.  (The BASIC harness's pattern.)"""
        ss = uc.reg_read(UC_X86_REG_SS)
        sp = uc.reg_read(UC_X86_REG_SP)

        def push(v):
            nonlocal sp
            sp = (sp - 2) & 0xFFFF
            uc.mem_write(ss * 16 + sp, struct.pack("<H", v & 0xFFFF))

        push(uc.reg_read(UC_X86_REG_EFLAGS))
        push(uc.reg_read(UC_X86_REG_CS))
        push(uc.reg_read(UC_X86_REG_IP))
        uc.reg_write(UC_X86_REG_SP, sp)
        uc.reg_write(UC_X86_REG_EFLAGS,
                     uc.reg_read(UC_X86_REG_EFLAGS) & ~0x300)
        off, seg = struct.unpack("<HH", uc.mem_read(4 * intno, 4))
        uc.reg_write(UC_X86_REG_CS, seg)
        uc.reg_write(UC_X86_REG_IP, off)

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

    def _timer_interval(self):
        return max(1, (self.timer_cpu_hz * self.pit_divisor) // 2457600)

    def _timer_advance(self, count):
        if not self.timer_irq or self._timer_suspend:
            return
        self.pit_elapsed += count
        interval = self._timer_interval()
        while self.pit_elapsed >= interval:
            self.pit_elapsed -= interval
            self.irq0_pending = True
        self._try_irq0()

    def _try_irq0(self):
        if (not self.timer_irq or self._timer_suspend
                or not self.irq0_pending or self.irq0_in_service):
            return
        mask = self.pic[0x02]["mask"]
        if mask is None or (mask & 0x01):
            return
        uc = self.uc
        if not (uc.reg_read(UC_X86_REG_EFLAGS) & 0x200):
            return
        off, seg = struct.unpack("<HH", uc.mem_read(4 * 0x08, 4))
        if off == 0 and seg == 0:
            return
        ss = uc.reg_read(UC_X86_REG_SS)
        sp = uc.reg_read(UC_X86_REG_SP)

        def push(v):
            nonlocal sp
            sp = (sp - 2) & 0xFFFF
            uc.mem_write(ss * 16 + sp, struct.pack("<H", v & 0xFFFF))

        push(uc.reg_read(UC_X86_REG_EFLAGS))
        push(uc.reg_read(UC_X86_REG_CS))
        push(uc.reg_read(UC_X86_REG_IP))
        uc.reg_write(UC_X86_REG_SP, sp)
        uc.reg_write(UC_X86_REG_EFLAGS,
                     uc.reg_read(UC_X86_REG_EFLAGS) & ~0x300)
        uc.reg_write(UC_X86_REG_CS, seg)
        uc.reg_write(UC_X86_REG_IP, off)
        self.irq0_in_service = True
        self.irq0_pending = False
        self.timer_ticks += 1

    def run(self, cs, ip, budget=BUDGET):
        uc = self.uc
        uc.reg_write(UC_X86_REG_CS, cs)
        uc.reg_write(UC_X86_REG_IP, ip)
        if not self.timer_irq or self._timer_suspend:
            try:
                uc.emu_start(cs * 16 + ip, 0, count=budget)
            except Exception:
                pass  # HLT and friends: the assertions decide
            return
        remaining = budget
        while remaining > 0:
            chunk = min(remaining, self._timer_interval())
            try:
                uc.emu_start(
                    uc.reg_read(UC_X86_REG_CS) * 16
                    + uc.reg_read(UC_X86_REG_IP),
                    0, count=chunk)
            except Exception:
                pass
            remaining -= chunk
            self._timer_advance(chunk)
            if self.stopped:
                break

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
        suspend = self._timer_suspend
        self._timer_suspend = True
        try:
            self.run(seg, off, budget)
        finally:
            self._timer_suspend = suspend
        self.stop_addrs = set()

    def word(self, phys):
        return struct.unpack("<H", self.uc.mem_read(phys, 2))[0]

    def byte(self, phys):
        return self.uc.mem_read(phys, 1)[0]


_SENTINEL = object()


class _ByteQueueProxy:
    def __init__(self, push_fn, clear_fn, len_fn=None):
        self._push = push_fn
        self._clear = clear_fn
        self._len = len_fn

    def append(self, val):
        self._push(bytes([val & 0xFF]))

    def extend(self, data):
        b = bytes(data)
        if b:
            self._push(b)

    def __iadd__(self, data):
        self.extend(data)
        return self

    def clear(self):
        self._clear()

    def __len__(self):
        return int(self._len()) if self._len is not None else 0

    def __bool__(self):
        return len(self) > 0


class _PortLogProxy:
    def __init__(self, lib, c_handle):
        self._lib = lib
        self._c = c_handle

    def _snapshot(self):
        n = self._lib.pc98_port_log_len(self._c)
        if n == 0:
            return []
        arr = (_Pc98PortLogEntry * n)()
        copied = self._lib.pc98_port_log_copy(self._c, arr, n)
        out = []
        for i in range(copied):
            e = arr[i]
            if e.is_out:
                out.append(("out", e.port, e.value))
            else:
                out.append(("in", e.port))
        return out

    def clear(self):
        self._lib.pc98_port_log_clear(self._c)

    def __len__(self):
        return int(self._lib.pc98_port_log_len(self._c))

    def __iter__(self):
        return iter(self._snapshot())

    def __getitem__(self, item):
        return self._snapshot()[item]

    def __delitem__(self, item):
        if isinstance(item, slice) and item == slice(None):
            self.clear()
            return
        raise TypeError("only full-slice deletion (del port_log[:]) is supported")

    def __eq__(self, other):
        if isinstance(other, _PortLogProxy):
            return self._snapshot() == other._snapshot()
        return self._snapshot() == other

    def __repr__(self):
        return repr(self._snapshot())


class _PicEntryProxy:
    def __init__(self, lib, c_handle, which):
        self._lib = lib
        self._c = c_handle
        self._which = which

    def __getitem__(self, key):
        st = _Pc98PicState()
        self._lib.pc98_get_pic(self._c, self._which, ctypes.byref(st))
        if key == "stage":
            return st.stage
        if key == "base":
            return st.base if st.has_base else None
        if key == "icw3":
            return st.icw3 if st.has_icw3 else None
        if key == "icw4":
            return st.icw4 if st.has_icw4 else None
        if key == "mask":
            return st.mask if st.has_mask else None
        raise KeyError(key)


class _Mode1Proxy:
    def __init__(self, lib, c_handle):
        self._lib = lib
        self._c = c_handle

    def __getitem__(self, idx):
        return int(self._lib.pc98_get_mode1(self._c, int(idx)))


class _DmacChanProxy:
    def __init__(self, lib, c_handle, idx):
        self._lib = lib
        self._c = c_handle
        self._idx = idx

    def _read(self):
        ba = ctypes.c_uint16()
        bc = ctypes.c_uint16()
        nc = ctypes.c_uint32()
        mode = ctypes.c_uint8()
        page = ctypes.c_uint8()
        bw = ctypes.c_uint8()
        self._lib.pc98_dmac_get_chan(
            self._c, self._idx, ctypes.byref(ba), ctypes.byref(bc),
            ctypes.byref(nc), ctypes.byref(mode), ctypes.byref(page),
            ctypes.byref(bw))
        return ba.value, bc.value, nc.value, mode.value, page.value, bw.value

    @property
    def base_addr(self):
        return self._read()[0]

    @property
    def base_count(self):
        return self._read()[1]

    @property
    def now_count(self):
        return self._read()[2]

    @property
    def mode(self):
        return self._read()[3]

    @property
    def page(self):
        return self._read()[4]

    @property
    def bank_wrap(self):
        return self._read()[5]

    @property
    def dir(self):
        return -1 if (self.mode & 0x20) else 1

    def cur_addr(self):
        ba, _, nc, mode, _, _ = self._read()
        d = -1 if (mode & 0x20) else 1
        return (ba + nc * d) & 0xFFFF

    def phys(self):
        return (self.page << 16) | self.cur_addr()


class _DmacProxy:
    def __init__(self, lib, c_handle):
        self._lib = lib
        self._c = c_handle
        self.chan = [_DmacChanProxy(lib, c_handle, i) for i in range(4)]

    @property
    def mask(self):
        return int(self._lib.pc98_dmac_get_mask(self._c))

    def reset(self):
        self._lib.pc98_dmac_reset(self._c)


class _SectorDictProxy:
    def __init__(self, lib, c_handle, backing):
        self._lib = lib
        self._c = c_handle
        self._backing = backing

    def __getitem__(self, key):
        c, h, r = key
        buf = ctypes.create_string_buffer(4096)
        n = self._lib.pc98_fdc_get_sector(self._c, c, h, r, buf, 4096)
        if n < 0:
            raise KeyError(key)
        return buf.raw[:n]

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __setitem__(self, key, val):
        c, h, r = key
        b = bytes(val)
        self._backing[key] = b
        self._lib.pc98_fdc_set_sector(self._c, c, h, r, b, len(b))

    def __contains__(self, key):
        return self.get(key) is not None


class _FdcProxy:
    def __init__(self, lib, c_handle, media):
        self._lib = lib
        self._c = c_handle
        self._media = None
        self.media = media

    @property
    def media(self):
        return self._media

    @media.setter
    def media(self, value):
        self._lib.pc98_fdc_clear_media(self._c)
        if value is None:
            self._media = None
            return
        self._lib.pc98_fdc_set_default_n(self._c, int(value.get("n", 3)))
        sectors = dict(value.get("sectors", {}))
        for (c, h, r), data in sectors.items():
            b = bytes(data)
            self._lib.pc98_fdc_set_sector(self._c, c, h, r, b, len(b))
        self._media = {
            "n": value.get("n", 3),
            "sectors": _SectorDictProxy(self._lib, self._c, sectors),
        }

    def reset(self):
        self._lib.pc98_port_out(self._c, 0x94, 0, 1)


class _CmtProxy:
    def __init__(self, lib, c_handle):
        self._lib = lib
        self._c = c_handle

    @property
    def tx(self):
        n = self._lib.pc98_cmt_get_tx(self._c, None, 0)
        if n == 0:
            return b""
        buf = ctypes.create_string_buffer(n)
        self._lib.pc98_cmt_get_tx(self._c, buf, n)
        return buf.raw[:n]

    @property
    def latch_lo(self):
        return int(self._lib.pc98_cmt_latch_lo(self._c))


class CMachine:
    def __init__(self, banks, media=None, verbose=False,
                 cmt=None, fd_drives=(0,), ide_present=False,
                 ext_mib=0, ide_rom=None, gdc_vsync=False,
                 gdc_vsync_period=200, timer_irq=False,
                 timer_cpu_hz=8_000_000, gfx_enabled=True,
                 log_ports=True, audio_enabled=False):
        lib = _load_core_lib()
        if lib is None:
            raise RuntimeError("libunicorn_pc98.so is unavailable")
        self._lib = lib
        self.banks = banks
        self.verbose = verbose

        cfg = _Pc98Config()
        lib.pc98_config_default(ctypes.byref(cfg))
        cfg.ext_mib = int(ext_mib)
        cfg.a20_enabled = 1
        cfg.gdc_vsync = 1 if gdc_vsync else 0
        cfg.gdc_vsync_period = max(1, int(gdc_vsync_period))
        cfg.timer_irq = 1 if timer_irq else 0
        cfg.timer_cpu_hz = max(1, int(timer_cpu_hz))
        cfg.ide_present = 1 if ide_present else 0
        cfg.pp1284_present = 0
        cfg.prt_ready = 1
        cfg.gfx_enabled = 1 if gfx_enabled else 0
        cfg.log_ports = 1 if log_ports else 0
        drives_mask = 0
        for d in fd_drives:
            drives_mask |= 1 << int(d)
        cfg.fd_drives_mask = drives_mask

        self.uc = Uc(UC_ARCH_X86, UC_MODE_16)
        self._c = lib.pc98_attach(self.uc._uch, ctypes.byref(cfg))
        if not self._c:
            raise RuntimeError("pc98_attach failed")
        self._finalizer = weakref.finalize(self.uc, lib.pc98_destroy, self._c)

        for idx, bank in enumerate(banks):
            lib.pc98_load_bank(self._c, idx, bank, len(bank))
        if ide_rom is not None:
            lib.pc98_load_ide_rom(self._c, ide_rom, len(ide_rom))
        if gfx_enabled:
            font = load_font()
            if font is not None:
                lib.pc98_load_font(self._c, font, len(font))
        if audio_enabled:
            lib.pc98_enable_opna.argtypes = [ctypes.c_void_p]
            lib.pc98_enable_opna.restype = ctypes.c_int
            lib.pc98_enable_opna(self._c)
        if cmt is not None:
            b = bytes(cmt)
            lib.pc98_cmt_set_stream(self._c, b, len(b))

        self.gfx = Pc98GfxDevice(c_handle=lib.pc98_gfx(self._c))
        self.gfx.attach(self.uc)

        self.fdc = _FdcProxy(lib, self._c, media)
        self.cmt = _CmtProxy(lib, self._c)
        self.dmac = _DmacProxy(lib, self._c)
        self.clock = ClockStub()
        self.pic = {
            0x02: _PicEntryProxy(lib, self._c, 0),
            0x0A: _PicEntryProxy(lib, self._c, 1),
        }
        self.mode1 = _Mode1Proxy(lib, self._c)
        self.port_log = _PortLogProxy(lib, self._c)
        self.kbd_rx = _ByteQueueProxy(
            lambda b: lib.pc98_kbd_push(self._c, b, len(b)),
            lambda: lib.pc98_kbd_clear(self._c),
            lambda: lib.pc98_kbd_len(self._c),
        )
        self.com_rx = _ByteQueueProxy(
            lambda b: lib.pc98_com_push(self._c, b, len(b)),
            lambda: lib.pc98_com_clear(self._c),
        )

        self._stop_addrs = set()
        self._stop_on_magic = False
        self._ide = IDEStub(ide_present)
        self._pp1284 = PP1284Stub()
        self._use_py_ide = bool(ide_present)
        self._use_py_pp1284 = False
        self._in_cb = None
        self._out_cb = None
        if self._use_py_ide:
            self._arm_ext_callbacks()

    def _arm_ext_callbacks(self):
        if self._in_cb is not None:
            return

        @_PORT_IN_CB
        def _on_in(_ud, port, size, out_val):
            if self._use_py_ide:
                if port == 0x640:
                    out_val[0] = self._ide.read_data_word() if size == 2 else 0xFF
                    return 1
                if port in (0x642, 0x644, 0x646, 0x648, 0x64A, 0x64C, 0x64E):
                    out_val[0] = self._ide.read_register(port)
                    return 1
                if port in (0x430, 0x432):
                    out_val[0] = 0x01 if (port == 0x430 and self._ide.present) else 0x00
                    return 1
            if self._use_py_pp1284 and 0x140 <= port <= 0x14E:
                out_val[0] = self._pp1284.read(port)
                return 1
            return 0

        @_PORT_OUT_CB
        def _on_out(_ud, port, size, val):
            if self._use_py_ide:
                if port == 0x640:
                    if size == 2:
                        self._ide.write_data_word(val)
                    return 1
                if port in (0x430, 0x432):
                    return 1
                if port in (0x642, 0x644, 0x646, 0x648, 0x64A, 0x64C, 0x64E):
                    self._ide.write_register(port, val)
                    return 1
            if self._use_py_pp1284 and 0x140 <= port <= 0x14E:
                self._pp1284.write(port, val)
                return 1
            return 0

        self._in_cb = _on_in
        self._out_cb = _on_out
        self._lib.pc98_set_port_callbacks(self._c, self._in_cb, self._out_cb, None)

    @property
    def ide(self):
        if not self._use_py_ide:
            self._use_py_ide = True
            self._arm_ext_callbacks()
        return self._ide

    @ide.setter
    def ide(self, value):
        self._ide = value
        self._use_py_ide = True
        self._arm_ext_callbacks()

    @property
    def pp1284(self):
        if not self._use_py_pp1284:
            self._use_py_pp1284 = True
            self._arm_ext_callbacks()
        return self._pp1284

    @pp1284.setter
    def pp1284(self, value):
        self._pp1284 = value
        self._use_py_pp1284 = True
        self._arm_ext_callbacks()

    @property
    def a20_open(self):
        return bool(self._lib.pc98_get_a20(self._c))

    def _set_a20(self, enable):
        self._lib.pc98_set_a20(self._c, 1 if enable else 0)

    @property
    def window(self):
        return int(self._lib.pc98_get_window(self._c))

    def _set_window(self, bank):
        self._lib.pc98_set_window(self._c, int(bank))

    @property
    def timer_ticks(self):
        return int(self._lib.pc98_get_timer_ticks(self._c))

    @property
    def irq0_pending(self):
        return bool(self._lib.pc98_get_irq0_pending(self._c))

    @property
    def irq0_in_service(self):
        return bool(self._lib.pc98_get_irq0_in_service(self._c))

    @property
    def pit_divisor(self):
        return int(self._lib.pc98_get_pit_divisor(self._c))

    @property
    def stopped(self):
        if hasattr(self, "_stopped_override") and self._stopped_override is not _SENTINEL:
            return self._stopped_override
        if not self._lib.pc98_was_stopped(self._c):
            return None
        if self._lib.pc98_stopped_magic(self._c):
            return "magic"
        return int(self._lib.pc98_stopped_addr(self._c))

    @stopped.setter
    def stopped(self, value):
        self._stopped_override = value

    @property
    def cal_mode(self):
        return int(self._lib.pc98_get_cal_mode(self._c))

    @cal_mode.setter
    def cal_mode(self, value):
        self._lib.pc98_set_cal_mode(self._c, int(value) & 0xFF)

    @property
    def cal_time(self):
        return self._cal_time

    @cal_time.setter
    def cal_time(self, value):
        self._cal_time = tuple(value)
        self._lib.pc98_set_cal_time(self._c, bytes(self._cal_time))

    @property
    def prt_ready(self):
        return getattr(self, "_prt_ready", True)

    @prt_ready.setter
    def prt_ready(self, value):
        self._prt_ready = bool(value)
        self._lib.pc98_prt_set_ready(self._c, 1 if value else 0)

    @property
    def prt_data(self):
        n = self._lib.pc98_prt_get_data(self._c, None, 0)
        if n == 0:
            return bytearray()
        buf = ctypes.create_string_buffer(n)
        self._lib.pc98_prt_get_data(self._c, buf, n)
        return bytearray(buf.raw[:n])

    @property
    def stop_addrs(self):
        return self._stop_addrs

    @stop_addrs.setter
    def stop_addrs(self, addrs):
        self._stop_addrs = set(addrs)
        if not self._stop_addrs:
            self._lib.pc98_set_stop_addrs(self._c, None, 0)
        else:
            arr = (ctypes.c_uint32 * len(self._stop_addrs))(*self._stop_addrs)
            self._lib.pc98_set_stop_addrs(self._c, arr, len(self._stop_addrs))

    @property
    def stop_on_magic(self):
        return self._stop_on_magic

    @stop_on_magic.setter
    def stop_on_magic(self, enable):
        self._stop_on_magic = bool(enable)
        self._lib.pc98_set_magic_stop(
            self._c, 1 if self._stop_on_magic else 0, RESULT_PHYS)

    def port_in(self, port, size=1):
        return int(self._lib.pc98_port_in(self._c, int(port), int(size)))

    def port_out(self, port, value, size=1):
        self._lib.pc98_port_out(self._c, int(port), int(value), int(size))

    def mouse_move(self, dx, dy, buttons=0):
        """Feed the guest 8255 bus-mouse counters (buttons: 1=left,
        2=right, 4=middle, pressed)."""
        self._lib.pc98_mouseif_move(self._c, int(dx), int(dy), int(buttons))

    def run(self, cs, ip, budget=BUDGET):
        self._stopped_override = _SENTINEL
        self._lib.pc98_run(self._c, int(cs), int(ip), int(budget))

    def invoke(self, seg, off, regs=None, budget=BUDGET):
        self._stopped_override = _SENTINEL
        for reg, val in (regs or {}).items():
            self.uc.reg_write(reg, val)
        self._lib.pc98_invoke(self._c, int(seg), int(off), int(budget))

    def _intr_hook(self, _uc, intno, _ud):
        self._lib.pc98_raise_int(self._c, int(intno) & 0xFF)

    def word(self, phys):
        return struct.unpack("<H", self.uc.mem_read(phys, 2))[0]

    def byte(self, phys):
        return self.uc.mem_read(phys, 1)[0]

    def load_fd_file(self, path):
        if self._lib.pc98_fdc_load_file(self._c, os.fsencode(path)) != 0:
            raise ValueError("cannot load FD image: %s" % path)
        self.fdc._media = {
            "n": 3,
            "sectors": _SectorDictProxy(self._lib, self._c, {}),
        }

    def screen_text(self):
        buf = ctypes.create_string_buffer(2001)
        n = self._lib.pc98_render_tvram_ascii(self._c, buf, 2001)
        return buf.raw[:n].decode("ascii")

    def capture_snapshot(self):
        return self._lib.pc98_snapshot_capture(self._c)

    def restore_snapshot(self, snap):
        if self._lib.pc98_snapshot_restore(self._c, snap) != 0:
            raise RuntimeError("pc98_snapshot_restore failed")


def _select_machine_class():
    req = os.environ.get("PC98_BIOS_BACKEND", "auto").lower()
    if req == "python":
        return _PythonMachine
    if _load_core_lib() is not None:
        return CMachine
    if req == "c":
        raise RuntimeError("PC98_BIOS_BACKEND=c requested but libunicorn_pc98.so is unavailable")
    return _PythonMachine


Machine = _select_machine_class()


# ---------------------------------------------------------------- cases

def build_probe_ipl():
    """Assemble tests/mb/probe-ipl.asm with Open Watcom (wasm + wlink).
    Returns the flat binary, or None when the toolchain is unavailable."""
    src = os.path.join(ROOT, "tests", "mb", "probe-ipl.asm")
    outdir = os.path.join(ROOT, "build", "harness-probes")
    os.makedirs(outdir, exist_ok=True)
    env = dict(os.environ)
    watcom_bin = env.get("WATCOM_BIN") or os.path.join(ROOT, ".tools", "watcom", "binl64")
    if os.path.isdir(watcom_bin):
        env["PATH"] = watcom_bin + ":" + env.get("PATH", "")
    with tempfile.TemporaryDirectory(dir=outdir, prefix="probe-") as tmpdir:
        obj = os.path.join(tmpdir, "probe-ipl.obj")
        binp = os.path.join(tmpdir, "probe-ipl.bin")
        try:
            subprocess.run(["wasm", "-q", "-0", "-mt", src, f"-fo={obj}"],
                           check=True, env=env, capture_output=True)
            subprocess.run(["wlink", "FORMAT", "RAW", "BIN",
                            "OPTION", "NODEFAULTLIBS", "OPTION", "QUIET",
                            "NAME", binp, "FILE", obj],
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
    BASIC bank (F8000h reached with bank 7 in the window).
    The machine's own code hook stays registered alongside;
    this adds the hand-over stop condition."""
    def hook(uc, address, size, ud):
        if getattr(m, "_post_done", False):
            return          # fired already: a case may run on
        if address == 0xE8000 and m.window == 7:
            m._post_done = True
            m.stopped = "basic"
            uc.emu_stop()

    m.uc.hook_add(UC_HOOK_CODE, hook, None, 0xE8000, 0xE8000)
    m.run(0xF800, 0x7FF0)
    return m.stopped


def ivt(m, vector):
    off = m.word(vector * 4)
    seg = m.word(vector * 4 + 2)
    return seg, off


def need_banks(banks):
    if banks is None:
        return "bank image not built (dist/banks missing)"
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
    if seg18 != 0xF800:
        problems.append("IVT[18h] segment %04x want f800" % seg18)
    if seg1b != 0xF800:
        problems.append("IVT[1bh] segment %04x want f800" % seg1b)
    if (seg1e, off1e) != (0xF800, 0x000A):
        problems.append("IVT[1eh] = %04x:%04x want f800:000a" % (seg1e, off1e))
    if m.byte(0x0500) != 0x01:
        problems.append("[0500] = %02x want 01" % m.byte(0x0500))
    if not (m.byte(0x054C) & 0x04):
        problems.append("[054C] bit 2 is clear; expected the default analog graphics option")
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


def case_post_ivt_fill(banks):
    """minimal-boot.md section 2 (IVT completion): POST leaves
    no vector in the BIOS range 00h-1Fh at 0000:0000 -- every
    vector the minimal set does not serve points at the same
    IRET stub as INT 1Dh.  A genuine POST publishes a complete
    table, and consumers read it as published state: HIMEM.SYS
    3.10's A20 detect compares IVT[00h..80h] against the memory
    at 1 MiB (the aliasing wrap test), so a zeroed window over
    the zeroed start of extended memory reads as "A20 off"
    even with the gate open and its install aborts with the
    A20 error (measured on the fork, 2026-12-09)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    served = {0x08, 0x09, 0x0A, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F}
    slave_irqs = set(range(0x10, 0x18))
    stub = ivt(m, 0x1D)
    slave_stub = ivt(m, 0x10)
    problems = []
    if slave_stub[0] != 0xF800:
        problems.append("IVT[10h] = %04x:%04x, want segment f800" % slave_stub)
    for vec in range(0x20):
        entry = ivt(m, vec)
        if entry == (0, 0):
            problems.append("IVT[%02xh] left at 0000:0000" % vec)
        elif vec in slave_irqs and vec not in served:
            if entry != slave_stub:
                problems.append(
                    "IVT[%02xh] = %04x:%04x, want the slave EOI stub "
                    "%04x:%04x" % (vec, entry[0], entry[1],
                                   slave_stub[0], slave_stub[1]))
        elif vec not in served and entry != stub:
            problems.append(
                "IVT[%02xh] = %04x:%04x, want the IRET stub "
                "%04x:%04x" % (vec, entry[0], entry[1],
                               stub[0], stub[1]))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "all 32 BIOS-range vectors populated; " \
        "slave IRQs point at slave EOI stub and other unserved ones at IRET stub"

def _last_csrform_dc(m):
    """DC bit (bit 7 of parameter byte 0) of the most recent
    GDC CSRFORM (4Bh) in the port log, or None if there is
    none."""
    cmds = [i for i, e in enumerate(m.port_log)
            if e[0] == "out" and e[1] == 0x62 and e[2] == 0x4B]
    if not cmds:
        return None
    i = cmds[-1]
    params = [e[2] for e in m.port_log[i:]
              if e[0] == "out" and e[1] == 0x60]
    if not params:
        return None
    return 1 if params[0] & 0x80 else 0


def case_post_cursor(banks):
    """minimal-boot.md section 3 (cursor hand-off note): POST
    hands over with the text cursor HIDDEN -- the cursor-on
    flag [053Eh] clear and the last CSRFORM applied with
    DC=0 -- because the stock firmware's POST leaves its
    visibility state clear ("initially hidden until
    AH=11h") and the consumer that wants a cursor asks for
    it itself.  AH=11h then shows it (flag set, CSRFORM
    with DC=1) and AH=12h hides it again.  Measured on the
    fork, 2026-12-09: with a cursor-on hand-over, a program
    that never issues a cursor call showed a blinking text
    cursor over its own screen."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    if m.byte(0x053E) != 0:
        return "fail", "cursor-on flag [053e] = %02x at hand-over, " \
            "want 00 (hidden)" % m.byte(0x053E)
    dc = _last_csrform_dc(m)
    if dc is None:
        return "fail", "no CSRFORM issued during POST"
    if dc != 0:
        return "fail", "last CSRFORM before hand-over has DC set " \
            "(cursor visible)"
    seg, off = ivt(m, 0x18)
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1100})
    if m.byte(0x053E) != 1:
        return "fail", "AH=11h did not set the cursor-on flag"
    if _last_csrform_dc(m) != 1:
        return "fail", "AH=11h did not apply CSRFORM with DC set"
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1200})
    if m.byte(0x053E) != 0:
        return "fail", "AH=12h did not clear the cursor-on flag"
    if _last_csrform_dc(m) != 0:
        return "fail", "AH=12h did not apply CSRFORM with DC clear"
    return "pass", "POST hands over cursor-hidden; AH=11h shows " \
        "it, AH=12h hides it"


def case_post_int08_eoi(banks):
    """minimal-boot.md section 2 (POST, PIC contract):
    INT 08h (IRQ0, the interval timer) is a served vector
    whose handler acknowledges the master PIC.  On the
    genuine firmware this vector carries the real
    interval-timer handler (the fork bundled source's
    timer_irq); every other unserved vector is a bare
    IRET, and that is fine -- but a bare IRET on IRQ0
    leaves the master's in-service bit set forever, and
    in fully nested mode that inhibits every
    lower-priority line for the rest of the session.  A
    guest that unmasks IRQ0 (a legitimate thing to do)
    and then waits for its INT 0Ah (IRQ2) interrupt waits
    forever: measured on the fork, 2026-12-09, with the
    PIC showing IRR2 pending, ISR0 stuck, IF=1."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x08)
    if (seg, off) == ivt(m, 0x1D):
        return "fail", "IVT[08h] is the bare IRET stub"
    if seg != 0xF800:
        return "fail", "IVT[08h] segment %04x, want f800" % seg
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1234})
    if ("out", 0x00, 0x20) not in m.port_log:
        return "fail", "the INT 08h handler sent no EOI (out 00h, 20h)"
    ax = m.uc.reg_read(UC_X86_REG_AX)
    if ax != 0x1234:
        return "fail", "AX = %04x after the handler, want 1234" % ax
    return "pass", "INT 08h handler sends the master EOI and preserves AX"


def case_post_int0a_eoi(banks):
    """minimal-boot.md section 2 (POST, PIC contract):
    INT 0Ah (IRQ2, CRT VSYNC) is a served vector whose handler
    re-arms VSYNC (out 64h) and acknowledges the master PIC
    (out 00h, 20h) while preserving AX."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x0A)
    if (seg, off) == ivt(m, 0x1D):
        return "fail", "IVT[0Ah] is the bare IRET stub"
    if seg != 0xF800:
        return "fail", "IVT[0Ah] segment %04x, want f800" % seg
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1234})
    if not any(op == "out" and port == 0x64 for op, port, _ in m.port_log):
        return "fail", "the INT 0Ah handler did not re-arm VSYNC (out 64h)"
    if ("out", 0x00, 0x20) not in m.port_log:
        return "fail", "the INT 0Ah handler sent no EOI (out 00h, 20h)"
    ax = m.uc.reg_read(UC_X86_REG_AX)
    if ax != 0x1234:
        return "fail", "AX = %04x after the handler, want 1234" % ax
    return "pass", "INT 0Ah handler re-arms VSYNC, sends master EOI, and preserves AX"


def case_disp_clear(banks):
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    switches = bytes((0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF0))
    for i, value in enumerate(switches):
        m.uc.mem_write(0xA3FE2 + 4 * i, bytes([value]))
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1600,
                             UC_X86_REG_DX: 0xE120})
    raw = m.uc.mem_read(0xA0000, 0x4000)
    for i in range(4096):
        if raw[i * 2] != 0x20 or raw[i * 2 + 1] != 0:
            return "fail", "char plane word %d is %02x%02x want 0020" \
                % (i, raw[i * 2 + 1], raw[i * 2])
        aoff = 0x2000 + i * 2
        expected = switches[(aoff - 0x3FE2) // 4] if 0x3FE2 <= aoff <= 0x3FFE and (aoff - 0x3FE2) % 4 == 0 else 0xE1
        if raw[aoff] != expected or raw[aoff + 1] != 0:
            return "fail", "attribute plane word %d is %02x%02x want 00%02x" \
                % (i, raw[aoff + 1], raw[aoff], expected)
    return "pass", "AH=16h filled both planes while preserving eight memory switches"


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
    """AH=0Ah updates CRT_MODE [053Ch] bits 6:0 from AL while preserving
    bit 7 (the POST 400-line CRT indicator); AH=0Bh returns the stored
    byte in AL verbatim."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x18)
    bit7 = m.byte(0x053C) & 0x80
    if bit7 != 0x80:
        return "fail", "POST did not publish CRT_MODE bit 7 (got %02x)" % m.byte(0x053C)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A01})
    want = bit7 | 0x01
    if m.byte(0x053C) != want:
        return "fail", "AH=0Ah AL=01h stored %02x at [053Ch], want %02x" % (m.byte(0x053C), want)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0B00})
    if m.uc.reg_read(UC_X86_REG_AX) & 0xFF != want:
        return "fail", "AH=0Bh returned AL=%02x, want the stored %02x" \
            % (m.uc.reg_read(UC_X86_REG_AX) & 0xFF, want)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A00})
    want = bit7
    if m.byte(0x053C) != want:
        return "fail", "AH=0Ah AL=00h stored %02x at [053Ch], want %02x" % (m.byte(0x053C), want)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0B00})
    if m.uc.reg_read(UC_X86_REG_AX) & 0xFF != want:
        return "fail", "AH=0Bh returned AL=%02x, want the stored %02x" \
            % (m.uc.reg_read(UC_X86_REG_AX) & 0xFF, want)
    for val in (0x00, 0x04, 0x40, 0x80, 0x84, 0x87, 0xFF):
        m.uc.mem_write(0x053C, bytes([val]))
        m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0B5A})
        got_ax = m.uc.reg_read(UC_X86_REG_AX)
        want_ax = 0x0B00 | val
        if got_ax != want_ax:
            return "fail", "AH=0Bh with [053Ch]=%02x returned AX=%04x, want %04x" \
                % (val, got_ax, want_ax)
    return "pass", "AH=0Ah preserves [053Ch] bit 7 and AH=0Bh returns [053Ch] verbatim"


def case_disp_atrsel(banks):
    """AH=0Ah programs mode register 1 from the mode byte:
    ATRSEL from bit 2, COLUMN from bit 1, KAC from bit 3
    (data book ch. 3; NP21W bios0x18_0a).  The ITF phase
    leaves ATRSEL set; POST's own mode set (00h) clears it,
    so the DOS text mode inherits vertical-line attributes,
    and a later AH=0Ah with bit 2 set asks for the
    simple-graphic reading explicitly."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    if m.mode1[0] != 0:
        return "fail", "ATRSEL still set after POST, want clear " \
            "(the ITF phase sets it; the POST mode set owns it after)"
    if m.mode1[2] != 0:
        return "fail", "COLUMN set after POST, want 80 columns"
    if m.mode1[5] != 0:
        return "fail", "KAC in dot access after POST, want code access"
    seg, off = ivt(m, 0x18)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A04})
    if m.mode1[0] != 1:
        return "fail", "AH=0Ah AL=04h did not set ATRSEL"
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A00})
    if m.mode1[0] != 0:
        return "fail", "AH=0Ah AL=00h did not clear ATRSEL"
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A02})
    if m.mode1[2] != 1:
        return "fail", "AH=0Ah AL=02h did not set COLUMN (40 columns)"
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x0A08})
    if m.mode1[5] != 1:
        return "fail", "AH=0Ah AL=08h did not set KAC dot access"
    return "pass", "mode register 1 follows the AH=0Ah mode byte; " \
        "POST hands DOS text mode ATRSEL clear"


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
    format; see src/test-rom-display/: the command byte first,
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


FONT_BUF_SEG, FONT_BUF_OFF = 0x0800, 0x0100
FONT_BUF_PHYS = FONT_BUF_SEG * 16 + FONT_BUF_OFF


def _font_setup(banks):
    err = need_banks(banks)
    if err:
        return None, err
    if load_font() is None:
        return None, "font image not built (dist/font/pc98font.bin missing)"
    m = Machine(banks, media=None)
    run_post(m)
    return m, None


def _font_call(m, dx, fill=0xEE):
    """Invoke INT 18h AH=14h with the buffer at 0800:0100
    pre-filled with a sentinel; return (size word, pattern
    bytes, register dict after the call)."""
    seg, off = ivt(m, 0x18)
    m.uc.mem_write(FONT_BUF_PHYS, bytes([fill]) * 40)
    regs = {UC_X86_REG_AX: 0x1400, UC_X86_REG_BX: FONT_BUF_SEG,
            UC_X86_REG_CX: FONT_BUF_OFF, UC_X86_REG_DX: dx}
    m.invoke(seg, off, regs=regs)
    after = {name: m.uc.reg_read(reg) for name, reg in
             (("AX", UC_X86_REG_AX), ("BX", UC_X86_REG_BX),
              ("CX", UC_X86_REG_CX), ("DX", UC_X86_REG_DX))}
    size = m.word(FONT_BUF_PHYS)
    pattern = bytes(m.uc.mem_read(FONT_BUF_PHYS + 2, 32))
    return size, pattern, after


def _regs_preserved(after, dx):
    want = {"AX": 0x1400, "BX": FONT_BUF_SEG, "CX": FONT_BUF_OFF,
            "DX": dx}
    return ["%s = %04x, want %04x (registers preserved)"
            % (k, after[k], v) for k, v in want.items()
            if after[k] != v]


def case_font_read_ank(banks):
    """AH=14h ANK forms (spec/bios/spec-18-14.md): DH=80h
    returns size 0102h and the image's 8x16 glyph; DH=00h
    returns 0101h and the image's 8x8 glyph (the form's
    genuine byte selection is UNVERIFIED - the case follows
    the project image's dedicated 8x8 set, font.md section
    3).  Expectations are computed from the image, never
    from the implementation."""
    m, err = _font_setup(banks)
    if err:
        return "fail", err
    problems = []
    size, pattern, after = _font_call(m, 0x8041)   # DH=80h, 'A'
    if size != 0x0102:
        problems.append("DH=80h size word %04x, want 0102" % size)
    if pattern[:16] != font_ank(0x41, eight=False):
        problems.append("DH=80h pattern is not the image 8x16 glyph")
    problems += _regs_preserved(after, 0x8041)
    size, pattern, after = _font_call(m, 0x0041)   # DH=00h, 'A'
    if size != 0x0101:
        problems.append("DH=00h size word %04x, want 0101" % size)
    if pattern[:8] != font_ank(0x41, eight=True):
        problems.append("DH=00h pattern is not the image 8x8 glyph")
    if pattern[8] != 0xEE:
        problems.append("DH=00h wrote past its 8 pattern bytes")
    problems += _regs_preserved(after, 0x0041)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "ANK 8x16 and 8x8 forms match the project font image"


def case_font_read_kanji(banks):
    """AH=14h kanji form (spec/bios/spec-18-14.md): DX=467Ch
    (JIS row 46h, cell 7Ch) returns size 0202h and the
    image's 32 pattern bytes transposed from split-half
    storage to row-interleaved order."""
    m, err = _font_setup(banks)
    if err:
        return "fail", err
    problems = []
    size, pattern, after = _font_call(m, 0x467C)
    if size != 0x0202:
        problems.append("size word %04x, want 0202" % size)
    if pattern != font_kanji(0x46, 0x7C):
        problems.append("pattern is not the image glyph in "
                        "row-interleaved order")
    problems += _regs_preserved(after, 0x467C)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "kanji form matches the image glyph, transposed"


def case_font_gaiji(banks):
    """AH=1Ah gaiji definition (spec/bios/spec-18-1a.md): a
    pattern registered for a row-76h code reads back
    verbatim through AH=14h; an unregistered gaiji cell
    reads blank; an AH=1Ah call with a non-gaiji row
    registers nothing (the ROM glyph still reads)."""
    m, err = _font_setup(banks)
    if err:
        return "fail", err
    seg, off = ivt(m, 0x18)
    problems = []
    # Blank until registered.
    size, pattern, _ = _font_call(m, 0x7621)
    if size != 0x0202 or pattern != bytes(32):
        problems.append("unregistered gaiji cell not blank "
                        "(size %04x)" % size)
    # Register a distinctive pattern for row 76h, cell 21h.
    pat = bytes(((i * 7 + 3) & 0xFF) for i in range(32))
    m.uc.mem_write(FONT_BUF_PHYS, b"\x00\x00" + pat)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1A00,
                             UC_X86_REG_BX: FONT_BUF_SEG,
                             UC_X86_REG_CX: FONT_BUF_OFF,
                             UC_X86_REG_DX: 0x7621})
    size, pattern, _ = _font_call(m, 0x7621)
    if pattern != pat:
        problems.append("registered pattern did not read back verbatim")
    # A non-gaiji row registers nothing: row 30h keeps its
    # image glyph.
    m.uc.mem_write(FONT_BUF_PHYS, b"\x00\x00" + bytes([0xA5]) * 32)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x1A00,
                             UC_X86_REG_BX: FONT_BUF_SEG,
                             UC_X86_REG_CX: FONT_BUF_OFF,
                             UC_X86_REG_DX: 0x3021})
    size, pattern, _ = _font_call(m, 0x3021)
    if pattern != font_kanji(0x30, 0x21):
        problems.append("non-gaiji AH=1Ah disturbed the ROM glyph")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "gaiji register/read-back round-trips; other rows gated"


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
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x055A})
    if m.uc.reg_read(UC_X86_REG_BX) >> 8 != 0:
        return "fail", "AH=05h on an empty buffer returned BH=%d" \
            % (m.uc.reg_read(UC_X86_REG_BX) >> 8)
    if m.uc.reg_read(UC_X86_REG_AX) != 0x055A:
        return "fail", "AH=05h on an empty buffer changed AX to %04x, want 055a" \
            % m.uc.reg_read(UC_X86_REG_AX)
    # Empty AH=01h with stale bytes at KB_HEAD must report BH=0 without leaking stale data.
    m.uc.mem_write(0x0502, bytes([0x41, 0x1D]))
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x015A, UC_X86_REG_BX: 0x01AA})
    if m.uc.reg_read(UC_X86_REG_BX) != 0x00AA:
        return "fail", "AH=01h on an empty buffer returned BX=%04x, want 00aa" \
            % m.uc.reg_read(UC_X86_REG_BX)
    if m.uc.reg_read(UC_X86_REG_AX) != 0x015A:
        return "fail", "AH=01h on an empty buffer changed AX to %04x, want 015a" \
            % m.uc.reg_read(UC_X86_REG_AX)
    m.uc.mem_write(0x0502, bytes([0x00, 0x00]))
    for make in (0x1D, 0x2D):          # A, B make codes
        m.kbd_rx += bytes([make])
        s9, o9 = ivt(m, 0x09)
        m.invoke(s9, o9)
    # AH=01h senses the head entry without consuming it.
    head_before = m.word(0x0524)
    count_before = m.byte(0x0528)
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0x015A, UC_X86_REG_BX: 0x00AA})
    if m.uc.reg_read(UC_X86_REG_BX) != 0x01AA:
        return "fail", "AH=01h with queued keys returned BX=%04x, want 01aa" \
            % m.uc.reg_read(UC_X86_REG_BX)
    if m.uc.reg_read(UC_X86_REG_AX) != 0x1D61:
        return "fail", "AH=01h returned AX=%04x, want 1d61" \
            % m.uc.reg_read(UC_X86_REG_AX)
    if m.word(0x0524) != head_before or m.byte(0x0528) != count_before:
        return "fail", "AH=01h consumed or altered the keyboard queue"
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


def _deliver_key(m, code):
    """Feed one device-side make/break code through the
    keyboard ISR (delivery substituted, as in case_kbd_read)."""
    m.kbd_rx += bytes([code])
    seg, off = ivt(m, 0x09)
    m.invoke(seg, off)


def case_kbd_sense(banks):
    """The ISR maintains the key-state group table at
    [052Ah]-[0539h]: a make sets bit (code AND 7) of the byte
    at [052Ah] + (code SHR 3), a break clears it, for every
    code including the keypad codes in groups 8-10
    (minimal-boot section 5).  AH=04h returns the table byte
    for the group in AL."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg18, off18 = ivt(m, 0x18)

    def sense(group):
        m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0x0400 | group})
        return m.uc.reg_read(UC_X86_REG_AX) >> 8

    for i in range(16):
        if m.byte(0x052A + i) != 0:
            return "fail", "group table byte %d is %02x after POST, want 00" \
                % (i, m.byte(0x052A + i))
    _deliver_key(m, 0x4B)          # keypad 2 make: group 9 bit 3
    if m.byte(0x0533) != 0x08:
        return "fail", "[0533h]=%02x with keypad 2 held, want 08" % m.byte(0x0533)
    _deliver_key(m, 0x43)          # keypad 8 make: group 8 bit 3
    if m.byte(0x0532) != 0x08:
        return "fail", "[0532h]=%02x with keypad 8 held, want 08" % m.byte(0x0532)
    if sense(9) != 0x08 or sense(8) != 0x08 or sense(0) != 0x00:
        return "fail", "AH=04h disagrees with the group table"
    _deliver_key(m, 0xCB)          # keypad 2 break
    if m.byte(0x0533) != 0x00:
        return "fail", "[0533h]=%02x after keypad 2 break, want 00" % m.byte(0x0533)
    if m.byte(0x0532) != 0x08:
        return "fail", "keypad 8 bit lost when keypad 2 was released"
    _deliver_key(m, 0x1D)          # A make: group 3 bit 5
    if m.byte(0x052D) != 0x20:
        return "fail", "[052Dh]=%02x with A held, want 20" % m.byte(0x052D)
    _deliver_key(m, 0x9D)          # A break
    if m.byte(0x052D) != 0x00:
        return "fail", "[052Dh]=%02x after A break, want 00" % m.byte(0x052D)
    _deliver_key(m, 0x70)          # SHIFT make: group 14 bit 0
    if m.byte(0x0538) != 0x01:
        return "fail", "[0538h]=%02x with SHIFT held, want 01" % m.byte(0x0538)
    _deliver_key(m, 0xF0)          # SHIFT break
    if m.byte(0x0538) != 0x00:
        return "fail", "[0538h]=%02x after SHIFT break, want 00" % m.byte(0x0538)
    _deliver_key(m, 0xC3)          # keypad 8 break
    if m.byte(0x0532) != 0x00:
        return "fail", "[0532h]=%02x after keypad 8 break, want 00" % m.byte(0x0532)
    return "pass", "make sets and break clears the group-table bit for " \
        "keypad, letter and modifier codes; AH=04h agrees"


def case_kbd_shift(banks):
    """[053Ah] carries the genuine bit map: bit 0 SHIFT,
    bit 1 CAPS, bit 2 KANA, bit 3 GRPH, bit 4 CTRL; a make
    sets its key's bit and the break clears it (minimal-boot
    section 5).  AH=02h returns the byte, and translation
    follows the same bits (SHIFT selects the shifted
    keymap; CTRL+letter yields the control code)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg18, off18 = ivt(m, 0x18)

    def shift_sense():
        m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0x0200})
        return m.uc.reg_read(UC_X86_REG_AX) & 0xFF

    steps = [
        (0x70, 0x01), (0x71, 0x03), (0x72, 0x07), (0x73, 0x0F),
        (0x74, 0x1F), (0xF4, 0x0F), (0xF2, 0x0B), (0xF1, 0x09),
        (0xF3, 0x01), (0xF0, 0x00), (0x7D, 0x01), (0xFD, 0x00),
    ]
    for code, want in steps:
        _deliver_key(m, code)
        got = m.byte(0x053A)
        if got != want:
            return "fail", "[053Ah]=%02x after code %02x, want %02x" \
                % (got, code, want)
        got = shift_sense()
        if got != want:
            return "fail", "AH=02h returned %02x after code %02x, want %02x" \
                % (got, code, want)
    _deliver_key(m, 0x70)          # SHIFT+A must read back 'A'
    _deliver_key(m, 0x1D)
    _deliver_key(m, 0xF0)
    _deliver_key(m, 0x9D)
    m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0x0000})
    al = m.uc.reg_read(UC_X86_REG_AX) & 0xFF
    if al != 0x41:
        return "fail", "SHIFT+A read back AL=%02x, want 41" % al
    _deliver_key(m, 0x74)          # CTRL+A must read back 01h
    _deliver_key(m, 0x1D)
    _deliver_key(m, 0xF4)
    _deliver_key(m, 0x9D)
    m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0x0000})
    al = m.uc.reg_read(UC_X86_REG_AX) & 0xFF
    if al != 0x01:
        return "fail", "CTRL+A read back AL=%02x, want 01" % al
    # PC-98 BIOS function-key translation: plain 62h..6Bh,
    # SHIFT+F1..F10 -> 82h..8Bh (+20h), CTRL+F1..F10 -> 92h..9Bh (+30h).
    for label, mods, make, want in (
        ("F8", (), 0x69, 0x6900),
        ("SHIFT+F1", (0x70,), 0x62, 0x8200),
        ("SHIFT+F8", (0x70,), 0x69, 0x8900),
        ("SHIFT+F10", (0x70,), 0x6B, 0x8B00),
        ("CTRL+F1", (0x74,), 0x62, 0x9200),
        ("CTRL+F8", (0x74,), 0x69, 0x9900),
        ("CTRL+F10", (0x74,), 0x6B, 0x9B00),
    ):
        for mod in mods:
            _deliver_key(m, mod)
        _deliver_key(m, make)
        _deliver_key(m, make | 0x80)
        for mod in reversed(mods):
            _deliver_key(m, mod | 0x80)
        m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0x0000})
        ax = m.uc.reg_read(UC_X86_REG_AX) & 0xFFFF
        if ax != want:
            return "fail", "%s read back AX=%04x, want %04x" % (label, ax, want)
    return "pass", "[053Ah] tracks SHIFT/GRPH/KANA/CAPS/CTRL on the " \
        "genuine bit map and translation follows it (incl. SHIFT/CTRL+F1..F10)"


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
    if blk[0x1E] != 1:
        problems.append("N=3 IPL missing second half at offset 1022")
    if (st["SS"], st["SP"]) != (0x0030, 0x00DE):
        problems.append("SS:SP=%04x:%04x want 0030:00de"
                        % (st["SS"], st["SP"]))
    desc = "CS=%04x DS=%04x [0584]=%02x" % (st["CS"], st["DS"], blk[0x1C])
    if problems:
        return "fail", "; ".join(problems) + " | " + desc
    return "pass", "IPL hand-off matches the measured contract: " + desc



# ---------------------------------------------------------------- census pairs
# Core-layer forms of the census pair units (spec/bios/INDEX.md).
# The fork-qtest C files in tests/test-*.c assert the same
# contracts against the fork's bundled BIOS at its baseline; the
# cases below assert them against this repository's banks on the
# bare core.  Assertions encode the spec sheets only; values a
# sheet marks UNVERIFIED are recorded, never asserted.


def _census_machine(banks):
    err = need_banks(banks)
    if err:
        return None, err
    m = Machine(banks, media=None)
    run_post(m)
    del m.port_log[:]
    return m, None


def _call_int(m, vector, regs):
    """Invoke the IVT handler for vector with the given entry
    registers; return the exit register set by name."""
    seg, off = ivt(m, vector)
    m.invoke(seg, off, regs=regs)
    return {name: m.uc.reg_read(reg) for reg, name in _GFX_REGS}


def _port_outs(m):
    return [(e[1], e[2]) for e in m.port_log if e[0] == "out"]


def case_kcg_mode(banks):
    """INT 18h AH=1Bh (spec/bios/spec-18-1b.md): AL=0 clears
    CRT_MODE (0053Ch) bit 3 and writes 0Ah to the KCG mode port
    68h; AL=1 sets the bit and writes 0Bh; any other AL changes
    nothing; AX is preserved throughout."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []
    m.uc.mem_write(0x53C, bytes([m.byte(0x53C) | 0x08]))
    del m.port_log[:]
    out = _call_int(m, 0x18, {UC_X86_REG_AX: 0x1B00})
    if m.byte(0x53C) & 0x08:
        problems.append("AL=0: CRT_MODE bit 3 still set")
    if (0x68, 0x0A) not in _gfx_outs(m, {0x68}):
        problems.append("AL=0: port 68h never received 0Ah")
    if out["AX"] != 0x1B00:
        problems.append("AL=0: AX=%04x, want preserved 1b00" % out["AX"])
    m.uc.mem_write(0x53C, bytes([m.byte(0x53C) & 0xF7]))
    del m.port_log[:]
    out = _call_int(m, 0x18, {UC_X86_REG_AX: 0x1B01})
    if not (m.byte(0x53C) & 0x08):
        problems.append("AL=1: CRT_MODE bit 3 not set")
    if (0x68, 0x0B) not in _gfx_outs(m, {0x68}):
        problems.append("AL=1: port 68h never received 0Bh")
    if out["AX"] != 0x1B01:
        problems.append("AL=1: AX=%04x, want preserved 1b01" % out["AX"])
    before = m.byte(0x53C)
    del m.port_log[:]
    _call_int(m, 0x18, {UC_X86_REG_AX: 0x1B02})
    if m.byte(0x53C) != before or _gfx_outs(m, {0x68}):
        problems.append("AL=2: state changed (must be a no-action value)")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AL=0/1 switch CRT_MODE bit 3 and port 68h; AL=2 inert; AX preserved"


def case_buzzer(banks):
    """INT 18h AH=17h/18h (spec/bios/spec-18-17.md,
    spec-18-18.md): AH=17h writes the fixed BSR value 06h to
    the system-PPI control port 37h (port C bit 3 cleared, the
    active-low buzzer gate opens); AH=18h writes 07h (bit set,
    gate closes).  AL is ignored and all registers are
    preserved."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []
    out = _call_int(m, 0x18, {UC_X86_REG_AX: 0x175A})
    if (0x37, 0x06) not in _gfx_outs(m, {0x37}):
        problems.append("AH=17h: port 37h never received 06h")
    if out["AX"] != 0x175A:
        problems.append("AH=17h: AX=%04x, want preserved 175a" % out["AX"])
    del m.port_log[:]
    out = _call_int(m, 0x18, {UC_X86_REG_AX: 0x185A})
    if (0x37, 0x07) not in _gfx_outs(m, {0x37}):
        problems.append("AH=18h: port 37h never received 07h")
    if out["AX"] != 0x185A:
        problems.append("AH=18h: AX=%04x, want preserved 185a" % out["AX"])
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=17h/18h write BSR 06h/07h to port 37h; registers preserved"


def case_disp_area_mult(banks):
    """INT 18h AH=0Fh (spec/bios/spec-18-0f.md): the call
    publishes its parameters into the work area before
    processing the table: 0053Eh <- CX (table offset),
    00540h <- BX (table segment), 00547h <- DH (partition
    number), 0053Dh <- DL (entry count).  The carry convention
    is UNVERIFIED and is not asserted."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x53D, b"\xee")
    m.uc.mem_write(0x547, b"\xee")
    m.uc.mem_write(0x53E, struct.pack("<H", 0x1111))
    m.uc.mem_write(0x540, struct.pack("<H", 0x2222))
    table = struct.pack("<HHHH", 0x0000, 25, 0x0640, 25)
    m.uc.mem_write(0x2000 * 16 + 0x0100, table)
    _call_int(m, 0x18, {UC_X86_REG_AX: 0x0F00,
                        UC_X86_REG_BX: 0x2000,
                        UC_X86_REG_CX: 0x0100,
                        UC_X86_REG_DX: (2 << 8) | 3,
                        UC_X86_REG_DS: 0x0000,
                        UC_X86_REG_ES: 0x0000})
    problems = []
    if m.word(0x53E) != 0x0100:
        problems.append("[053e]=%04x want 0100 (CX)" % m.word(0x53E))
    if m.word(0x540) != 0x2000:
        problems.append("[0540]=%04x want 2000 (BX)" % m.word(0x540))
    if m.byte(0x547) != 2:
        problems.append("[0547]=%02x want 02 (DH)" % m.byte(0x547))
    if m.byte(0x53D) != 3:
        problems.append("[053d]=%02x want 03 (DL)" % m.byte(0x53D))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=0Fh published CX/BX/DH/DL to 0053Eh/00540h/00547h/0053Dh"


def case_rs232c_set(banks):
    """INT 19h vector set (spec/bios/spec-19-00.md ..
    spec-19-06.md): with the channel closed (the 00556h
    open-channel far pointer is zero after POST), AH=02h..06h
    return AH=01h at once, and AH=07h -- outside the provided
    set -- returns AH=00h at once.  The AH=00h/01h returns are
    recorded, not asserted: the shared routine's exact return
    values are UNVERIFIED in the sheets."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    if m.word(0x0556) != 0 or m.word(0x0558) != 0:
        return "fail", "channel not closed after POST ([0556]=%04x:%04x)" \
            % (m.word(0x0558), m.word(0x0556))
    got = {}
    for ah in (0x07, 0x02, 0x03, 0x04, 0x05, 0x06, 0x00, 0x01):
        out = _call_int(m, 0x19, {UC_X86_REG_AX: ah << 8})
        got[ah] = out["AX"] >> 8
    problems = []
    if got[0x07] != 0x00:
        problems.append("AH=07h returned AH=%02x, want 00" % got[0x07])
    for ah in (0x02, 0x03, 0x04, 0x05, 0x06):
        if got[ah] != 0x01:
            problems.append("AH=%02xh returned AH=%02x, want 01 "
                            "(channel closed)" % (ah, got[ah]))
    detail = "recorded (UNVERIFIED, not asserted): AH=00h -> %02x, AH=01h -> %02x" \
        % (got[0x00], got[0x01])
    if problems:
        return "fail", "; ".join(problems) + " | " + detail
    return "pass", "closed-channel gated set returns AH=01h; AH=07h returns 00h | " + detail


def case_rs232c_receive(banks):
    """Project INT 19h AH=04h waits for RxRDY and returns the byte in AL."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    m.com_rx.extend(b"R")
    opened = _call_int(m, 0x19, {UC_X86_REG_AX: 0x0000})
    if (opened["AX"] >> 8) != 0 or m.word(0x0556) != 1:
        return "fail", "COM1 open assignment failed before receive probe"
    received = _call_int(m, 0x19, {UC_X86_REG_AX: 0x0400})["AX"]
    if received != ord("R"):
        return "fail", "AH=04h returned AX=%04x, want 0052h" % received
    if m.com_rx:
        return "fail", "AH=04h left the received byte queued"
    return "pass", "AH=04h returns the queued COM1 byte in AL"


def case_mouse_8255(banks):
    """PC-98 bus mouse: uPD8255 PPI at 7FD9h-7FDFh (NP21W io/mouseif.c,
    UNDOCUMENTED 9801 notes).  Port A returns the active-low button
    lines plus one movement nibble, port B reads 40h, port C selects
    the nibble (SXY/SHL), latches on a 0->1 of bit 7 and gates the
    IRQ with bit 4 (0 = enabled)."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    if not hasattr(m, "mouse_move"):
        return "fail", "C core is required for the bus-mouse ports"
    problems = []

    def chk(port, got, want, what):
        if got != want:
            problems.append("%s: port %03Xh=%02Xh, want %02Xh"
                            % (what, port, got, want))

    chk(0x7FD9, m.port_in(0x7FD9), 0xEF, "reset port A (buttons released)")
    chk(0x7FDB, m.port_in(0x7FDB), 0x40, "reset port B")
    chk(0x7FDD, m.port_in(0x7FDD), 0xF8, "reset port C (DIP bits)")

    m.port_out(0x7FDF, 0x93)      # mode: A in, B in, C hi out / lo in
    chk(0x7FDD, m.port_in(0x7FDD), 0x08, "port C after mode 93h")

    m.mouse_move(5, 0x23)
    chk(0x7FD9, m.port_in(0x7FD9), 0xE5, "X low nibble")
    m.port_out(0x7FDD, 0x20)      # SXY=0 SHL=1: X high
    chk(0x7FD9, m.port_in(0x7FD9), 0xE0, "X high nibble")
    m.port_out(0x7FDD, 0x40)      # SXY=1 SHL=0: Y low
    chk(0x7FD9, m.port_in(0x7FD9), 0xE3, "Y low nibble")
    m.port_out(0x7FDD, 0x60)      # SXY=1 SHL=1: Y high
    chk(0x7FD9, m.port_in(0x7FD9), 0xE2, "Y high nibble")

    m.port_out(0x7FDD, 0x80)      # HC 0->1: latch and clear counters
    chk(0x7FD9, m.port_in(0x7FD9), 0xE5, "latched X low")
    m.mouse_move(0x25, 0)
    chk(0x7FD9, m.port_in(0x7FD9), 0xE5, "latched X low survives new motion")
    m.port_out(0x7FDD, 0x00)      # HC 0: live counters again
    chk(0x7FD9, m.port_in(0x7FD9), 0xE5, "live X low after unlatch")
    m.port_out(0x7FDD, 0x20)
    chk(0x7FD9, m.port_in(0x7FD9), 0xE2, "live X high after unlatch")

    m.port_out(0x7FDD, 0x00)
    m.mouse_move(0, 0, 1)         # left pressed (active low)
    chk(0x7FD9, m.port_in(0x7FD9), 0x65, "left button line")
    m.mouse_move(0, 0, 0)
    chk(0x7FD9, m.port_in(0x7FD9), 0xE5, "button released")
    chk(0x7FDD, m.port_in(0x7FDD), 0x08, "port C gate/status")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "8255 port A/B/C nibble, latch, button and DIP semantics"


def case_mouse_irq(banks):
    """The bus mouse raises IRQ13 (C-bus INT6) through the slave PIC
    on vector 15h at 120Hz by default.  Install a counting handler
    on INT 15h, open the slave IRQ5 and the IR7 cascade, and check
    that events reach the guest only while port C bit 4 is clear."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, timer_irq=True)
    run_post(m)
    del m.port_log[:]
    if not hasattr(m, "mouse_move"):
        return "fail", "C core is required for the bus-mouse ports"
    stub = bytes([
        0x50,                   # push ax
        0x2E, 0xFF, 0x06, 0xF0, 0x04,  # inc word cs:[04F0h]
        0xB0, 0x20, 0xE6, 0x08, # out 08h, 20h (slave EOI)
        0xB0, 0x20, 0xE6, 0x00, # out 00h, 20h (master EOI)
        0x58,                   # pop ax
        0xCF,                   # iret
    ])
    m.uc.mem_write(0x4000, stub)
    m.uc.mem_write(0x4000 + 0x20, bytes([0xFB, 0xEB, 0xFE]))   # sti; jmp $
    m.uc.mem_write(0x15 * 4, bytes([0x00, 0x00, 0x00, 0x04]))
    m.uc.mem_write(0x44F0, bytes([0, 0]))
    m.uc.reg_write(UC_X86_REG_SS, 0x0500)
    m.uc.reg_write(UC_X86_REG_SP, 0xFFF0)
    m.uc.reg_write(UC_X86_REG_EFLAGS, 0x202)
    m.port_out(0x02, 0x7F)        # master OCW1: only IR7 cascade open
    m.port_out(0x0A, 0xDF)        # slave OCW1: IR5 open
    m.port_out(0x7FDF, 0x93)      # port C = 0: IRQ gate enabled
    m.run(0x0400, 0x0020, budget=2_000_000)
    seen = m.word(0x44F0)
    if seen == 0:
        return "fail", "no INT 15h while the gate was enabled"
    # Budget cutoff may leave the stub mid-ISR before its EOI writes.
    m.port_out(0x08, 0x20)
    m.port_out(0x00, 0x20)
    m.port_out(0x7FDD, 0x10)      # gate off
    m.uc.mem_write(0x44F0, bytes([0, 0]))
    m.uc.reg_write(UC_X86_REG_EFLAGS, 0x202)
    m.run(0x0400, 0x0020, budget=2_000_000)
    if m.word(0x44F0) != 0:
        return "fail", "INT 15h taken with the interrupt gate closed"
    m.port_out(0x7FDD, 0x00)      # gate on again
    m.uc.reg_write(UC_X86_REG_EFLAGS, 0x202)
    m.run(0x0400, 0x0020, budget=2_000_000)
    if m.word(0x44F0) == 0:
        return "fail", "INT 15h stopped after re-opening the gate"
    return "pass", "IRQ13 reaches INT 15h at the 120Hz default; " \
        "port C bit 4 gates it"


_FD_SNAP = None


def _get_fd_snap(banks):
    global _FD_SNAP
    if _FD_SNAP is None and banks is not None and Machine is CMachine:
        m0 = Machine(banks, media=None)
        if run_post(m0) != "basic":
            raise RuntimeError("FDD fixture POST did not reach BASIC handover")
        _FD_SNAP = m0.capture_snapshot()
    return _FD_SNAP


def _fd_machine(banks):
    err = need_banks(banks)
    if err:
        return None, err
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=None)
    snap = _get_fd_snap(banks)
    if snap is not None:
        m.restore_snapshot(snap)
    else:
        if run_post(m) != "basic":
            return None, "FDD fixture POST did not reach BASIC handover"
    # Insert the test disk only after POST: its data is not an IPL.
    m.fdc.media = media
    return m, None


def case_ide_post_present(banks):
    """IDE recognition (spec/bios/spec-1b-ide.md): with the IDE
    option ROM mapped, a ready primary master completes IDENTIFY
    DEVICE through the ROM's initialise, sets DISK_EQUIP bit 8,
    preserves the floppy byte, and the classes name D800h."""
    err = need_banks(banks)
    if err:
        return "fail", err
    baseline = Machine(banks, media=None, ide_present=False, ide_rom=load_ide_rom())
    run_post(baseline)
    m = Machine(banks, media=None, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    equip = m.word(0x055C)
    problems = []
    if not (equip & 0x0100):
        problems.append("DISK_EQUIP=%04x lacks primary-master bit 8" % equip)
    if (equip & 0x00FF) != (baseline.word(0x055C) & 0x00FF):
        problems.append("FDD equipment byte changed from %02x to %02x" %
                        (baseline.word(0x055C) & 0xFF, equip & 0xFF))
    for class_ in (0, 8):
        if m.word(0x04B0 + 2 * class_) != 0xD800:
            problems.append("class %x segment=%04x, want d800" %
                            (class_, m.word(0x04B0 + 2 * class_)))
    if m.ide.commands != [0xEC, 0x20] or m.ide.identify_words_read != 256:
        problems.append("commands=%r words=%d, want [ec, 20]/256" %
                        (m.ide.commands, m.ide.identify_words_read))
    if any(event[0] == "out" and event[1] == 0x640
           for event in m.port_log):
        problems.append("IDE data port received a write")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "primary-master IDENTIFY completed; fixed disk published without writes"


def _ide_service_call(m, ah, al=0, bx=0x1357, cx=0x2468, dx=0x369A,
                      bp=0, es=0x3000):
    out = _call_int(m, 0x1B, {UC_X86_REG_AX: (ah << 8) | al,
                              UC_X86_REG_BX: bx,
                              UC_X86_REG_CX: cx,
                              UC_X86_REG_DX: dx,
                              UC_X86_REG_BP: bp,
                              UC_X86_REG_DS: 0x1234,
                              UC_X86_REG_ES: es})
    cf = m.uc.reg_read(UC_X86_REG_EFLAGS) & 1
    return out, cf


def case_ide_sense(banks):
    """NP21W IDE class 00h/80h: INITIALIZE, SENSE and errors
    (spec/bios/spec-1b-ide.md, Initial fixed-disk class query contract)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    problems = []
    for class_ in (0, 8):
        if m.word(0x04B0 + 2 * class_) != 0xD800:
            problems.append("class %x not registered" % class_)

    out, cf = _ide_service_call(m, 0x03, al=0x00)
    if (out["AX"], cf) != (0x0000, 0):
        problems.append("INITIALIZE class 0: AX=%04x CF=%d, want 0000/0"
                        % (out["AX"], cf))
    for al in (0x00, 0x80):
        out, cf = _ide_service_call(m, 0x04, al=al)
        if (out["AX"] >> 8, cf) != (0x0F, 0):
            problems.append("SENSE AL=%02x: AH=%02x CF=%d, want 0f/0"
                            % (al, out["AX"] >> 8, cf))
        for reg, want in (("BX", 0x1357), ("CX", 0x2468),
                          ("DX", 0x369A), ("DS", 0x1234),
                          ("ES", 0x3000)):
            if out[reg] != want:
                problems.append("SENSE AL=%02x changed %s=%04x, want %04x"
                                % (al, reg, out[reg], want))
    out, cf = _ide_service_call(m, 0x04, al=0x01)
    if (out["AX"] >> 8, cf) != (0x60, 1):
        problems.append("unavailable unit: AH=%02x CF=%d, want 60/1"
                        % (out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x08, al=0x00)
    if (out["AX"] >> 8, cf) != (0x40, 1):
        problems.append("unsupported command: AH=%02x CF=%d, want 40/1"
                        % (out["AX"] >> 8, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "INITIALIZE/SENSE, class aliases, register preservation and errors conform"


def case_ide_extended_sense(banks):
    """Extended SENSE reports primary-master geometry from IDENTIFY
    (spec/bios/spec-1b-ide.md)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, ide_present=True, ide_rom=load_ide_rom())
    m.ide.words[1] = 1505
    m.ide.words[3] = 8
    m.ide.words[6] = 17
    run_post(m)
    out, cf = _ide_service_call(m, 0x84, al=0x00)
    got = (out["AX"] >> 8, out["BX"], out["CX"],
           (out["DX"] >> 8) & 0xFF, out["DX"] & 0xFF, cf)
    want = (0x0F, 512, 1505, 8, 17, 0)
    if got != want:
        return "fail", "extended SENSE=%r, want %r" % (got, want)
    if m.ide.identify_words_read != 512:
        return "fail", "IDENTIFY words read=%d over POST+SENSE, want 512" \
            % m.ide.identify_words_read
    return "pass", "extended SENSE returns the mounted target CHS geometry and 512-byte sectors"


def case_ide_post_absent(banks):
    """No IDE ROM mapped and no disk: POST registers no IDE
    classes and publishes no fixed-disk state (the pre-ROM POST
    behaviour when the D8000h window is empty)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, ide_present=False)
    run_post(m)
    equip = m.word(0x055C)
    if equip & 0x0100:
        return "fail", "DISK_EQUIP=%04x advertises absent IDE disk" % equip
    for class_ in (0, 8):
        if m.word(0x04B0 + 2 * class_):
            return "fail", "class %x unexpectedly registered" % class_
    return "pass", "absent primary master is not published"


def case_ide_lba_read(banks):
    """AH=06h reads consecutive 512-byte sectors from DL:CX LBA into ES:BP."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    first = bytes((i * 7) & 0xFF for i in range(512))
    second = bytes((255 - i) & 0xFF for i in range(512))
    m.ide.sectors[0x1234] = first
    m.ide.sectors[0x1235] = second
    run_post(m)
    out, cf = _ide_service_call(m, 0x06, al=0x00, bx=1024,
                                cx=0x1234, dx=0, bp=0x0100)
    got = bytes(m.uc.mem_read(0x30000 + 0x0100, 1024))
    if (out["AX"] >> 8, cf) != (0, 0):
        return "fail", "LBA READ returned AH=%02x CF=%d" % (out["AX"] >> 8, cf)
    if got != first + second:
        return "fail", "LBA READ buffer differs from the two requested sectors"
    if (out["BX"], out["CX"], out["DX"], out["BP"], out["ES"]) != \
            (1024, 0x1234, 0, 0x0100, 0x3000):
        return "fail", "LBA READ changed caller registers"
    return "pass", "two consecutive LBA sectors copied to ES:BP"


def case_ide_unit1(banks):
    """Primary IDE slave (ATA unit 1): POST publishes DISK_EQUIP bit 9
    and the 05E6h cache, SENSE/extended SENSE address unit 1, and
    class 00h/80h READ use the slave while unit 0 stays on the master."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    slave = m.ide.attach_slave()
    slave.words[1] = 100
    slave.words[3] = 4
    slave.words[6] = 17
    master_data = bytes((i * 7) & 0xFF for i in range(512))
    slave_data = bytes((0xA5 - i) & 0xFF for i in range(512))
    m.ide.sectors[0] = master_data
    slave.sectors[0] = slave_data
    run_post(m)
    problems = []
    equip = m.word(0x055C)
    if not (equip & 0x0100):
        problems.append("DISK_EQUIP lacks master bit 8")
    if not (equip & 0x0200):
        problems.append("DISK_EQUIP lacks slave bit 9")
    if (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)) != (100, 4, 17):
        problems.append("unit-1 cache=%04x/%04x/%04x, want 100/4/17" %
                        (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)))
    for al in (0x01, 0x81):
        out, cf = _ide_service_call(m, 0x04, al=al)
        if (out["AX"] >> 8, cf) != (0x0F, 0):
            problems.append("SENSE AL=%02x: AH=%02x CF=%d, want 0f/0"
                            % (al, out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x84, al=0x81)
    got = (out["AX"] >> 8, out["BX"], out["CX"],
           (out["DX"] >> 8) & 0xFF, out["DX"] & 0xFF, cf)
    if got != (0x0F, 512, 100, 4, 17, 0):
        problems.append("extended SENSE unit 1=%r" % (got,))
    out, cf = _ide_service_call(m, 0x06, al=0x01, bx=512,
                                cx=0, dx=0, bp=0x0200)
    got = bytes(m.uc.mem_read(0x30000 + 0x0200, 512))
    if (out["AX"] >> 8, cf) != (0, 0) or got != slave_data:
        problems.append("unit-1 READ AH=%02x CF=%d data-match=%s"
                        % (out["AX"] >> 8, cf, got == slave_data))
    out, cf = _ide_service_call(m, 0x06, al=0x00, bx=512,
                                cx=0, dx=0, bp=0x0400)
    got = bytes(m.uc.mem_read(0x30000 + 0x0400, 512))
    if (out["AX"] >> 8, cf) != (0, 0) or got != master_data:
        problems.append("unit-0 READ after slave access failed")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "primary slave published; SENSE/READ address unit 1 while unit 0 stays on the master"


def case_ide_unit1_write(banks):
    """Unit-1 WRITE (class 00h LBA and class 80h CHS) lands on the
    slave only and reads back through the same forms; the master's
    sectors are untouched (spec/bios/spec-1b-ide.md, unit
    selection)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    slave = m.ide.attach_slave()
    slave.words[1] = 100
    slave.words[3] = 4
    slave.words[6] = 17
    guard = bytes([0x3C]) * 512
    m.ide.sectors[5] = guard
    slave.sectors[5] = guard
    slave.sectors[6] = guard
    run_post(m)
    problems = []
    payload = bytes((i ^ 0x5A) & 0xFF for i in range(512))
    m.uc.mem_write(0x30000 + 0x0200, payload)
    out, cf = _ide_service_call(m, 0x05, al=0x01, bx=512,
                                cx=5, dx=0, bp=0x0200)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("unit-1 WRITE AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if slave.sectors.get(5) != payload:
        problems.append("unit-1 WRITE did not land on the slave")
    if m.ide.sectors.get(5) != guard or slave.sectors.get(6) != guard:
        problems.append("unit-1 WRITE touched the master or a neighbour")
    out, cf = _ide_service_call(m, 0x06, al=0x01, bx=512,
                                cx=5, dx=0, bp=0x0600)
    got = bytes(m.uc.mem_read(0x30000 + 0x0600, 512))
    if (out["AX"] >> 8, cf) != (0, 0) or got != payload:
        problems.append("unit-1 READ back AH=%02x CF=%d match=%s"
                        % (out["AX"] >> 8, cf, got == payload))
    # Class 80h CHS form: cylinder 0, head 1, sector 0 is LBA 17
    # under the slave geometry (4 heads, 17 sectors/track).
    payload2 = bytes((i ^ 0xC3) & 0xFF for i in range(512))
    m.uc.mem_write(0x30000 + 0x0800, payload2)
    out, cf = _ide_service_call(m, 0x05, al=0x81, bx=512,
                                cx=0, dx=0x0100, bp=0x0800)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("unit-1 CHS WRITE AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if slave.sectors.get(17) != payload2:
        problems.append("unit-1 CHS WRITE did not land at LBA 17")
    out, cf = _ide_service_call(m, 0x06, al=0x81, bx=512,
                                cx=0, dx=0x0100, bp=0x0A00)
    got = bytes(m.uc.mem_read(0x30000 + 0x0A00, 512))
    if (out["AX"] >> 8, cf) != (0, 0) or got != payload2:
        problems.append("unit-1 CHS READ back AH=%02x CF=%d match=%s"
                        % (out["AX"] >> 8, cf, got == payload2))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "unit-1 WRITE/READ round-trip in LBA and CHS forms; master untouched"


def case_ide_unit1_absent(banks):
    """Master present, slave absent: POST publishes only bit 8 and
    a zero unit-1 cache, every unit-1 service returns AH=60h/CF=1,
    and unit 0 keeps working (spec/bios/spec-1b-ide.md, Initial
    fixed-disk class query contract)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    problems = []
    equip = m.word(0x055C)
    if not (equip & 0x0100):
        problems.append("DISK_EQUIP lacks master bit 8")
    if equip & 0x0200:
        problems.append("DISK_EQUIP=%04x advertises an absent slave" % equip)
    if (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)) != (0, 0, 0):
        problems.append("unit-1 cache=%04x/%04x/%04x, want zeros"
                        % (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)))
    if (m.word(0x05F0), m.word(0x05F2), m.word(0x05F4)) != (1505, 8, 17):
        problems.append("unit-0 cache changed: %04x/%04x/%04x"
                        % (m.word(0x05F0), m.word(0x05F2), m.word(0x05F4)))
    for ah, al in ((0x04, 0x01), (0x84, 0x81), (0x06, 0x01), (0x05, 0x01)):
        out, cf = _ide_service_call(m, ah, al=al, bx=512, cx=0, dx=0,
                                    bp=0x0200)
        if (out["AX"] >> 8, cf) != (0x60, 1):
            problems.append("AH=%02x AL=%02x on absent slave: "
                            "AH=%02x CF=%d, want 60/1"
                            % (ah, al, out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x04, al=0x00)
    if (out["AX"] >> 8, cf) != (0x0F, 0):
        problems.append("unit-0 SENSE after slave probes: AH=%02x CF=%d"
                        % (out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x84, al=0x80)
    got = (out["AX"] >> 8, out["BX"], out["CX"],
           (out["DX"] >> 8) & 0xFF, out["DX"] & 0xFF, cf)
    if got != (0x0F, 512, 1505, 8, 17, 0):
        problems.append("unit-0 extended SENSE=%r" % (got,))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "absent slave is unpublished and answers 60h; unit 0 unaffected"


def case_ide_unit1_only(banks):
    """Slave present, master absent: POST publishes only bit 9 and
    the unit-1 cache; unit 1 serves SENSE/extended SENSE/READ and
    unit 0 reports unavailable."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=False, ide_rom=load_ide_rom())
    slave = m.ide.attach_slave()
    slave.words[1] = 100
    slave.words[3] = 4
    slave.words[6] = 17
    slave_data = bytes((0xA5 - i) & 0xFF for i in range(512))
    slave.sectors[0] = slave_data
    run_post(m)
    problems = []
    equip = m.word(0x055C)
    if equip & 0x0100:
        problems.append("DISK_EQUIP=%04x advertises an absent master" % equip)
    if not (equip & 0x0200):
        problems.append("DISK_EQUIP lacks slave bit 9")
    if (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)) != (100, 4, 17):
        problems.append("unit-1 cache=%04x/%04x/%04x, want 100/4/17"
                        % (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)))
    if (m.word(0x05F0), m.word(0x05F2), m.word(0x05F4)) != (0, 0, 0):
        problems.append("unit-0 cache not zero for absent master")
    out, cf = _ide_service_call(m, 0x04, al=0x01)
    if (out["AX"] >> 8, cf) != (0x0F, 0):
        problems.append("SENSE unit 1: AH=%02x CF=%d, want 0f/0"
                        % (out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x04, al=0x00)
    if (out["AX"] >> 8, cf) != (0x60, 1):
        problems.append("SENSE unit 0 (absent): AH=%02x CF=%d, want 60/1"
                        % (out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x84, al=0x81)
    got = (out["AX"] >> 8, out["BX"], out["CX"],
           (out["DX"] >> 8) & 0xFF, out["DX"] & 0xFF, cf)
    if got != (0x0F, 512, 100, 4, 17, 0):
        problems.append("extended SENSE unit 1=%r" % (got,))
    out, cf = _ide_service_call(m, 0x06, al=0x01, bx=512,
                                cx=0, dx=0, bp=0x0200)
    got = bytes(m.uc.mem_read(0x30000 + 0x0200, 512))
    if (out["AX"] >> 8, cf) != (0, 0) or got != slave_data:
        problems.append("unit-1 READ AH=%02x CF=%d match=%s"
                        % (out["AX"] >> 8, cf, got == slave_data))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "slave-only machine publishes and serves unit 1; unit 0 unavailable"


def case_ide_unit1_initialize(banks):
    """INITIALIZE re-probes both units: a slave attached after POST
    is published by AH=03h (bit 9, 05E6h cache) and then answers
    SENSE as unit 1."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    problems = []
    if m.word(0x055C) & 0x0200:
        problems.append("bit 9 set before the slave was attached")
    slave = m.ide.attach_slave()
    slave.words[1] = 100
    slave.words[3] = 4
    slave.words[6] = 17
    out, cf = _ide_service_call(m, 0x03, al=0x00)
    if (out["AX"], cf) != (0x0000, 0):
        problems.append("INITIALIZE: AX=%04x CF=%d, want 0000/0"
                        % (out["AX"], cf))
    equip = m.word(0x055C)
    if not (equip & 0x0100) or not (equip & 0x0200):
        problems.append("DISK_EQUIP=%04x after INITIALIZE, want bits 8+9"
                        % equip)
    if (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)) != (100, 4, 17):
        problems.append("unit-1 cache=%04x/%04x/%04x after INITIALIZE, "
                        "want 100/4/17"
                        % (m.word(0x05E6), m.word(0x05E8), m.word(0x05EA)))
    out, cf = _ide_service_call(m, 0x04, al=0x01)
    if (out["AX"] >> 8, cf) != (0x0F, 0):
        problems.append("SENSE unit 1 after INITIALIZE: AH=%02x CF=%d"
                        % (out["AX"] >> 8, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "INITIALIZE publishes a hot-attached slave as unit 1"


def case_ide_chs_read(banks):
    """CHS multi-sector READ crosses the final head/track boundary."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    # CHS 0/7/16 maps to LBA 135; the next sector is CHS 1/0/0.
    first = bytes([0x5A]) * 512
    second = bytes([0xC3]) * 512
    m.ide.sectors[135] = first
    m.ide.sectors[136] = second
    run_post(m)
    out, cf = _ide_service_call(m, 0x06, al=0x80, bx=1024,
                                cx=0, dx=0x0710, bp=0x0200)
    got = bytes(m.uc.mem_read(0x30000 + 0x0200, 1024))
    if (out["AX"] >> 8, cf, got) != (0, 0, first + second):
        return "fail", "CHS READ status=%02x/%d or returned data mismatch" \
            % (out["AX"] >> 8, cf)
    return "pass", "CHS READ advanced from cylinder 0/head 7 to cylinder 1/head 0"


def case_ide_write_and_errors(banks):
    """WRITE changes only requested mock sectors; bad length/range fail."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    original = bytes([0xCC]) * 512
    m.ide.sectors[9] = original
    m.ide.sectors[10] = original
    m.ide.sectors[11] = original
    payload1 = bytes((i ^ 0xA5) & 0xFF for i in range(512))
    payload2 = bytes((i ^ 0x3C) & 0xFF for i in range(512))
    m.uc.mem_write(0x30000 + 0x0300, payload1 + payload2)
    out, cf = _ide_service_call(m, 0x05, al=0, bx=1024, cx=9,
                                dx=0, bp=0x0300)
    if (out["AX"] >> 8, cf) != (0, 0):
        return "fail", "WRITE returned AH=%02x CF=%d" % (out["AX"] >> 8, cf)
    if (m.ide.sectors.get(9) != payload1 or
            m.ide.sectors.get(10) != payload2 or
            m.ide.sectors.get(11) != original):
        return "fail", "multi-sector WRITE data mismatch or neighbor modified"
    before = dict(m.ide.sectors)
    out, cf = _ide_service_call(m, 0x05, al=0, bx=513, cx=9,
                                dx=0, bp=0x0300)
    if (out["AX"] >> 8, cf) != (0x20, 1) or m.ide.sectors != before:
        return "fail", "invalid length result=%02x/%d or modified sectors" \
            % (out["AX"] >> 8, cf)
    out, cf = _ide_service_call(m, 0x06, al=0, bx=512, cx=0xFFFF,
                                dx=0x00FF, bp=0x0400)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        return "fail", "out-of-range LBA result=%02x/%d, want d0/1" \
            % (out["AX"] >> 8, cf)
    out, cf = _ide_service_call(m, 0x06, al=0x80, bx=512,
                                cx=1505, dx=0, bp=0x0400)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        return "fail", "out-of-range CHS result=%02x/%d, want d0/1" \
            % (out["AX"] >> 8, cf)
    return "pass", "WRITE is limited to the target sector; invalid length and LBA rejected"


def case_ide_ata_errors(banks):
    """ATA ERR and a stuck BSY status return bounded D0 failures."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    original = bytes([0xC7]) * 512
    m.ide.sectors[12] = original
    m.ide.fail_data_command = True
    out, cf = _ide_service_call(m, 0x06, al=0, bx=512, cx=12,
                                dx=0, bp=0x0500)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        return "fail", "ATA ERR returned AH=%02x CF=%d, want d0/1" \
            % (out["AX"] >> 8, cf)
    m.ide.fail_data_command = False
    m.ide.busy_data_command = True
    out, cf = _ide_service_call(m, 0x05, al=0, bx=512, cx=12,
                                dx=0, bp=0x0600)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        return "fail", "stuck BSY returned AH=%02x CF=%d, want d0/1" \
            % (out["AX"] >> 8, cf)
    if m.ide.sectors[12] != original:
        return "fail", "failed WRITE changed mock media"
    return "pass", "ATA ERR and stuck BSY fail with AH=D0h without media writes"


def case_ide_format(banks):
    """Fixed-disk FORMAT, LBA form (spec/bios/spec-1b-ide.md,
    FORMAT): one track per call; the track containing the LBA
    in CX is filled with the controller pattern E5h; DL must
    be 00h (DH is not inspected); no caller buffer is consumed
    and caller registers are preserved.  The class 8 arrival
    takes CHS parameters (CX = cylinder, DH = head,
    DL = sector), the form the DOS 3.3D installer's traced
    allocation walk issues."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    problems = []
    pattern = bytes([0xE5]) * 512
    # Stub geometry: 1505 cylinders, 8 heads, 17 sectors/track.
    guards = {}
    for lba in range(17, 34):
        guards[lba] = bytes([0x11]) * 512
    for lba in range(34, 51):
        guards[lba] = bytes([0x55]) * 512
    for lba in range(51, 68):
        guards[lba] = bytes([0x99]) * 512
    for lba in range(85, 102):
        guards[lba] = bytes([0x77]) * 512
    m.ide.sectors.update(guards)
    sentinel = bytes((i ^ 0x5A) & 0xFF for i in range(512))
    m.uc.mem_write(0x30000 + 0x0800, sentinel)
    writes_before = m.ide.commands.count(0x30)

    # CX inside track 2 (LBA 34..50) formats the whole track.
    out, cf = _ide_service_call(m, 0x0D, al=0x00, bx=0x1357,
                                cx=40, dx=0x3600, bp=0x0800)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("FORMAT track 2: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    for lba in range(34, 51):
        if m.ide.sectors.get(lba) != pattern:
            problems.append("LBA %d not filled with the format pattern" % lba)
    for lba in list(range(17, 34)) + list(range(51, 68)):
        if m.ide.sectors.get(lba) != guards[lba]:
            problems.append("neighbour LBA %d changed" % lba)
    if bytes(m.uc.mem_read(0x30000 + 0x0800, 512)) != sentinel:
        problems.append("FORMAT consumed the caller buffer at ES:BP")
    for reg, want in (("BX", 0x1357), ("CX", 40), ("DX", 0x3600),
                      ("BP", 0x0800), ("DS", 0x1234), ("ES", 0x3000)):
        if out[reg] != want:
            problems.append("FORMAT changed %s=%04x, want %04x"
                            % (reg, out[reg], want))
    if m.ide.commands.count(0x30) - writes_before != 17:
        problems.append("FORMAT issued %d ATA writes, want 17 (one track)"
                        % (m.ide.commands.count(0x30) - writes_before))

    # Class 8 arrival: CHS parameters, as the DOS 3.3D
    # installer's traced walk issues them (CX = cylinder,
    # DH = head, DL = sector).  Cylinder 5, head 2 is the
    # track at LBA (5*8 + 2) * 17 = 714.
    m.ide.sectors[713] = guards[17]
    m.ide.sectors[731] = guards[17]
    out, cf = _ide_service_call(m, 0x0D, al=0x80, bx=0x1357,
                                cx=5, dx=0x0200, bp=0x0800)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("FORMAT class 8 CHS: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    for lba in range(714, 731):
        if m.ide.sectors.get(lba) != pattern:
            problems.append("class-8 FORMAT left LBA %d unfilled" % lba)
    for lba in (713, 731):
        if m.ide.sectors.get(lba) != guards[17]:
            problems.append("class-8 FORMAT changed neighbour LBA %d" % lba)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "one track per call filled with E5h; neighbours, caller buffer and registers untouched"


def case_ide_verify(banks):
    """Fixed-disk VERIFY (spec/bios/spec-1b-ide.md, VERIFY):
    AH=01h verifies the track containing the LBA addressed
    as (DL << 16) | CX, with one ATA VERIFY SECTORS command
    covering the whole track; success AH=00h/CF=0; an
    out-of-range LBA -> AH=D0h and no command; no answering
    unit -> AH=60h.  The call surface is the DOS 3.3D
    installer's measured allocation track walk."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    problems = []

    out, cf = _ide_service_call(m, 0x01, al=0x00, cx=0, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("VERIFY track 0: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if m.ide.verifies != [(0, 17)]:
        problems.append("verifies %r, want [(0, 17)]"
                        % (m.ide.verifies,))

    # CX inside track 2 (LBA 34..50) verifies the whole track.
    out, cf = _ide_service_call(m, 0x01, al=0x00, cx=40, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("VERIFY track 2: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if m.ide.verifies != [(0, 17), (34, 17)]:
        problems.append("verifies %r, want [(0, 17), (34, 17)]"
                        % (m.ide.verifies,))

    # Class 8 arrival, CHS parameters (the installer's
    # traced form): cylinder 5, head 2 -> track LBA 714.
    out, cf = _ide_service_call(m, 0x01, al=0x80, cx=5, dx=0x0200)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("VERIFY class 8 CHS: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if m.ide.verifies != [(0, 17), (34, 17), (714, 17)]:
        problems.append("verifies %r, want [(0, 17), (34, 17), (714, 17)]"
                        % (m.ide.verifies,))

    # The AH=21h form the installer issues before each
    # FORMAT: cylinder 5, head 3 -> track LBA 731.
    out, cf = _ide_service_call(m, 0x21, al=0x80, cx=5, dx=0x0300)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("VERIFY AH=21h class 8: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if m.ide.verifies != [(0, 17), (34, 17), (714, 17), (731, 17)]:
        problems.append("verifies %r, want [..., (731, 17)]"
                        % (m.ide.verifies,))

    # Out of range (stub capacity 1505*8*17 = 204680):
    # LBA = (DL << 16) | CX = 204680 -> AH=D0h, no command.
    out, cf = _ide_service_call(m, 0x01, al=0x00, cx=8072, dx=0x0003)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        problems.append("out-of-range: AH=%02x CF=%d, want d0/1"
                        % (out["AX"] >> 8, cf))
    if m.ide.verifies != [(0, 17), (34, 17), (714, 17), (731, 17)]:
        problems.append("rejected VERIFY issued a command: %r"
                        % (m.ide.verifies,))

    # No answering unit: AH=60h.
    m2 = Machine(banks, ide_present=False, ide_rom=load_ide_rom())
    run_post(m2)
    out, cf = _ide_service_call(m2, 0x01, al=0x00, cx=0, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0x60, 1):
        problems.append("absent disk: AH=%02x CF=%d, want 60/1"
                        % (out["AX"] >> 8, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "one ATA VERIFY per call over the addressed track; range/absent forms return D0h/60h"


def case_ide_format_errors(banks):
    """Fixed-disk FORMAT error forms (spec/bios/spec-1b-ide.md,
    FORMAT): DL != 00h -> AH=30h; the CHS form AH=8Dh ->
    AH=D0h; an LBA beyond the disk -> AH=D0h; an ATA error
    during the fill -> AH=D0h; no answering unit -> AH=60h.
    A rejected call formats nothing."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    run_post(m)
    problems = []
    guard = bytes([0xC7]) * 512
    for lba in range(0, 34):
        m.ide.sectors[lba] = guard
    before = dict(m.ide.sectors)

    out, cf = _ide_service_call(m, 0x0D, al=0x00, cx=0, dx=0x0001)
    if (out["AX"] >> 8, cf) != (0x30, 1):
        problems.append("DL!=0: AH=%02x CF=%d, want 30/1"
                        % (out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x8D, al=0x00, cx=0, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        problems.append("CHS form: AH=%02x CF=%d, want d0/1"
                        % (out["AX"] >> 8, cf))
    # Class 8 CHS form with the cylinder off the disk
    # (stub geometry has 1505 cylinders): AH=D0h.
    out, cf = _ide_service_call(m, 0x0D, al=0x80, cx=1505, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        problems.append("CHS cylinder out of range: AH=%02x CF=%d, want d0/1"
                        % (out["AX"] >> 8, cf))
    if m.ide.sectors != before:
        problems.append("a rejected FORMAT modified the medium")

    # Shrink the reported geometry so CX can fall off the
    # disk: 100 cylinders x 4 heads x 17 sectors = 6800.
    m.ide.words[1] = 100
    m.ide.words[3] = 4
    m.ide.words[6] = 17
    out, cf = _ide_service_call(m, 0x0D, al=0x00, cx=6800, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        problems.append("out-of-range LBA: AH=%02x CF=%d, want d0/1"
                        % (out["AX"] >> 8, cf))
    # The last in-range track (LBA 6783..6799) still formats.
    out, cf = _ide_service_call(m, 0x0D, al=0x00, cx=6799, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0, 0):
        problems.append("last track: AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    pattern = bytes([0xE5]) * 512
    for lba in range(6783, 6800):
        if m.ide.sectors.get(lba) != pattern:
            problems.append("last-track LBA %d not filled" % lba)

    # An ATA error during the fill fails the call; the stub
    # raises ERR on the first data command, so nothing lands.
    m.ide.words[1] = 1505
    m.ide.words[3] = 8
    m.ide.words[6] = 17
    before = dict(m.ide.sectors)
    m.ide.fail_data_command = True
    out, cf = _ide_service_call(m, 0x0D, al=0x00, cx=0, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0xD0, 1):
        problems.append("ATA ERR: AH=%02x CF=%d, want d0/1"
                        % (out["AX"] >> 8, cf))
    m.ide.fail_data_command = False
    if m.ide.sectors != before:
        problems.append("failed FORMAT modified the medium")

    # No answering unit: AH=60h.
    m2 = Machine(banks, ide_present=False, ide_rom=load_ide_rom())
    run_post(m2)
    out, cf = _ide_service_call(m2, 0x0D, al=0x00, cx=0, dx=0x0000)
    if (out["AX"] >> 8, cf) != (0x60, 1):
        problems.append("absent disk: AH=%02x CF=%d, want 60/1"
                        % (out["AX"] >> 8, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "DL/CHS-form/range/ATA-error/absent forms return 30h/D0h/D0h/D0h/60h; failures format nothing"


def _fd_call(m, ah):
    out = _call_int(m, 0x1B, {UC_X86_REG_AX: (ah << 8) | 0x90,
                              UC_X86_REG_BX: 1024,
                              UC_X86_REG_CX: (3 << 8) | 0,
                              UC_X86_REG_DX: 1,
                              UC_X86_REG_BP: 0,
                              UC_X86_REG_DS: 0x0000,
                              UC_X86_REG_ES: 0x3000})
    cf = m.uc.reg_read(UC_X86_REG_EFLAGS) & 1
    return out["AX"] >> 8, cf


def case_fd_verify(banks):
    """INT 1Bh floppy VERIFY, plain and flag forms
    (spec/bios/spec-1b-01.md, spec-1b-21.md, spec-1b-31.md):
    on readable media AH=01h/21h/31h succeed with AH=00h,
    CF=0.  Whether VERIFY touches the ES:BP buffer is
    UNVERIFIED and is not asserted.  Deferred with the FD
    stage: the FD class registration this needs lands with
    spec/bios/spec-fd-ipl.md."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah in (0x01, 0x21, 0x31):
        got_ah, cf = _fd_call(m, ah)
        if got_ah != 0x00 or cf != 0:
            problems.append("AH=%02xh: AH=%02x CF=%d, want AH=00 CF=0"
                            % (ah, got_ah, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "VERIFY forms 01h/21h/31h return AH=00h, CF=0 on readable media"


def case_fd_diagread(banks):
    """INT 1Bh floppy diagnostic READ, plain and caller flag
    forms (spec/bios/spec-1b-52.md): AH=02h and AH=52h succeed
    with AH=00h, CF=0 on a known-good sector.  The delivered
    bytes are recorded, not asserted: how they differ from a
    plain READ is UNVERIFIED.  Deferred with the FD stage
    (see case_fd_verify)."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    first = None
    for ah in (0x02, 0x52):
        got_ah, cf = _fd_call(m, ah)
        if got_ah != 0x00 or cf != 0:
            problems.append("AH=%02xh: AH=%02x CF=%d, want AH=00 CF=0"
                            % (ah, got_ah, cf))
        if first is None:
            first = m.uc.mem_read(0x3000 * 16, 4).hex()
    detail = "recorded first delivered bytes (UNVERIFIED): %s" % first
    if problems:
        return "fail", "; ".join(problems) + " | " + detail
    return "pass", "diagnostic READ forms 02h/52h return AH=00h, CF=0 | " + detail


def case_fd_preserves_text_vram(banks):
    """A READ from the BASIC public stack preserves the text-VRAM tail."""
    err = need_banks(banks)
    if err:
        return "fail", err
    sector = bytes(range(256)) * 4
    m = Machine(banks, media={"n": 3, "sectors": {(0, 0, 1): sector}})
    run_post(m)
    m.uc.mem_write(0x500, bytes([m.uc.mem_read(0x500, 1)[0] | 0x20]))
    marker = bytes((i * 7 + 3) & 255 for i in range(0x1000))
    m.uc.mem_write(0xA1000, marker)
    m.uc.mem_write(0x8100, b"\xcd\x1b\xf4")
    for reg, value in (
        (UC_X86_REG_SS, 0x0060), (UC_X86_REG_SP, 0xF800),
        (UC_X86_REG_AX, 0xD690), (UC_X86_REG_BX, 1024),
        (UC_X86_REG_CX, 0x0300), (UC_X86_REG_DX, 1),
        (UC_X86_REG_BP, 0), (UC_X86_REG_ES, 0x3000), (UC_X86_REG_DS, 0x0060),
    ):
        m.uc.reg_write(reg, value)
    m.stop_addrs = {0x8102}
    m.run(0x0800, 0x0100)
    if m.stopped is None or m.uc.reg_read(UC_X86_REG_EFLAGS) & 1:
        return "fail", "READ did not return successfully"
    if bytes(m.uc.mem_read(0x30000, 1024)) != sector:
        return "fail", "READ did not deliver the sector"
    after = bytes(m.uc.mem_read(0xA1000, len(marker)))
    if after != marker:
        offset = next(i for i, (a, b) in enumerate(zip(after, marker)) if a != b)
        return "fail", "READ overwrote text VRAM at %05Xh" % (0xA1000 + offset)
    return "pass", "READ delivered the sector and preserved the text-VRAM tail"


def case_fd_shallow_stack(banks):
    """INT 1Bh READ on the DOS IPL's stack layout
    (spec/bios/spec-fd-ipl.md, section "The IPL's stack"):
    the MS-DOS IPL calls INT 1Bh with SS:SP = 0000:028Ah and
    live parameter words at 0000:0200h-0207h plus its retry
    counter at 0208h.  A READ (the DOS form AH=D6h) issued on
    that stack must succeed, deliver the sector, and leave
    every byte at 0200h-0208h untouched: the handler's
    working depth may not come out of the caller's stack."""
    err = need_banks(banks)
    if err:
        return "fail", err
    pattern = bytes(range(256)) * 4
    media = {"n": 3, "sectors": {(0, 0, 1): pattern}}
    m = Machine(banks, media=media)
    run_post(m)
    problems = []
    # The IPL's parameter table + retry counter, planted
    # exactly where the DOS IPL keeps them.
    table = struct.pack("<HHHHB", 0x0060, 0x0104, 0x1400, 0x2000, 0x0A)
    m.uc.mem_write(0x200, table)
    seg, off = 0x0800, 0x0100
    m.uc.mem_write(seg * 16 + off, bytes([0xCD, 0x1B, 0xF4]))
    m.uc.reg_write(UC_X86_REG_SS, 0x0000)
    m.uc.reg_write(UC_X86_REG_SP, 0x028A)
    m.uc.reg_write(UC_X86_REG_AX, 0xD690)
    m.uc.reg_write(UC_X86_REG_BX, 1024)
    m.uc.reg_write(UC_X86_REG_CX, 0x0300)
    m.uc.reg_write(UC_X86_REG_DX, 0x0001)
    m.uc.reg_write(UC_X86_REG_BP, 0x0000)
    m.uc.reg_write(UC_X86_REG_ES, 0x3000)
    m.uc.reg_write(UC_X86_REG_DS, 0x0000)
    m.stop_addrs = {seg * 16 + off + 2}
    m.run(seg, off)
    m.stop_addrs = set()
    if m.stopped is None:
        return "fail", "probe did not reach the halt after INT 1Bh"
    ax = m.uc.reg_read(UC_X86_REG_AX)
    if ax >> 8 != 0x00:
        problems.append("AH=%02x, want 00h" % (ax >> 8))
    if m.uc.reg_read(UC_X86_REG_EFLAGS) & 1:
        problems.append("CF=1, want 0")
    if m.uc.reg_read(UC_X86_REG_SP) != 0x028A:
        problems.append("SP=%04x, want 028ah restored"
                        % m.uc.reg_read(UC_X86_REG_SP))
    if bytes(m.uc.mem_read(0x200, len(table))) != table:
        got = struct.unpack("<HHHHB", m.uc.mem_read(0x200, len(table)))
        problems.append("IPL table overwritten: %04x %04x %04x %04x %02x, "
                        "want 0060 0104 1400 2000 0a" % got)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != pattern:
        problems.append("buffer does not hold the sector read")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "READ at SS:SP=0000:028ah succeeds and the table at 0200h-0208h survives"


def _int1b_sentinels(m):
    """Plant the D6h-DFh IVT slots with sentinels, the DCh/DDh
    slots carrying the handler addresses the FreeDOS kernel
    itself installs (fork-measured 2026-12-09, the same values
    CORE-INT1F-SHALLOW-STACK plants).  Returns the full IVT
    image for a byte-identical comparison."""
    ivt = bytearray(m.uc.mem_read(0, 0x400))
    for v in range(0xD6, 0xE0):
        struct.pack_into("<HH", ivt, v * 4, 0xA500 + v, 0x5A00 + v)
    struct.pack_into("<HH", ivt, 0xDC * 4, 0x1A21, 0x038B)
    struct.pack_into("<HH", ivt, 0xDD * 4, 0x2702, 0x0060)
    m.uc.mem_write(0, bytes(ivt))
    return bytes(ivt)


def _ivt_survives(m, before, band_lo, band_hi):
    """Byte-compare the IVT outside the caller's own stack
    footprint band [band_lo, band_hi): on the SS=0 caller
    geometries the stack itself lives in the IVT page, and
    the frames any correct service leaves there are the
    caller's own scratch.  The contract is that nothing
    outside the band changes; the band's floor is asserted
    separately in each leg."""
    after = bytes(m.uc.mem_read(0, 0x400))
    return (after[:band_lo] == before[:band_lo] and
            after[band_hi:] == before[band_hi:])


def _int1b_shallow_probe(m, ss, sp, regs):
    """Run one INT 1Bh from a probe stub on the caller's stack
    SS:SP, watching every write into 0300h-03FFh (the band the
    old router's BIOS-owned stack occupied, inside the IVT
    page) and tracking the lowest write on the caller's own
    stack.  Returns (out, cf, foreign, lowest) or None when the
    probe never reached its halt."""
    foreign = []
    lowest = [None]
    top = ss * 16 + sp

    def hook(uc, access, address, size, value, user):
        if 0x300 <= address < 0x400:
            foreign.append(address)
        if top - 0x100 <= address < top:
            if lowest[0] is None or address < lowest[0]:
                lowest[0] = address

    h = m.uc.hook_add(UC_HOOK_MEM_WRITE, hook)
    seg, off = 0x0800, 0x0100
    m.uc.mem_write(seg * 16 + off, bytes([0xCD, 0x1B, 0xF4]))
    for reg, val in regs.items():
        m.uc.reg_write(reg, val)
    m.uc.reg_write(UC_X86_REG_SS, ss)
    m.uc.reg_write(UC_X86_REG_SP, sp)
    m.stop_addrs = {seg * 16 + off + 2}
    m.stopped = None
    m.run(seg, off)
    m.stop_addrs = set()
    m.uc.hook_del(h)
    if m.stopped != seg * 16 + off + 2:
        return None
    out = {name: m.uc.reg_read(reg) for reg, name in _GFX_REGS}
    cf = m.uc.reg_read(UC_X86_REG_EFLAGS) & 1
    return out, cf, foreign, lowest[0]


def case_int1b_caller_stack(banks):
    """INT 1Bh stack contract (spec/bios/bios-functions.md,
    INT 1Bh "Stack contract"; spec/bios/spec-fd-ipl.md, "The
    IPL's stack"): the service runs on the caller's stack, like
    the reference firmware -- there is no BIOS-owned stack in
    the IVT page.  Three legs on the two measured shallow-stack
    geometries:

    1. FD READ (DOS form AH=D6h) on the DOS IPL's stack
       (SS:SP = 0000:028Ah, live parameter table at
       0200h-0208h): succeeds, the table and the IVT outside
       the stack footprint band survive byte-identical, no
       write lands in 0300h-03FFh, and the caller's-stack
       footprint stays above 0209h.
    2. IDE READ (class 0, LBA) on the same stack: the sector
       is delivered, the IVT survives, no foreign writes.
    3. FD READ on the POST hand-off stack (SS:SP = 0000:0400,
       the FreeDOS kernel's geometry): the D6h-DFh vectors --
       DCh is FreeDOS's own service vector -- survive.

    The FD legs reset the harness FDC stub after POST: POST's
    own IPL transfer leaves PIO data bytes pending in the
    stub, which the next command would consume as its result
    phase (a stub artifact; a completed hardware transfer
    leaves none).  FD data delivery is not asserted (the
    harness DMAC reports TC at once; CORE-FD-SHALLOW-STACK
    records the same limitation).

    The FD legs attach their medium only after POST has
    run: the harness DMAC reports TC at once and delivers
    no data, so POST's IPL transfer "succeeds" over a
    zero-filled buffer and POST enters the zeros, whose
    execution sprays writes across the work area (the IVT
    and the class table included) in a pattern that
    depends chaotically on the exact POST code layout.
    With no medium mounted, POST's FD attempt fails NOT
    READY and POST completes by its defined hand-over;
    the legs then mount the medium and reset the stub,
    and probe on the stacks their premises name (a booted
    IPL's stack is a state the probe sets up itself:
    SS:SP and the parameter table are written by the
    case, not inherited from a boot)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    problems = []
    pattern = bytes(range(256)) * 4
    media = {"n": 3, "sectors": {(0, 0, 1): pattern}}
    table = struct.pack("<HHHHB", 0x0060, 0x0104, 0x1400, 0x2000, 0x0A)

    # Leg 1: FD READ on the DOS IPL's stack.
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = media
    m.fdc.reset()
    m.uc.mem_write(0x200, table)
    ivt_before = _int1b_sentinels(m)
    got = _int1b_shallow_probe(m, 0x0000, 0x028A, {
        UC_X86_REG_AX: 0xD690, UC_X86_REG_BX: 1024,
        UC_X86_REG_CX: 0x0300, UC_X86_REG_DX: 0x0001,
        UC_X86_REG_BP: 0x0000, UC_X86_REG_DS: 0x0000,
        UC_X86_REG_ES: 0x3000})
    if got is None:
        problems.append("leg 1: probe did not reach the halt after INT 1Bh")
        got = ({"AX": 0xFF00}, 1, [], None)
    out, cf, foreign, lowest = got
    if out["AX"] >> 8 != 0x00 or cf != 0:
        problems.append("leg 1: FD READ AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if m.uc.reg_read(UC_X86_REG_SP) != 0x028A:
        problems.append("leg 1: SP=%04x, want 028ah restored"
                        % m.uc.reg_read(UC_X86_REG_SP))
    if bytes(m.uc.mem_read(0x200, len(table))) != table:
        problems.append("leg 1: IPL parameter table at 0200h-0208h changed")
    if not _ivt_survives(m, ivt_before, 0x209, 0x28A):
        problems.append("leg 1: IVT changed across the call "
                        "outside the stack footprint band "
                        "(D6h-DFh slots at 0358h-037fh)")
    if foreign:
        problems.append("leg 1: %d writes into 0300h-03ffh "
                        "(BIOS stack in the IVT page), lowest %03xh"
                        % (len(foreign), min(foreign)))
    if lowest is not None and lowest < 0x209:
        problems.append("leg 1: caller-stack footprint reached %03xh, "
                        "below the 0209h floor" % lowest)

    # Leg 1b: multi-sector FD READ (5120 B) on the same shallow stack (issue #51).
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = {"n": 3, "sectors": {(0, 0, s): pattern for s in range(1, 7)}}
    m.fdc.reset()
    m.uc.mem_write(0x200, table)
    got_ms = _int1b_shallow_probe(m, 0x0000, 0x028A, {
        UC_X86_REG_AX: 0xD690, UC_X86_REG_BX: 5120,
        UC_X86_REG_CX: 0x0300, UC_X86_REG_DX: 0x0001,
        UC_X86_REG_BP: 0x0000, UC_X86_REG_DS: 0x0000,
        UC_X86_REG_ES: 0x3000})
    if got_ms is None:
        problems.append("leg 1b: multi-sector probe did not reach halt")
    else:
        out_ms, cf_ms, foreign_ms, lowest_ms = got_ms
        if out_ms["AX"] >> 8 != 0x00 or cf_ms != 0:
            problems.append("leg 1b: FD READ 5120B AH=%02x CF=%d, want 00/0"
                            % (out_ms["AX"] >> 8, cf_ms))
        if bytes(m.uc.mem_read(0x200, len(table))) != table:
            problems.append("leg 1b: IPL parameter table at 0200h-0208h changed")
        if foreign_ms:
            problems.append("leg 1b: writes into 0300h-03ffh")
        if lowest_ms is not None and lowest_ms < 0x209:
            problems.append("leg 1b: caller-stack footprint reached %03xh, "
                            "below 0209h" % lowest_ms)

    # Leg 2: IDE READ (LBA) on the same stack.
    m = Machine(banks, ide_present=True, ide_rom=load_ide_rom())
    sector = bytes((i * 7) & 0xFF for i in range(512))
    m.ide.sectors[0x1234] = sector
    run_post(m)
    ivt_before = _int1b_sentinels(m)
    got = _int1b_shallow_probe(m, 0x0000, 0x028A, {
        UC_X86_REG_AX: 0x0600, UC_X86_REG_BX: 512,
        UC_X86_REG_CX: 0x1234, UC_X86_REG_DX: 0x0000,
        UC_X86_REG_BP: 0x0100, UC_X86_REG_DS: 0x0000,
        UC_X86_REG_ES: 0x3000})
    if got is None:
        problems.append("leg 2: probe did not reach the halt after INT 1Bh")
        got = ({"AX": 0xFF00}, 1, [], None)
    out, cf, foreign, lowest = got
    if out["AX"] >> 8 != 0x00 or cf != 0:
        problems.append("leg 2: IDE READ AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if m.uc.reg_read(UC_X86_REG_SP) != 0x028A:
        problems.append("leg 2: SP=%04x, want 028ah restored"
                        % m.uc.reg_read(UC_X86_REG_SP))
    if bytes(m.uc.mem_read(0x30000 + 0x0100, 512)) != sector:
        problems.append("leg 2: IDE READ delivered the wrong bytes")
    if not _ivt_survives(m, ivt_before, 0x209, 0x28A):
        problems.append("leg 2: IVT changed across the call "
                        "outside the stack footprint band")
    if foreign:
        problems.append("leg 2: %d writes into 0300h-03ffh, lowest %03xh"
                        % (len(foreign), min(foreign)))

    # Leg 3: FD READ on the POST hand-off stack (FreeDOS geometry).
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = media
    m.fdc.reset()
    ivt_before = _int1b_sentinels(m)
    got = _int1b_shallow_probe(m, 0x0000, 0x0400, {
        UC_X86_REG_AX: 0xD690, UC_X86_REG_BX: 1024,
        UC_X86_REG_CX: 0x0300, UC_X86_REG_DX: 0x0001,
        UC_X86_REG_BP: 0x0000, UC_X86_REG_DS: 0x0000,
        UC_X86_REG_ES: 0x3000})
    if got is None:
        problems.append("leg 3: probe did not reach the halt after INT 1Bh")
        got = ({"AX": 0xFF00}, 1, [], None)
    out, cf, foreign, lowest = got
    if out["AX"] >> 8 != 0x00 or cf != 0:
        problems.append("leg 3: FD READ AH=%02x CF=%d, want 00/0"
                        % (out["AX"] >> 8, cf))
    if bytes(m.uc.mem_read(0x358, 0x28)) != ivt_before[0x358:0x380]:
        problems.append("leg 3: D6h-DFh vectors changed "
                        "(DCh/DDh slots at 0370h-0377h)")
    if lowest is not None and lowest < 0x380:
        problems.append("leg 3: caller-stack footprint reached %03xh, "
                        "inside the D6h-DFh vector band" % lowest)

    if problems:
        return "fail", "; ".join(problems)
    return "pass", "FD/IDE READ run on the caller's stack: IVT and the " \
        "IPL table byte-identical, no BIOS stack in the IVT page"



def _fdx(m, ah, al=0x90, bx=1024, cx=0x0300, dx=0x0001, es=0x3000,
         bp=0):
    """One INT 1Bh call with explicit registers; returns
    (AH, CF, exit register dict)."""
    out = _call_int(m, 0x1B, {UC_X86_REG_AX: (ah << 8) | al,
                              UC_X86_REG_BX: bx,
                              UC_X86_REG_CX: cx,
                              UC_X86_REG_DX: dx,
                              UC_X86_REG_BP: bp,
                              UC_X86_REG_DS: 0x0000,
                              UC_X86_REG_ES: es})
    cf = m.uc.reg_read(UC_X86_REG_EFLAGS) & 1
    return out["AX"] >> 8, cf, out


def case_fd_sense(banks):
    """spec/bios/spec-1b-fdd.md, SENSE: the plain form returns
    AH=01h, the media-check form (AH bit 7) returns AH=0Dh for
    a 2HD medium, CF=0 and BX preserved in both."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah, want in ((0x04, 0x01), (0x84, 0x0D), (0xC4, 0x0D)):
        got, cf, out = _fdx(m, ah, bx=0x1234)
        if got != want or cf != 0:
            problems.append("AH=%02xh: AH=%02x CF=%d, want AH=%02x CF=0"
                            % (ah, got, cf, want))
        if out["BX"] != 0x1234:
            problems.append("AH=%02xh: BX=%04x, want 1234 preserved"
                            % (ah, out["BX"]))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "SENSE plain=01h, media-check=0Dh, BX preserved"


def case_fd_readid(banks):
    """spec-1b-fdd.md, READ ID: CH=N, CL=C, DH=H, DL=R of the
    first readable ID, AH=00h, CF=0."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    got, cf, out = _fdx(m, 0x0A, bx=0, cx=0x0000, dx=0x0000)
    problems = []
    if got != 0 or cf != 0:
        problems.append("AH=%02x CF=%d, want 00/0" % (got, cf))
    want = (3, 0, 0, 1)   # N, C, H, R of the stub medium's ID
    have = (out["CX"] >> 8, out["CX"] & 0xFF, out["DX"] >> 8,
            out["DX"] & 0xFF)
    if have != want:
        problems.append("CH,CL,DH,DL=%s, want %s" % (have, want))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "READ ID returns CH=N CL=C DH=H DL=R"


def case_fd_resultpub(banks):
    """spec-1b-fdd.md, Work-area cells (DISK_RESULT): a call
    that ends in a controller result phase stores the raw
    result bytes ST0, ST1, ST2, C, H, R, N at +0..+6 of the
    addressed unit's eight-byte slot at 0564h + unit*8, per
    call; byte +7 is not written by the result phase, the
    other units' slots are untouched, and a call with no
    result phase publishes nothing at all (no bare status
    byte -- the one-byte AH copy at 0564h is the defect this
    case pins).

    Bench notes (the harness's limits, stated plainly): the
    medium is mounted only after POST has run, for the
    reason CORE-INT1B-CALLER-STACK records (the harness
    DMAC delivers no IPL data, so a mounted medium makes
    POST enter a zero-filled buffer and spray the work
    area).  The FDC stub is reset after POST and between
    legs, the convention of CORE-FD-SHALLOW-STACK (POST's
    IPL transfer leaves PIO bytes pending in the stub).  The stub reports
    READY on unit 0 only, so publication into a nonzero
    unit's slot cannot be exercised; those slots are asserted
    untouched instead.  The READ leg runs its data phase
    through the DMAC model, so the sector is delivered to
    the caller's buffer and the published bytes are the
    controller's own result phase; the sector content is
    swapped in after POST with a distinctive seven-byte
    head so the delivered bytes are recognisable in the
    buffer.  The READ ID leg consumes the stub's own result
    bytes directly.  The missing-sector leg pins the error
    path as the model exposes it: with no data phase the
    channel never reaches TC, the handler's bounded wait
    fails the call (AH=D0h) before any result phase is
    read, and nothing is published -- under the bench's
    former instant-TC DMAC the same leg read and published
    the faulting result bytes, an artefact of that fiction,
    not of the handler."""
    err = need_banks(banks)
    if err:
        return "fail", err
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = media
    seed = bytes(range(0xA0, 0xC0))
    problems = []

    def legs_reset():
        m.fdc.reset()
        m.uc.mem_write(0x0564, seed)

    def check(tag, want7):
        blk = bytes(m.uc.mem_read(0x0564, 32))
        if want7 is None:
            if blk[0:8] != seed[0:8]:
                problems.append("%s: slot0 = %s, want seed %s "
                                "(no result phase, no publication)"
                                % (tag, blk[0:8].hex(), seed[0:8].hex()))
        else:
            if blk[0:7] != want7:
                problems.append("%s: slot0 +0..+6 = %s, want %s"
                                % (tag, blk[0:7].hex(), want7.hex()))
            if blk[7] != seed[7]:
                problems.append("%s: slot0 +7 = %02x, want seed %02x "
                                "(the result phase must not write +7)"
                                % (tag, blk[7], seed[7]))
        if blk[8:32] != seed[8:32]:
            problems.append("%s: slots 1-3 changed: %s"
                            % (tag, blk[8:32].hex()))

    # Leg A: a bad-parameter READ is rejected before any
    # controller traffic -- no result phase, no publication.
    legs_reset()
    got, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0400, dx=0x0001)
    if got != 0x20 or cf != 1:
        problems.append("leg A: AH=%02x CF=%d, want 20/1" % (got, cf))
    check("leg A (bad parameter)", None)

    # Leg B: READ ID -- the stub's own result bytes.
    legs_reset()
    got, cf, _ = _fdx(m, 0x0A, bx=0, cx=0x0000, dx=0x0000)
    if got != 0 or cf != 0:
        problems.append("leg B: AH=%02x CF=%d, want 00/0" % (got, cf))
    check("leg B (READ ID)", bytes([0, 0, 0, 0, 0, 1, 3]))

    # Leg C: READ -- the data phase runs through the DMAC
    # model: the sector lands in the caller's buffer (the
    # crafted head makes it recognisable there) and the
    # published bytes are the stub's own result phase.
    head = bytes([0x00, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56])
    m.fdc.media["sectors"][(0, 0, 1)] = head + bytes(1024 - 7)
    legs_reset()
    got, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got != 0 or cf != 0:
        problems.append("leg C: AH=%02x CF=%d, want 00/0" % (got, cf))
    if bytes(m.uc.mem_read(0x30000, 1024)) != head + bytes(1024 - 7):
        problems.append("leg C: the caller's buffer does not hold "
                        "the sector the DMA phase delivered")
    check("leg C (READ)", bytes([0, 0, 0, 0, 0, 1, 3]))

    # Leg D: READ of a missing sector -- no data phase runs,
    # the channel never reaches TC, and the handler fails
    # the call before reading a result phase: nothing is
    # published (see the docstring's bench note).
    legs_reset()
    got, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0002)
    if got != 0xD0 or cf != 1:
        problems.append("leg D: AH=%02x CF=%d, want d0/1" % (got, cf))
    check("leg D (READ missing sector)", None)

    if problems:
        return "fail", "; ".join(problems)
    return "pass", "DISK_RESULT: result bytes at +0..+6 of the " \
        "unit slot per call, +7 and other slots untouched, " \
        "no publication without a result phase"


def case_fd_bounce(banks):
    """spec-1b-fdd.md, Transfers ("No staging outside the
    caller's buffer"): with the harness's DMAC model
    (the bench where the DMA data phase is real), a
    partial READ, a partial WRITE, a VERIFY and a
    64 KiB-straddling READ deliver byte-correct data and
    leave the former staging span 9E000h-9E3FFh byte-exact;
    a whole, boundary-contained READ still moves by DMA.

    Bench notes: the FDC stub and the DMAC are reset
    between legs, the FD class segments in the
    04B0h table are re-driven to the values POST published
    (the harness IPL spray can clobber them; see
    CORE-FD-RESULTPUB's bench notes), and every leg opens
    with INITIALIZE so the controller's DMA/ND mode is
    known.
    The sentinel span is the address the pre-2026-12-10 code
    staged through: MS-DOS 6.20's relocated IO.SYS lives
    there, which is the defect this case pins."""
    err = need_banks(banks)
    if err:
        return "fail", err
    sector = bytes(range(256)) * 4
    media = {"n": 3, "sectors": {(0, 0, 1): sector}}
    m = Machine(banks, media=media)
    run_post(m)
    sentinel = bytes(((i * 7 + 0x3C) & 0xFF) for i in range(1024))
    problems = []

    def legs_reset():
        m.fdc.reset()
        m.dmac.reset()
        for cls in (9, 7, 3, 1):
            m.uc.mem_write(0x04B0 + 2 * cls,
                           struct.pack("<H", 0xF800))
        m.uc.mem_write(0x9E000, sentinel)
        got, cf, _ = _fdx(m, 0x03)   # INITIALIZE: SPECIFY, DMA mode
        if got != 0 or cf != 0:
            problems.append("INITIALIZE: AH=%02x CF=%d, want 00/0"
                            % (got, cf))

    def check_sentinel(tag):
        if bytes(m.uc.mem_read(0x9E000, 1024)) != sentinel:
            problems.append("%s: 9E000h-9E3FFh staging span written"
                            % tag)

    # Leg A: partial READ (the DOS media-check form D6h):
    # 512 of a 1024-byte sector delivered, the span untouched.
    legs_reset()
    got, cf, _ = _fdx(m, 0xD6, bx=512)
    if got != 0 or cf != 0:
        problems.append("leg A: AH=%02x CF=%d, want 00/0" % (got, cf))
    if bytes(m.uc.mem_read(0x30000, 512)) != sector[:512]:
        problems.append("leg A: delivered bytes differ from the "
                        "sector head")
    check_sentinel("leg A (partial READ)")

    # Leg B: partial WRITE: the sector takes the caller's 512
    # bytes plus a zero tail; the span untouched.
    legs_reset()
    wdata = bytes(((i * 5 + 0x21) & 0xFF) for i in range(512))
    m.uc.mem_write(0x30000, wdata)
    got, cf, _ = _fdx(m, 0x15, bx=512)
    if got != 0 or cf != 0:
        problems.append("leg B: AH=%02x CF=%d, want 00/0" % (got, cf))
    if m.fdc.media["sectors"][(0, 0, 1)] != wdata + bytes(512):
        problems.append("leg B: written sector is not caller data "
                        "+ zero tail")
    check_sentinel("leg B (partial WRITE)")
    m.fdc.media["sectors"][(0, 0, 1)] = sector

    # Leg C: a READ whose buffer straddles a 64 KiB boundary
    # (1024 bytes at physical 1FE00h-201FFh): delivered whole,
    # across the boundary; the span untouched.
    legs_reset()
    got, cf, _ = _fdx(m, 0xD6, bx=1024, es=0x1F00, bp=0x0E00)
    if got != 0 or cf != 0:
        problems.append("leg C: AH=%02x CF=%d, want 00/0" % (got, cf))
    if bytes(m.uc.mem_read(0x1FE00, 1024)) != sector:
        problems.append("leg C: straddling delivery differs from "
                        "the sector")
    check_sentinel("leg C (straddling READ)")

    # Leg D: a whole, boundary-contained READ still moves by
    # DMA, byte-correct; the span untouched.
    legs_reset()
    got, cf, _ = _fdx(m, 0xD6, bx=1024)
    if got != 0 or cf != 0:
        problems.append("leg D: AH=%02x CF=%d, want 00/0" % (got, cf))
    if bytes(m.uc.mem_read(0x30000, 1024)) != sector:
        problems.append("leg D: DMA delivery differs from the sector")
    check_sentinel("leg D (direct READ)")

    # Leg E: VERIFY (no caller buffer at all): succeeds and
    # stages nothing anywhere.
    legs_reset()
    got, cf, _ = _fdx(m, 0x11, bx=1024)
    if got != 0 or cf != 0:
        problems.append("leg E: AH=%02x CF=%d, want 00/0" % (got, cf))
    check_sentinel("leg E (VERIFY)")

    if problems:
        return "fail", "; ".join(problems)
    return "pass", "partial/straddling/VERIFY transfers deliver " \
        "byte-correct data with 9E000h-9E3FFh untouched; direct " \
        "READ still moves by DMA"


def case_fd_badcmd(banks):
    """spec-1b-fdd.md, error returns: nibbles 8/9/Bh/Ch/Fh are
    bad commands (AH=40h, CF=1); a transfer with N>3 is a bad
    parameter (AH=20h, CF=1)."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah in (0x08, 0x09, 0x0B, 0x0C, 0x0F, 0x48):
        got, cf, _ = _fdx(m, ah)
        if got != 0x40 or cf != 1:
            problems.append("AH=%02xh: AH=%02x CF=%d, want 40/1"
                            % (ah, got, cf))
    for ah in (0x06, 0x05):
        got, cf, _ = _fdx(m, ah, cx=0x0400)
        if got != 0x20 or cf != 1:
            problems.append("AH=%02xh N=4: AH=%02x CF=%d, want 20/1"
                            % (ah, got, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "bad command 40h and bad parameter 20h returns"


def case_fd_stale_n(banks):
    """spec-1b-fdd.md, Status bytes: the AH=20h bad-parameter
    return for N greater than 3 belongs to the transfer
    commands (and FORMAT, which validates its own N) only.
    The MS-DOS kernel loader issues RECALIBRATE and then
    SENSE with whatever CH the previous state left behind
    (CH=126 in the 3.3D boot trace, DL=96, BX=2C86h), and
    the genuine BIOS answers both on their own terms;
    AH=20h there makes IO.SYS print its MSDOS.SYS load
    error and stop the boot.  Every non-transfer command
    below is issued with that exact stale register pattern
    and must behave as it does with a well-formed CH, while
    the four transfer commands keep rejecting the same CH
    with AH=20h, CF=1."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    stale = dict(cx=0x7E00, dx=0x0060, bx=0x2C86)
    for ah, want in ((0x07, 0x00),    # RECALIBRATE
                     (0x04, 0x01),    # SENSE, plain form
                     (0x84, 0x0D),    # SENSE, media-check form
                     (0x03, 0x00),    # INITIALIZE
                     (0x00, 0x00),    # SEEK / initialise, plain
                     (0x0E, 0x00)):   # MODE SET
        got, cf, _ = _fdx(m, ah, **stale)
        if got != want or cf != 0:
            problems.append("AH=%02xh stale CH: AH=%02x CF=%d, "
                            "want %02x/0" % (ah, got, cf, want))
    got, cf, out = _fdx(m, 0x0A, **stale)   # READ ID
    if got != 0 or cf != 0:
        problems.append("AH=0ah stale CH: AH=%02x CF=%d, want 00/0"
                        % (got, cf))
    elif out["CX"] >> 8 != 3:
        problems.append("AH=0ah stale CH: CH=%02x, want 03 (medium N)"
                        % (out["CX"] >> 8))
    for ah in (0x01, 0x02, 0x05, 0x06):
        got, cf, _ = _fdx(m, ah, **stale)
        if got != 0x20 or cf != 1:
            problems.append("AH=%02xh stale CH: AH=%02x CF=%d, "
                            "want 20/1" % (ah, got, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "non-transfer commands ignore stale CH=126; transfers still reject it with AH=20h"


def case_fd_format_param(banks):
    """spec-1b-fdd.md, FORMAT: a table smaller than 4 bytes per
    sector (N=3: 8 sectors -> 32 bytes) or an unsupported N is a
    bad parameter (AH=20h, CF=1) and nothing is formatted."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    for label, bx, ch in (("short table", 31, 3), ("N=0", 32, 0),
                          ("N=4", 32, 4)):
        got, cf, _ = _fdx(m, 0x0D, bx=bx, cx=(ch << 8))
        if got != 0x20 or cf != 1:
            problems.append("%s: AH=%02x CF=%d, want 20/1"
                            % (label, got, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "FORMAT parameter checks return AH=20h, CF=1"


def case_fd_modeset(banks):
    """spec-1b-fdd.md, MODE SET (Measured on genuine ROM): POST
    seeds 0493h/05CAh with FFh; AH=0Eh writes AL&0Fh to the low
    nibble of 0493h and AH=8Eh writes AL&0Fh to the high nibble,
    returning AH=00h, CF=0."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    problems = []
    if m.byte(0x493) != 0xFF or m.byte(0x5CA) != 0xFF:
        problems.append("init 0493=%02x 05CA=%02x, want ff ff"
                        % (m.byte(0x493), m.byte(0x5CA)))
    for ah, al, want in ((0x0E, 0x91, 0xF1),
                         (0x8E, 0x92, 0x21),
                         (0x0E, 0x30, 0x20)):
        got, cf, _ = _fdx(m, ah, al=al)
        if got != 0 or cf != 0:
            problems.append("AH=%02x AL=%02x: AH=%02x CF=%d"
                            % (ah, al, got, cf))
        elif m.byte(0x493) != want:
            problems.append("AH=%02x AL=%02x: 0493=%02x, want %02x"
                            % (ah, al, m.byte(0x493), want))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "MODE SET updates 0493h nibbles per genuine ROM contract"


def case_fd_stack_overlap(banks):
    """spec-1b-fdd.md, Transfers: a READ whose buffer covers the
    caller's own stack returns through its frame (AH=00h, CF=0,
    SP restored) with the sector delivered outside the frame
    area.  Loaders written for other machines read a whole track
    over their stack."""
    err = need_banks(banks)
    if err:
        return "fail", err
    pattern = bytes(range(256)) * 4
    media = {"n": 3, "sectors": {(0, 0, 1): pattern}}
    m = Machine(banks, media=media)
    run_post(m)
    seg, off = 0x0800, 0x0100
    m.uc.mem_write(seg * 16 + off, bytes([0xCD, 0x1B, 0xF4]))
    m.uc.mem_write(0x600, bytes(0x400))
    m.uc.reg_write(UC_X86_REG_SS, 0x0000)
    m.uc.reg_write(UC_X86_REG_SP, 0x0700)
    m.uc.reg_write(UC_X86_REG_AX, 0xD690)
    m.uc.reg_write(UC_X86_REG_BX, 1024)
    m.uc.reg_write(UC_X86_REG_CX, 0x0300)
    m.uc.reg_write(UC_X86_REG_DX, 0x0001)
    m.uc.reg_write(UC_X86_REG_BP, 0x0600)
    m.uc.reg_write(UC_X86_REG_ES, 0x0000)
    m.uc.reg_write(UC_X86_REG_DS, 0x0000)
    m.stop_addrs = {seg * 16 + off + 2}
    m.run(seg, off)
    m.stop_addrs = set()
    if m.stopped is None:
        return "fail", "did not return to the halt (frame lost)"
    problems = []
    ax = m.uc.reg_read(UC_X86_REG_AX)
    if ax >> 8 != 0 or m.uc.reg_read(UC_X86_REG_EFLAGS) & 1:
        problems.append("AH=%02x CF=%d, want 00/0"
                        % (ax >> 8,
                           m.uc.reg_read(UC_X86_REG_EFLAGS) & 1))
    if m.uc.reg_read(UC_X86_REG_SP) != 0x0700:
        problems.append("SP=%04x, want 0700"
                        % m.uc.reg_read(UC_X86_REG_SP))
    # the 30-byte frame lives at 06E2h-06FFh; the rest must
    # hold the sector bytes
    got = bytes(m.uc.mem_read(0x600, 0x400))
    for lo, hi in ((0x600, 0x6E0), (0x700, 0xA00)):
        if got[lo - 0x600:hi - 0x600] != pattern[lo - 0x600:hi - 0x600]:
            problems.append("sector data wrong in %04x-%04x" % (lo, hi))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "READ over the caller's stack returns intact"


def case_fd_unitmap(banks):
    """spec-1b-fdd.md, Unit map: POST publishes DISK_EQUIP
    (055Ch) with bit u set for every attached drive, medium
    or not.  Here drives 0 and 2 are attached, bay empty."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, fd_drives=(0, 2))
    run_post(m)
    got = m.byte(0x55C) & 0x0F
    if got != 0x05:
        return "fail", "055Ch low nibble = %02x, want 05 (units 0 and 2)" % got
    return "pass", "055Ch publishes the attached units, empty bays included"


def case_fd_unreg(banks):
    """spec-1b-fdd.md, Classes: a class with no registered
    handler returns CF=1 (AH not asserted)."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    got, cf, _ = _fdx(m, 0x06, al=0xA0)
    if cf != 1:
        return "fail", "unregistered class returned CF=0 (AH=%02x)" % got
    return "pass", "unregistered class returns CF=1 (AH=%02x recorded)" % got



def case_fd_iface_init(banks):
    """spec/bios/spec-1b-fdd.md, "The 1-MiB FDC interface": before
    the first controller command the BIOS selects the 1-MiB
    window (BEh bit 0) and releases the controller from reset
    (94h bit 7); a medium in unit 0 is learned from SENSE DRIVE
    STATUS, not from a READY bit at 94h.  Checked on the POST
    boot attempt's port log."""
    err = need_banks(banks)
    if err:
        return "fail", err
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=media)
    run_post(m)
    log = m.port_log
    first_cmd = next((i for i, e in enumerate(log)
                      if e[0] == "out" and e[1] == 0x92), None)
    if first_cmd is None:
        return "fail", "no FDC command was ever issued"
    before = log[:first_cmd]
    problems = []
    if not any(e[0] == "out" and e[1] == 0xBE and (e[2] & 1)
               for e in before):
        problems.append("BEh bit 0 never set before the first command")
    if not any(e[0] == "out" and e[1] == 0x94 and (e[2] & 0x80)
               for e in before):
        problems.append("94h nRESET never set before the first command")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "BEh window select and 94h reset release precede the first command"



def case_fd_n0_walk(banks):
    """spec-1b-fdd.md, Transfers: on a medium with 128-byte
    sectors (N=0) a track holds 26 sectors; a 27-sector READ
    from C0/H0/S1 delivers sectors 1-26 of head 0 and then
    sector 1 of head 1."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    sectors = {(0, 0, r): bytes([r]) * 128 for r in range(1, 27)}
    sectors[(0, 1, 1)] = bytes([0x81]) * 128
    m.fdc.media = {"n": 0, "sectors": sectors}
    m.fdc.reset()
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=27 * 128,
                          cx=0x0000, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    buf = bytes(m.uc.mem_read(0x3000 * 16, 27 * 128))
    want = b"".join(sectors[(0, 0, r)] for r in range(1, 27)) + \
        sectors[(0, 1, 1)]
    if buf != want:
        bad = next(i for i in range(len(want)) if buf[i] != want[i])
        return "fail", "data differs at byte %d (sector index %d)" % (
            bad, bad // 128)
    return "pass", "27-sector N=0 READ walks 26 sectors, then head 1"


def case_fd_n1_walk(banks):
    """spec-1b-fdd.md, Transfers (owner requirement): on a 1.2 MB
    2HD medium with 256-byte sectors (N=1) a track holds 26
    sectors; a 27-sector READ from C0/H0/S1 delivers sectors
    1-26 of head 0 and then sector 1 of head 1."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    # The patterned medium is mounted only after POST (the
    # _fd_machine convention, as in CORE-FD-RESULTPUB): with
    # it mounted during POST, fd_try_ipl would far-call its
    # first sector and the runaway execution spray the work
    # area, class table included, before INT 1Bh is reached.
    sectors = {(0, 0, r): bytes([r]) * 256 for r in range(1, 27)}
    sectors[(0, 1, 1)] = bytes([0x81]) * 256
    m.fdc.media = {"n": 1, "sectors": sectors}
    m.fdc.reset()
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=27 * 256,
                          cx=0x0100, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    buf = bytes(m.uc.mem_read(0x3000 * 16, 27 * 256))
    want = b"".join(sectors[(0, 0, r)] for r in range(1, 27)) + \
        sectors[(0, 1, 1)]
    if buf != want:
        bad = next(i for i in range(len(want)) if buf[i] != want[i])
        return "fail", "data differs at byte %d (sector index %d)" % (
            bad, bad // 256)
    return "pass", "27-sector N=1 READ walks 26 sectors, then head 1"



def case_fd_noready(banks):
    """spec-1b-fdd.md, SENSE / Errors: with a drive attached but
    no medium inserted, INT 1Bh reports not ready -- READ and
    SENSE both return AH=60h, CF=1 (the form DOS relies on to
    prompt for a disk).  This is the BIOS-visible surface of an
    empty drive bay, independent of the image format."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    problems = []
    got, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got != 0x60 or cf != 1:
        problems.append("READ no media: AH=%02x CF=%d, want 60/1"
                        % (got, cf))
    got, cf, _ = _fdx(m, 0x04, al=0x90, bx=0x1234)
    if got != 0x60 or cf != 1:
        problems.append("SENSE no media: AH=%02x CF=%d, want 60/1"
                        % (got, cf))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "no-medium READ and SENSE return AH=60h, CF=1"


def case_ipl_handoff_n1(banks):
    """spec-fd-ipl.md / minimal-boot.md: the POST IPL load is
    512 bytes in whole sectors; on a 256-byte-sector (N=1)
    medium -- the 2DD form carried by D88 images -- that is the
    first two sectors, and the hand-off state matches the
    measured contract (CS=1FE0h, DS=BP=0000, IF=1, [0584h]=90h).
    """
    err = need_banks(banks)
    if err:
        return "fail", err
    probe = build_probe_ipl()
    if probe is None:
        return "skip", "gcc-ia16 toolchain not available for the probe"
    image = probe + bytes(512 - len(probe))
    image = image[:510] + b"\x5a" + image[511:]
    media = {"n": 1, "sectors": {(0, 0, 1): image[:256],
                                 (0, 0, 2): image[256:]}}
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
    if (st["SS"], st["SP"]) != (0x0030, 0x00DE):
        problems.append("SS:SP=%04x:%04x want 0030:00de"
                        % (st["SS"], st["SP"]))
    desc = "CS=%04x DS=%04x [0584]=%02x" % (st["CS"], st["DS"], blk[0x1C])
    if problems:
        return "fail", "; ".join(problems) + " | " + desc
    return "pass", "N=1 IPL hand-off matches the measured contract: " + desc


def case_fd_format_media(banks):
    """The on-disk formats the fork's block drivers serve, seen
    from the BIOS side through the harness's own loaders: an
    Anex86 FDI image (77 cyl x 2 heads x 8 x 1024) and a D88
    2DD image (80 cyl x 2 heads x 16 x 256) deliver their
    sectors through INT 1Bh unchanged, and READ ID on the D88
    medium reports its recorded N=1 (spec-1b-fdd.md, Transfers
    and READ ID).  The far-track reads use the seek-first form
    (AH bit 10h): a plain READ transfers at the drive's tracked
    position, it does not take the caller to another cylinder."""
    err = need_banks(banks)
    if err:
        return "fail", err
    import os
    import tempfile
    problems = []

    def pat(c, h, r, size):
        return bytes([(c * 3 + h * 5 + r * 7) & 0xFF]) * size

    tmp = tempfile.mkdtemp(prefix="fd-format-media")

    # --- FDI (Anex86): flat C/H/S data segment behind a header ---
    cyls, heads, spt, secsize = 77, 2, 8, 1024
    data = bytearray(cyls * heads * spt * secsize)
    for (c, h, r) in ((0, 0, 1), (76, 1, 8)):
        off = ((c * heads + h) * spt + (r - 1)) * secsize
        data[off:off + secsize] = pat(c, h, r, secsize)
    hdr = bytearray(4096)
    struct.pack_into("<I", hdr, 0x08, 4096)
    struct.pack_into("<I", hdr, 0x0C, len(data))
    struct.pack_into("<I", hdr, 0x10, secsize)
    struct.pack_into("<I", hdr, 0x14, spt)
    struct.pack_into("<I", hdr, 0x18, heads)
    struct.pack_into("<I", hdr, 0x1C, cyls)
    fdi_path = os.path.join(tmp, "probe.fdi")
    with open(fdi_path, "wb") as f:
        f.write(hdr)
        f.write(data)
    m = Machine(banks, media=load_fdi(fdi_path))
    m.uc.mem_write(0x04D0, b"\x02")  # skip executing non-bootable 0x07-filled sector 1
    run_post(m)
    for (c, h, r, op) in ((0, 0, 1, 0x06), (76, 1, 8, 0x16)):
        got, cf, _ = _fdx(m, op, al=0x90, bx=secsize,
                          cx=(3 << 8) | c, dx=(h << 8) | r)
        buf = bytes(m.uc.mem_read(0x3000 * 16, secsize))
        if got != 0 or cf != 0:
            problems.append("FDI READ (%d,%d,%d): AH=%02x CF=%d, want 00/0"
                            % (c, h, r, got, cf))
        elif buf != pat(c, h, r, secsize):
            problems.append("FDI READ (%d,%d,%d): data differs" % (c, h, r))

    # --- D88 2DD: recorded per-sector headers, N=1 throughout ---
    def d88_track(c, h):
        out = bytearray()
        for r in range(1, 17):
            out += struct.pack("<BBBBHBBB5sH", c, h, r, 1, 16,
                               0, 0, 0, b"\0" * 5, 256)
            if c == 0 and h == 0 and r in (1, 2):
                # Keep the synthetic boot sector a harmless self-loop so
                # POST's FD IPL probe does not execute filler bytes.
                out += b"\xeb\xfe" * 128
            else:
                out += pat(c, h, r, 256)
        return bytes(out)

    tracks = {0: d88_track(0, 0), 159: d88_track(79, 1)}
    hdr_size = 0x20 + 164 * 4
    body = bytearray()
    offsets = {}
    for idx in sorted(tracks):
        offsets[idx] = hdr_size + len(body)
        body += tracks[idx]
    hdr = bytearray(hdr_size)
    hdr[0:9] = b"CASE-D88\0"
    hdr[0x1B] = 0x10  # 2DD media byte
    struct.pack_into("<I", hdr, 0x1C, hdr_size + len(body))
    for idx, off in offsets.items():
        struct.pack_into("<I", hdr, 0x20 + idx * 4, off)
    d88_path = os.path.join(tmp, "probe.d88")
    with open(d88_path, "wb") as f:
        f.write(hdr)
        f.write(body)
    m = Machine(banks, media=load_d88(d88_path))
    run_post(m)
    got, cf, out = _fdx(m, 0x0A, bx=0, cx=0x0000, dx=0x0000)
    have = (out["CX"] >> 8, out["CX"] & 0xFF, out["DX"] >> 8,
            out["DX"] & 0xFF)
    if got != 0 or cf != 0 or have[:3] != (1, 0, 0) or not (1 <= have[3] <= 16):
        problems.append("D88 READ ID: AH=%02x CF=%d ID=%s, want 00/0 (1,0,0,1..16)"
                        % (got, cf, have))
    for (c, h, r, op) in ((0, 0, 16, 0x06), (79, 1, 16, 0x16)):
        got, cf, _ = _fdx(m, op, al=0x90, bx=256,
                          cx=(1 << 8) | c, dx=(h << 8) | r)
        buf = bytes(m.uc.mem_read(0x3000 * 16, 256))
        if got != 0 or cf != 0:
            problems.append("D88 READ (%d,%d,%d): AH=%02x CF=%d, want 00/0"
                            % (c, h, r, got, cf))
        elif buf != pat(c, h, r, 256):
            problems.append("D88 READ (%d,%d,%d): data differs" % (c, h, r))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "FDI and D88 media deliver their recorded sectors via INT 1Bh"


def case_fd_write(banks):
    """spec-1b-fdd.md, Transfers: INT 1Bh WRITE (AH=05h) writes
    the caller's buffer to the addressed sector and READ (AH=06h)
    reads it back."""
    err = need_banks(banks)
    if err:
        return "fail", err
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = media
    pattern = bytes((i * 7 + 3) & 0xFF for i in range(1024))
    m.uc.mem_write(0x3000 * 16, pattern)
    got_ah, cf, _ = _fdx(m, 0x05, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "WRITE AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    m.uc.mem_write(0x3000 * 16, bytes(1024))
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ back AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != pattern:
        return "fail", "read-back data does not match written pattern"
    return "pass", "WRITE writes sector data and READ reads it back"



def _fd_dma_call(m, ah, bp=0, es=0x3000):
    """One INT 1Bh transfer call (unit 0, N=3, C0/H0/S1,
    BX=1024) with an explicit ES:BP, for the DMA cases:
    _fdx fixes BP at 0, and the bounce leg needs a buffer
    whose physical range crosses a 64 KiB boundary."""
    out = _call_int(m, 0x1B, {UC_X86_REG_AX: (ah << 8) | 0x90,
                              UC_X86_REG_BX: 1024,
                              UC_X86_REG_CX: 0x0300,
                              UC_X86_REG_DX: 0x0001,
                              UC_X86_REG_BP: bp,
                              UC_X86_REG_DS: 0x0000,
                              UC_X86_REG_ES: es})
    cf = m.uc.reg_read(UC_X86_REG_EFLAGS) & 1
    return out["AX"] >> 8, cf


def _no_dmac(m):
    return getattr(m, "dmac", None) is None


_NO_DMAC = "the harness has no DMAC model: the uPD71071 " \
    "ports are accept-and-forget and port 11h reads back " \
    "FFh, so the handler sees TC at once and no DMA byte " \
    "ever moves"


def case_fd_dma_read(banks):
    """spec/bios/spec-1b-fdd.md, Transfers; the uPD71071
    register contract the handler programs in fd_dma_setup
    (src/bios/fd.c), as the fork device model defines it
    (hw/dma/pc98-dma.c): a READ in DMA form moves the
    sector through DMAC channel 2 -- the bytes land at the
    programmed page:address, the channel's transferred
    count reaches the programmed total (the handler
    completes on the channel's TC), and the register
    readbacks follow the device rules (current count =
    base - transferred, current address = base +
    transferred).  Leg 1 is a direct buffer at 3000:0000.
    Leg 2's buffer (3F00:0C01, physical 3FC01h) ends one
    byte past a 64 KiB boundary: since the no-staging
    contract (spec-1b-fdd.md, Transfers) such a transfer
    no longer stages through 9E000h -- it runs in non-DMA
    mode on the caller's buffer directly, so channel 2
    must be found exactly as POST left it (never
    programmed for this transfer), the sector must land
    in the caller's buffer across the boundary, and the
    former staging span must stay untouched.
    The medium is inserted after POST because its contents
    are test data, not executable IPL code."""
    err = need_banks(banks)
    if err:
        return "fail", err
    pattern = bytes((i * 5 + 1) & 0xFF for i in range(1024))
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=None)
    if _no_dmac(m):
        return "fail", _NO_DMAC
    run_post(m)
    m.fdc.media = media
    m.fdc.media["sectors"][(0, 0, 1)] = pattern
    problems = []

    # Leg 1: direct buffer.
    m.uc.mem_write(0x3000 * 16, bytes(1024))
    got_ah, cf = _fd_dma_call(m, 0x06)
    if got_ah != 0 or cf != 0:
        problems.append("leg 1: READ AH=%02x CF=%d, want 00/0"
                        % (got_ah, cf))
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != pattern:
        problems.append("leg 1: the caller's buffer does not "
                        "hold the sector (no DMA delivery)")
    ch = m.dmac.chan[2]
    if (ch.base_addr, ch.page, ch.base_count) != (0x0000, 0x03, 1023):
        problems.append("leg 1: ch2 programmed addr/page/count = "
                        "%04x/%02x/%d, want 0000/03/1023"
                        % (ch.base_addr, ch.page, ch.base_count))
    if ch.now_count != 1024:
        problems.append("leg 1: ch2 transferred %d bytes, want 1024"
                        % ch.now_count)
    if ch.mode != 0x46:
        problems.append("leg 1: ch2 mode = %02x, want 46h (single, "
                        "increment, write transfer)" % ch.mode)
    if not (m.dmac.mask & 0x04):
        problems.append("leg 1: ch2 is not masked after the transfer")
    # Register readbacks (device rules): clear the byte
    # flip-flop first, then read the two bytes of each pair.
    m.port_out(0x19, 0x00)
    cnt = m.port_in(0x0B) | (m.port_in(0x0B) << 8)
    if cnt != 0xFFFF:
        problems.append("leg 1: current-count readback = %04x, "
                        "want ffff (base - transferred)" % cnt)
    m.port_out(0x19, 0x00)
    adr = m.port_in(0x09) | (m.port_in(0x09) << 8)
    if adr != 0x0400:
        problems.append("leg 1: current-address readback = %04x, "
                        "want 0400 (base + transferred)" % adr)

    # Leg 2: boundary-crossing buffer -> non-DMA mode, no
    # staging: channel 2 is never programmed for the
    # transfer and the 9E000h span stays untouched.
    m2 = Machine(banks, media=None)
    run_post(m2)
    m2.fdc.media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m2.fdc.media["sectors"][(0, 0, 1)] = pattern
    m2.uc.mem_write(0x3FC01, bytes(1024))
    m2.uc.mem_write(0x9E000, bytes(1024))
    ch = m2.dmac.chan[2]
    before = (ch.base_addr, ch.page, ch.base_count, ch.now_count)
    got_ah, cf = _fd_dma_call(m2, 0x06, bp=0x0C01, es=0x3F00)
    if got_ah != 0 or cf != 0:
        problems.append("leg 2: READ AH=%02x CF=%d, want 00/0"
                        % (got_ah, cf))
    ch = m2.dmac.chan[2]
    after = (ch.base_addr, ch.page, ch.base_count, ch.now_count)
    if after != before:
        problems.append("leg 2: ch2 state changed across the "
                        "transfer (%r -> %r): a straddling READ "
                        "must not program channel 2 at all"
                        % (before, after))
    if bytes(m2.uc.mem_read(0x9E000, 1024)) != bytes(1024):
        problems.append("leg 2: the former staging span at "
                        "9E000h was written")
    if bytes(m2.uc.mem_read(0x3FC01, 1024)) != pattern:
        problems.append("leg 2: the caller's buffer does not hold "
                        "the sector after the non-DMA delivery")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "DMA READ delivers through ch2 to a direct " \
        "buffer; a boundary-crossing READ runs in non-DMA mode " \
        "with channel 2 untouched and no staging through 9E000h"


def case_fd_dma_write(banks):
    """spec/bios/spec-1b-fdd.md, Transfers; the same
    uPD71071 contract, memory -> device: a WRITE in DMA
    form pulls the caller's bytes through DMAC channel 2
    (mode 4Ah, read transfer) into the medium, the
    channel's transferred count reaching the programmed
    total on TC; a following DMA READ returns the bytes
    to the caller's buffer."""
    err = need_banks(banks)
    if err:
        return "fail", err
    pattern = bytes((i * 11 + 7) & 0xFF for i in range(1024))
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=None)
    if _no_dmac(m):
        return "fail", _NO_DMAC
    run_post(m)
    m.fdc.media = media
    problems = []
    m.uc.mem_write(0x3000 * 16, pattern)
    got_ah, cf = _fd_dma_call(m, 0x05)
    if got_ah != 0 or cf != 0:
        problems.append("WRITE AH=%02x CF=%d, want 00/0" % (got_ah, cf))
    if m.fdc.media["sectors"].get((0, 0, 1)) != pattern:
        problems.append("the medium does not hold the caller's "
                        "bytes (no DMA pull)")
    ch = m.dmac.chan[2]
    if (ch.base_addr, ch.page, ch.base_count) != (0x0000, 0x03, 1023):
        problems.append("ch2 programmed addr/page/count = "
                        "%04x/%02x/%d, want 0000/03/1023"
                        % (ch.base_addr, ch.page, ch.base_count))
    if ch.now_count != 1024:
        problems.append("ch2 transferred %d bytes, want 1024"
                        % ch.now_count)
    if ch.mode != 0x4A:
        problems.append("ch2 mode = %02x, want 4ah (single, "
                        "increment, read transfer)" % ch.mode)
    if not (m.dmac.mask & 0x04):
        problems.append("ch2 is not masked after the transfer")
    m.uc.mem_write(0x3000 * 16, bytes(1024))
    got_ah, cf = _fd_dma_call(m, 0x06)
    if got_ah != 0 or cf != 0:
        problems.append("READ back AH=%02x CF=%d, want 00/0"
                        % (got_ah, cf))
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != pattern:
        problems.append("the read-back does not match the written "
                        "pattern")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "DMA WRITE pulls the caller's bytes through " \
        "ch2 into the medium; DMA READ returns them"


def case_fd_format(banks):
    """spec-1b-fdd.md, FORMAT TRACK: INT 1Bh FORMAT (AH=0Dh)
    formats a track from the caller's ES:BP ID table and DL fill
    byte."""
    err = need_banks(banks)
    if err:
        return "fail", err
    media = {"n": 3, "sectors": {(0, 0, 1): bytes(1024)}}
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = media
    # 8 sectors on cylinder 1, head 0, N=3, fill=0xA5
    id_tbl = b"".join(bytes([1, 0, r, 3]) for r in range(1, 9))
    m.uc.mem_write(0x3000 * 16, id_tbl)
    got_ah, cf, _ = _fdx(m, 0x0D, al=0x90, bx=len(id_tbl),
                          cx=0x0301, dx=0x00A5)
    if got_ah != 0 or cf != 0:
        return "fail", "FORMAT AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    m.uc.mem_write(0x3000 * 16, bytes(1024))
    got_ah, cf, _ = _fdx(m, 0x16, al=0x90, bx=1024, cx=0x0301, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ formatted sector AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != bytes([0xA5]) * 1024:
        return "fail", "formatted sector does not hold fill byte A5h"
    return "pass", "FORMAT creates sectors with ES:BP IDs and DL fill byte"


def case_fd_mixed_n(banks):
    """spec-1b-fdd.md, READ ID: on a mixed-sector-size disk
    (cylinder 0 = 256B N=1, cylinder 1 = 512B N=2), SEEK + READ ID
    reports the sector size of the addressed cylinder."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    # The case medium is mounted only after POST (the
    # _fd_machine convention, as in CORE-FD-N1-WALK): with
    # it mounted during POST, fd_try_ipl would far-call its
    # first sector and the runaway execution spray the work
    # area, class table included, before INT 1Bh is reached.
    # The zero-filled sectors here happen not to hit the
    # class table today, but the setup follows the same
    # pattern so the case does not depend on that luck.
    m.fdc.media = {
        "n": 1,
        "sectors": {
            (0, 0, 1): bytes(256),
            (1, 0, 1): bytes(512),
        },
    }
    m.fdc.reset()
    problems = []
    for cyl, want_n in ((0, 1), (1, 2)):
        got_ah, cf, out = _fdx(m, 0x1A, al=0x90, bx=0,
                               cx=cyl, dx=0x0000)
        if got_ah != 0 or cf != 0:
            problems.append("cyl %d: AH=%02x CF=%d" % (cyl, got_ah, cf))
        elif (out["CX"] >> 8) != want_n or (out["CX"] & 0xFF) != cyl:
            problems.append("cyl %d: CX=%04x, want N=%d C=%d"
                            % (cyl, out["CX"], want_n, cyl))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "READ ID reports N=1 on cyl 0 and N=2 on cyl 1"


def case_fd_dupview_read(banks):
    """spec-1b-fdd.md, READ: some images record one physical
    track in two table entries, one per sector-size view (a
    256-byte N=1 view and a 1024-byte N=3 view of the same
    (C,H)).  The core resolves the full (C,H,R,N) ID inside
    the addressed track slot only (the NP-line slot model):
    the N=3 view stays reachable through the flipped head
    select (AL bit 2) that addresses its entry, the same ID
    read from the N=1 entry's slot keeps the not-found
    error, and an ID present in no entry keeps it too.
    Exercised on both container formats that carry such
    duplicate track entries (NFD R0 and D88)."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    if not hasattr(m, "load_fd_file"):
        return "skip", "C core backend unavailable for image loading"
    problems = []

    def check(tag, path):
        m.load_fd_file(path)
        # The N=1 view of (0,0,1) reads as it always did:
        # it sits in the entry the positioned slot (0,0)
        # addresses.
        m.uc.mem_write(0x3000 * 16, bytes(5120))
        got, cf, _ = _fdx(m, 0x06, al=0x90, bx=256,
                          cx=(1 << 8) | 0, dx=(0 << 8) | 1)
        if got != 0 or cf != 0:
            problems.append("%s: N=1 READ AH=%02x CF=%d, want 00/0"
                            % (tag, got, cf))
        elif bytes(m.uc.mem_read(0x3000 * 16, 256)) != bytes([0x11]) * 256:
            problems.append("%s: N=1 READ data differs" % tag)
        # The N=3 view of (0,0,1..5) lives in the second
        # recorded entry for the same (C,H) -- the slot the
        # flipped head select (AL bit 2) addresses.  From
        # the unflipped slot the same ID keeps the
        # not-found error: the core does not search across
        # entries.
        got, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024,
                          cx=(3 << 8) | 0, dx=(0 << 8) | 1)
        if cf != 1:
            problems.append("%s: N=3 READ from the N=1 slot "
                            "AH=%02x CF=%d, want CF=1" % (tag, got, cf))
        m.uc.mem_write(0x3000 * 16, bytes(5120))
        got, cf, _ = _fdx(m, 0x06, al=0x94, bx=5120,
                          cx=(3 << 8) | 0, dx=(0 << 8) | 1)
        want = b"".join(bytes([0xA0 + r]) * 1024 for r in range(1, 6))
        if got != 0 or cf != 0:
            problems.append("%s: N=3 READ AH=%02x CF=%d, want 00/0"
                            % (tag, got, cf))
        elif bytes(m.uc.mem_read(0x3000 * 16, 5120)) != want:
            problems.append("%s: N=3 READ data differs" % tag)
        # An ID present in no entry keeps the not-found error.
        got, cf, _ = _fdx(m, 0x06, al=0x94, bx=1024,
                          cx=(3 << 8) | 0, dx=(0 << 8) | 6)
        if cf != 1:
            problems.append("%s: absent-sector READ AH=%02x CF=%d, "
                            "want CF=1" % (tag, got, cf))

    tmp = tempfile.mkdtemp(prefix="fd-dupview")

    # --- NFD R0: 26-slot records; record 0 holds the N=1 view
    # of (0,0) (16 sectors, the remaining slots empty), record
    # 1 the N=3 view (5 sectors, the rest empty). ---
    nfd_slots = ([(0, 0, r, 1) for r in range(1, 17)]
                 + [None] * 10
                 + [(0, 0, r, 3) for r in range(1, 6)]
                 + [None] * 21)
    nfd_hdr_size = 0x120 + len(nfd_slots) * 16
    nfd = bytearray(nfd_hdr_size)
    nfd[0:14] = b"T98FDDIMAGE.R0"
    struct.pack_into("<I", nfd, 0x110, nfd_hdr_size)
    nfd_data = bytearray()
    for i, slot in enumerate(nfd_slots):
        ent = nfd[0x120 + i * 16:0x120 + i * 16 + 16]
        if slot is None:
            nfd[0x120 + i * 16:0x120 + i * 16 + 16] = b"\xff" * 16
            continue
        c, h, r, n = slot
        ent[0], ent[1], ent[2], ent[3] = c, h, r, n
        ent[4] = 1        # MFM, as recorded in such images
        ent[10] = 0x90    # PDA byte, likewise
        nfd[0x120 + i * 16:0x120 + i * 16 + 16] = ent
        if n == 1:
            nfd_data += bytes([0x10 + r]) * 256
        else:
            nfd_data += bytes([0xA0 + r]) * 1024
    nfd_path = os.path.join(tmp, "dupview.nfd")
    with open(nfd_path, "wb") as f:
        f.write(nfd)
        f.write(nfd_data)
    check("NFD", nfd_path)

    # --- D88: track table entry 0 holds the N=1 view of
    # (0,0), entry 1 the N=3 view of the same (C,H). ---
    def d88_track(n, count):
        out = bytearray()
        size = 128 << n
        for r in range(1, count + 1):
            out += struct.pack("<BBBBHBBB5sH", 0, 0, r, n, count,
                               0, 0, 0, b"\0" * 5, size)
            out += bytes([(0x10 if n == 1 else 0xA0) + r]) * size
        return bytes(out)

    tracks = {0: d88_track(1, 16), 1: d88_track(3, 5)}
    hdr_size = 0x20 + 164 * 4
    body = bytearray()
    offsets = {}
    for idx in sorted(tracks):
        offsets[idx] = hdr_size + len(body)
        body += tracks[idx]
    hdr = bytearray(hdr_size)
    hdr[0:9] = b"CASE-D88\0"
    hdr[0x1B] = 0x20  # 2HD media byte
    struct.pack_into("<I", hdr, 0x1C, hdr_size + len(body))
    for idx, off in offsets.items():
        struct.pack_into("<I", hdr, 0x20 + idx * 4, off)
    d88_path = os.path.join(tmp, "dupview.d88")
    with open(d88_path, "wb") as f:
        f.write(hdr)
        f.write(body)
    check("D88", d88_path)

    if problems:
        return "fail", "; ".join(problems)
    return "pass", "READ resolves the full (C,H,R,N) ID within " \
        "the addressed slot in both NFD and D88 images; the " \
        "duplicate entry is reached by the head-select flip, " \
        "and out-of-slot or absent IDs keep the not-found error"


def case_fd_slot_dispatch(banks):
    """spec-1b-fdd.md, READ: the two-directory loader pattern
    on an image whose (0,1) track is recorded twice (two
    entries, same IDs, different data).  The caller SEEKs
    once (CL=1, DH left at 1), then reads the same ID
    (0,1,1,N=3) twice, flipping only AL bit 2: the AL=94h
    form must deliver the first recorded entry and the
    AL=90h form the second, because the issued head select
    -- not the ID -- picks the entry, while the ID H stays
    DH=1 for both.  A read naming an ID whose home track is
    a third entry keeps the not-found error."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    if not hasattr(m, "load_fd_file"):
        return "skip", "C core backend unavailable for image loading"

    def d88_track(c, h, n, count, fill):
        out = bytearray()
        size = 128 << n
        for r in range(1, count + 1):
            out += struct.pack("<BBBBHBBB5sH", c, h, r, n, count,
                               0, 0, 0, b"\0" * 5, size)
            out += bytes([fill]) * size
        return bytes(out)

    tracks = {0: d88_track(0, 0, 1, 1, 0xE1),
              1: d88_track(0, 0, 3, 2, 0x01),
              2: d88_track(0, 1, 3, 2, 0xAA),
              3: d88_track(0, 1, 3, 2, 0xBB)}
    hdr_size = 0x20 + 164 * 4
    body = bytearray()
    offsets = {}
    for idx in sorted(tracks):
        offsets[idx] = hdr_size + len(body)
        body += tracks[idx]
    hdr = bytearray(hdr_size)
    hdr[0:9] = b"CASE-D88\0"
    hdr[0x1B] = 0x20  # 2HD media byte
    struct.pack_into("<I", hdr, 0x1C, hdr_size + len(body))
    for idx, off in offsets.items():
        struct.pack_into("<I", hdr, 0x20 + idx * 4, off)
    tmp = tempfile.mkdtemp(prefix="fd-slot")
    path = os.path.join(tmp, "slot.d88")
    with open(path, "wb") as f:
        f.write(hdr)
        f.write(body)
    m.load_fd_file(path)

    got_ah, cf, _ = _fdx(m, 0x10, al=0x90, bx=0, cx=0x0001, dx=0x0100)
    if got_ah != 0 or cf != 0:
        return "fail", "SEEK CL=1 DH=1 AH=%02x CF=%d" % (got_ah, cf)
    m.uc.mem_write(0x3000 * 16, bytes(2048))
    got_ah, cf, _ = _fdx(m, 0x46, al=0x94, bx=0x800, cx=0x0300, dx=0x0101)
    if got_ah != 0 or cf != 0:
        return "fail", "READ#1 AL=94h AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 2048)) != bytes([0xAA]) * 2048:
        return "fail", "READ#1 did not deliver the first (0,1) entry"
    m.uc.mem_write(0x3000 * 16, bytes(2048))
    got_ah, cf, _ = _fdx(m, 0x46, al=0x90, bx=0x800, cx=0x0300, dx=0x0101)
    if got_ah != 0 or cf != 0:
        return "fail", "READ#2 AL=90h AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 2048)) != bytes([0xBB]) * 2048:
        return "fail", "READ#2 did not deliver the second (0,1) entry"
    got_ah, cf, _ = _fdx(m, 0x46, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if cf != 1:
        return "fail", "out-of-slot READ AH=%02x CF=%d, want CF=1" % \
            (got_ah, cf)
    return "pass", "one SEEK plus two reads differing only in " \
        "AL bit 2 deliver the two recorded (0,1) entries in " \
        "order; an out-of-slot ID keeps the not-found error"


def case_post_biosflag1(banks):
    """spec/memory-map.md, 0501h (BIOS_FLAG1): bits 2:0 carry the
    conventional memory size in 128 KiB units minus 1 (4 = 640 KiB
    on the 1 MiB harness machine); bit 5 is the 5 MHz-series
    clock bit (24h)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks)
    run_post(m)
    val = m.byte(0x501)
    if (val & 0x07) != 4:
        return "fail", "0501h=%02x (low 3 bits=%d), want 4 (640 KiB)" % (
            val, val & 0x07)
    return "pass", "0501h=%02x advertises 640 KiB conventional memory" % val


def _banner_row(m, row):
    """One POST banner row as text: the low byte of each
    text-VRAM cell (the plane POST writes its banner into)."""
    chars = []
    for i in range(80):
        v = m.byte(0xA0000 + (row * 80 + i) * 2)
        chars.append(chr(v) if 32 <= v < 127 else " ")
    return "".join(chars).rstrip()


def _post_extmem_check(banks, ext_mib, want_units, want_594, want_banner):
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ext_mib=ext_mib)
    run_post(m)
    problems = []
    if m.byte(0x0401) != want_units:
        problems.append("[0401h] EXPMMSZ = %d, want %d"
                        % (m.byte(0x0401), want_units))
    if m.word(0x0594) != want_594:
        problems.append("[0594h] = %d, want %d"
                        % (m.word(0x0594), want_594))
    if m.byte(0x0501) != 0x24:
        problems.append("[0501h] BIOS_FLAG1 = %02x, want 24h "
                        "(conventional publication intact)"
                        % m.byte(0x0501))
    banner = _banner_row(m, 8)
    if banner != BIOS_BANNER_ROW0:
        problems.append("banner row 8 = %r, want %r" % (banner, BIOS_BANNER_ROW0))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", ("EXPMMSZ = %d, [0594h] = %d, banner %r"
                    % (want_units, want_594, want_banner))


def case_post_extmem_none(banks):
    """boot-sequence.md II-A; memory-map.md (0401h EXPMMSZ,
    0594h): with no memory above 1 MiB the extended size
    publishes as 0 in both cells and the POST banner keeps
    the plain MEMORY 640KB OK form."""
    return _post_extmem_check(banks, 0, 0, 0, "MEMORY 640KB OK")


def case_post_extmem_16m(banks):
    """boot-sequence.md II-A (measured): on a 16 MiB machine
    EXPMMSZ publishes 120 (15,360 KiB in 128-KiB units above
    1 MiB), the above-16MiB word at 0594h stays 0, and the
    banner shows MEMORY 640KB + 15360KB OK."""
    return _post_extmem_check(banks, 15, 120, 0,
                              "MEMORY 640KB + 15360KB OK")


def case_post_extmem_32m(banks):
    """boot-sequence.md II-A; memory-map.md (0594h);
    spec/itf/spec-itf.md section 4 (genuine-measured
    2026-12-09): on a 32 MiB machine EXPMMSZ caps at 120 --
    the ITF's memory check counts the full RAM and publishes
    120 with the 16 MiB above the 16 MiB line at 0594h, and
    POST adopts the pair (its own probe alone would publish
    248).  The banner total is unchanged: 120 + 16*8 units
    is the same 31744 KiB."""
    return _post_extmem_check(banks, 31, 120, 16,
                              "MEMORY 640KB + 31744KB OK")


def _a20_opens(m):
    return [i for i, e in enumerate(m.port_log)
            if e == ("out", 0xF6, 0x02)]


def _a20_masked_after(m, idx):
    return any(e == ("out", 0xF6, 0x03)
               for e in m.port_log[idx + 1:])


def case_itf_a20_restore(banks):
    """spec/itf/spec-itf.md section 4 (A20): the ITF opens
    the A20 gate for its extended-memory check and restores
    the state it found -- the harness machine starts with
    the gate masked, the fork device model's reset state --
    before the hand-over.  EXPMMSZ = 120 shows the check
    itself ran in full."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ext_mib=15)
    _run_to_handover(m)
    problems = []
    if m.byte(0x0401) != 120:
        problems.append("EXPMMSZ = %d, want 120 (check ran)"
                        % m.byte(0x0401))
    opens = _a20_opens(m)
    if not opens:
        problems.append("the ITF never opened A20 (no F6h=02h write)")
    elif not _a20_masked_after(m, opens[-1]):
        problems.append("no F6h=03h write after the check opened A20")
    if m.a20_open:
        problems.append("A20 still open at the ITF hand-over")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "ITF opened A20 for the check and restored the mask"


def case_post_a20_handover(banks):
    """boot-sequence.md II-A (A20): POST's own extended
    probe opens A20 again after the ITF restored it, and
    POST masks it (F6h = 03h) when the probe is done, so
    the boot hand-off -- and DOS beyond it -- always finds
    the gate masked; HIMEM.SYS refuses to install when the
    gate is left open.  EXPMMSZ = 120 shows the probe
    itself still ran with the gate open."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ext_mib=15)
    run_post(m)
    problems = []
    if m.byte(0x0401) != 120:
        problems.append("EXPMMSZ = %d, want 120 (probe ran)"
                        % m.byte(0x0401))
    opens = _a20_opens(m)
    if not opens:
        problems.append("A20 was never opened (no F6h=02h write)")
    elif not _a20_masked_after(m, opens[-1]):
        problems.append("the last A20 open (POST's probe) is never masked")
    if m.a20_open:
        problems.append("A20 still open at the POST boot hand-off")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "A20 masked at the POST boot hand-off, EXPMMSZ = 120"


def case_post_pic_handover(banks):
    """spec/bios/minimal-boot.md (POST, PIC contract):
    the 8259 pair is the ITF's -- master base 08h with the
    slave cascaded on IR7 (ICW3 = 80h), ICW4 = 1Dh
    (buffered master, special fully nested); slave base
    10h, cascade identity 7, ICW4 = 09h.  POST issues no
    ICW sequence of its own: it writes only the master
    mask 7Dh (keyboard IRQ1 and the cascade open, IRQ0
    left masked for the BIOS services to unmask on
    demand) and never touches the slave, which keeps the
    ITF's full mask FFh.  An AT-style re-initialisation
    in POST (slave on IRQ2, slave base 70h) misroutes
    every slave interrupt -- the bus mouse's IRQ13 lands
    on INT 75h instead of INT 15h -- and steals IRQ2,
    the timer line INT 0Ah serves, for a cascade that
    is not there."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks)
    run_post(m)
    problems = []

    def want(name, pic, field, val):
        if pic[field] != val:
            problems.append("%s %s = %s, want %02x"
                            % (name, field, pic[field], val))

    want("master", m.pic[0x02], "base", 0x08)
    want("master", m.pic[0x02], "icw3", 0x80)
    want("master", m.pic[0x02], "icw4", 0x1D)
    want("master", m.pic[0x02], "mask", 0x7D)
    want("slave", m.pic[0x0A], "base", 0x10)
    want("slave", m.pic[0x0A], "icw3", 0x07)
    want("slave", m.pic[0x0A], "icw4", 0x09)
    want("slave", m.pic[0x0A], "mask", 0xFF)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "PIC pair at the POST hand-off: master 08h/IR7-cascade/1Dh mask 7Dh, slave 10h/id7/09h mask FFh"


def case_post_timer_arm(banks):
    """minimal-boot.md (POST arms the interval timer):
    before the hand-off POST programs PIT channel 0 to
    mode 3 with the 10 ms divisor (control 77h = 36h,
    divisor 71h = 00h, 60h) and leaves it free-running --
    the state the genuine POST's INT 1Ch AH=02h boot hold
    expires into.  IRQ0 stays masked (POST's master-mask
    write is 7Dh; the 7Ch unmask belongs to the runtime
    timer services), [058Ah] is 0 and no timer source is
    active.  Without the arm the channel sits in the
    ITF's one-shot mode 0 and INT 08h never fires again
    (fork-measured: bundle ~99.6/s at the DOS prompt,
    unarmed set 0/s)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks)
    run_post(m)
    problems = []
    outs = _port_outs(m)
    if (0x77, 0x36) not in outs:
        problems.append("no PIT control write 77h=36h during POST")
    else:
        i = outs.index((0x77, 0x36))
        after = [v for (pp, v) in outs[i:] if pp == 0x71]
        if after[:2] != [0x00, 0x60]:
            problems.append("divisor writes after the mode-3 control"
                            " %s, want [00, 60] first" % after[:4])
    if (0x02, 0x7C) in outs:
        problems.append("POST unmasked IRQ0 (02h=7Ch); the hand-off"
                        " keeps it masked")
    if m.word(0x058A) != 0:
        problems.append("[058Ah]=%04x, want 0000 (no timer source"
                        " active)" % m.word(0x058A))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "POST arm: 77h=36h, 71h=00h,60h; IRQ0 masked;" \
        " [058Ah]=0"


def case_itf_pack(banks):
    """spec/itf/spec-itf.md sections 1 and 9: bank 4 carries
    the ITF image at offset 4000h behind a reset vector that
    far-jumps to F800:4000, and the bank closes under the
    even/odd checksum convention."""
    err = need_banks(banks)
    if err:
        return "fail", err
    b4 = banks[4]
    problems = []
    if len(b4) != 32768:
        problems.append("bank 4 is %d bytes, want 32768" % len(b4))
    if b4[0x7FF0:0x7FF5] != bytes([0xEA, 0x00, 0x40, 0x00, 0xF8]):
        problems.append("reset vector = %s, want far jmp F800:4000"
                        % b4[0x7FF0:0x7FF5].hex())
    if sum(b4[0::2]) % 256 != 0 or sum(b4[1::2]) % 256 != 0:
        problems.append("even/odd bank sums are not 0 mod 256")
    if not any(b4[0x4000:0x7FF0]):
        problems.append("no ITF code at bank offset 4000h")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "ITF bank: reset vector, even/odd sums, code at 4000h"


def _run_to_handover(m):
    """Run from the reset vector until the F8000h window
    flips to bank 7 (the ITF hand-over), with the ITF's
    screen still in text VRAM."""
    def hook(uc, address, size, ud):
        if m.window == 7:
            m.stopped = "handover"
            uc.emu_stop()
    m.uc.hook_add(UC_HOOK_CODE, hook, None, 0xF8000, 0xF8000)
    m.run(0xF800, 0x7FF0)
    return m.stopped


def case_itf_disp(banks):
    """spec/itf/spec-itf.md sections 4 and 5: at the
    hand-over on a 16 MiB machine the ITF's verbose check
    screen shows the identity lines, the CPU MODE line, the
    display line, MEMORY 640KB OK, the extended count in
    the '+ nKB OK' form at column 13, the publication line
    and the IDE and hand-over lines (no ROM-sum line: the
    runtime sum check was removed, kaz 2026-12-09); the
    display bring-up has written the genuine mode flip-flop
    set to port 68h (ATRSEL on, FONTSEL on before DISP on);
    and the ITF has published EXPMMSZ=120 and [0597h]=84h."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ext_mib=15)
    _run_to_handover(m)
    problems = []
    if m.window != 7:
        problems.append("window never flipped to the BIOS bank")
    want_rows = {
        0: ITF_BANNER_ROW0,
        1: "Copyright (C) 2026 @saitamanistan",
        2: "CPU MODE  High",
        3: "DISPLAY: TEXT GDC 80X25, PRAM LOADED, FONTSEL ON, DISP ON",
        4: "MEMORY 640KB + 15360KB OK",
    }
    for row, want in sorted(want_rows.items()):
        got = _banner_row(m, row)
        if got != want:
            problems.append("row %d = %r, want %r" % (row, got, want))
    row5 = _banner_row(m, 5)
    if row5 != "PUBLISH: EXPMMSZ 120  EXT-HI 0":
        problems.append("row 5 = %r, want the publication line" % row5)
    row6 = _banner_row(m, 6)
    if not row6.startswith("IDE: CANDIDATE MASK 01h"):
        problems.append("row 6 = %r, want the IDE candidate line" % row6)
    row7 = _banner_row(m, 7)
    if row7 != "HANDOFF: -> BIOS POST (BANK 7)":
        problems.append("row 7 = %r, want the hand-over line" % row7)
    for r in range(25):
        if "ROM SUM" in _banner_row(m, r):
            problems.append("row %d carries a ROM-sum line" % r)
            break
    ff = [e[2] for e in m.port_log
          if len(e) == 3 and e[0] == "out" and e[1] == 0x68]
    if 0x01 not in ff:
        problems.append("port 68h writes %s lack ATRSEL on (01h)"
                        % [hex(v) for v in ff])
    if 0x09 not in ff:
        problems.append("port 68h writes %s lack 200LINE on (09h)"
                        % [hex(v) for v in ff])
    if 0x07 not in ff:
        problems.append("port 68h writes %s lack FONTSEL on (07h)"
                        % [hex(v) for v in ff])
    elif 0x0F in ff and ff.index(0x07) > len(ff) - 1 - ff[::-1].index(0x0F):
        problems.append("FONTSEL on is written after the final DISP on")
    if m.byte(0x0401) != 120:
        problems.append("[0401h] EXPMMSZ = %d, want 120" % m.byte(0x0401))
    if m.byte(0x0597) != 0x84:
        problems.append("[0597h] = %02x, want 84h" % m.byte(0x0597))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "ITF verbose screen + publication at the hand-over match the specified form"


def case_itf_nosum(banks):
    """spec/itf/spec-itf.md section 9 (kaz's direction,
    2026-12-09): the ITF performs no runtime ROM-sum
    verification.  A bank 4 whose even/odd sums deliberately
    do not close (one inert padding byte flipped) still
    runs the phase to the hand-over: the window flips to
    the BIOS bank, EXPMMSZ is published, and no ROM SUM
    text appears on the check screen.  (The packaging
    convention itself is unchanged -- CORE-ITF-PACK still
    pins the shipped bank's sums.)"""
    err = need_banks(banks)
    if err:
        return "fail", err
    mutated = list(banks)
    b4 = bytearray(banks[4])
    b4[0x0100] ^= 0x5A
    if sum(b4[0::2]) % 256 == 0 and sum(b4[1::2]) % 256 == 0:
        return "fail", "the mutation did not break the bank sums"
    mutated[4] = bytes(b4)
    m = Machine(mutated, ext_mib=15)
    _run_to_handover(m)
    problems = []
    if m.window != 7:
        problems.append("window never flipped to the BIOS bank "
                        "(stopped=%r)" % (m.stopped,))
    if m.byte(0x0401) != 120:
        problems.append("[0401h] EXPMMSZ = %d, want 120" % m.byte(0x0401))
    for r in range(25):
        if "ROM SUM" in _banner_row(m, r):
            problems.append("row %d carries a ROM-sum line" % r)
            break
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "broken-sum bank 4 boots to the hand-over, no sum gate"


def case_itf_menu(banks):
    """spec/itf/spec-itf.md section 8: TAB during the ITF
    phase opens the boot menu; choosing 3 (IDE BOOT ONLY)
    publishes 2 at [04D0h] by the hand-over, and POST then
    skips the FD IPL attempt entirely -- the probe IPL on
    the FD never runs, no FD boot is recorded, and the boot
    falls through to BASIC.  ([04D0h] itself is consumed by
    POST and cleared with the work area, so it is asserted
    at the hand-over, on a separate machine run.)"""
    err = need_banks(banks)
    if err:
        return "fail", err
    keys = bytes([0x0F, 0x8F]) + bytes([0x03, 0x83]) * 200
    problems = []

    m = Machine(banks)
    m.kbd_rx += keys
    _run_to_handover(m)
    if m.byte(0x04D0) != 2:
        problems.append("at the hand-over [04D0h] = %d, want 2"
                        % m.byte(0x04D0))

    probe = build_probe_ipl()
    if probe is None:
        return "skip", "gcc-ia16 toolchain not available for the probe"
    sector = probe + bytes(1024 - len(probe))
    sector = sector[:510] + b"\x5a" + sector[511:]
    sector = sector[:1022] + b"\xa5" + sector[1023:]
    media = {"n": 3, "sectors": {(0, 0, 1): sector}}
    m = Machine(banks, media=media)
    m.stop_on_magic = True
    # TAB make/break, then a stream of '3' make/break pairs:
    # the phase's key polls drain some before the menu opens.
    m.kbd_rx += keys
    run_post(m)
    blk = m.uc.mem_read(RESULT_PHYS, 2)
    if struct.unpack_from("<H", blk, 0)[0] == 0xD00D:
        problems.append("probe IPL ran despite IDE BOOT ONLY")
    if m.stopped != "basic":
        problems.append("boot did not fall through to BASIC (stopped=%r)"
                        % (m.stopped,))
    if m.byte(0x0584) != 0:
        problems.append("[0584h] = %02x, want 00 (no FD boot recorded)"
                        % m.byte(0x0584))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "TAB menu: IDE BOOT ONLY published and honoured"


def case_itf_menu_ambient(banks):
    """spec/itf/spec-itf.md section 8 (regression, fork-
    measured 2026-12-09): the boot menu opens only on a TAB
    make code the key polls actually read.  The TAB-seen
    flag once lived in a C static inside the ROM image;
    this image runs with DS = 0, so the static was
    addressed at segment 0 plus its link offset -- free RAM
    whose power-on contents belong to the host.  With an
    IDE disk described by 9637/8/17 geometry globals the
    aliased cell read 1E75h at phase entry with zero
    keyboard bytes delivered, and the menu opened
    uninvited (and kept opening in kaz's launcher session).
    Here the free-RAM span such an alias lands in is filled
    with garbage and no keyboard byte is offered: the phase
    must still reach the hand-over, with the trigger cell
    [04D1h] clear and the boot request [04D0h] untouched."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ext_mib=15)
    m.uc.mem_write(0x2000, bytes([0x5A]) * 0x6000)
    _run_to_handover(m)
    problems = []
    if m.stopped != "handover":
        problems.append("phase never handed over (stopped=%r); "
                        "the menu opened without a TAB" % (m.stopped,))
    if m.byte(0x04D1) != 0:
        problems.append("[04D1h] TABSEEN = %02x, want 00" % m.byte(0x04D1))
    if m.byte(0x04D0) != 0:
        problems.append("[04D0h] BOOTREQ = %d, want 0 (menu never ran)"
                        % m.byte(0x04D0))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "garbage-filled free RAM, no keys: no menu, hand-over reached"


def case_post_banner(banks):
    """kaz's direction (2026-12-09): the POST banner must
    identify this BIOS as the project's clean-room
    implementation -- the product name with its version on
    row 0 and the copyright line on row 1.  The expected
    text is built from VERSION, the single source of truth;
    tools/bump_version.py keeps BIOS_VERSION in
    src/bios/bios.h in step with it."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks)
    run_post(m)
    problems = []
    row0 = _banner_row(m, 8)
    if row0 != BIOS_BANNER_ROW0:
        problems.append("banner row 8 = %r, want the name + version line"
                        % row0)
    # The banner must also survive the BASIC cold start at
    # word level.  The renderer reads each text cell as a
    # whole word; a nonzero high byte decodes as a wide
    # glyph and eats the character beside it.  The cold
    # start probes the text-VRAM segment for writability
    # with a test byte in the high half of cell (0,0) --
    # the probe must restore what it found there, or the
    # leading "PC" of the banner breaks.  Run the cold
    # start to its files prompt and re-check row 8.
    m.run(0xE800, 0x0000, budget=200000)
    if "How many files" not in _screen_text(m):
        problems.append("BASIC cold start did not reach the files prompt")
    if m.word(0xA0000 + 8 * 160) != 0x004D:
        problems.append("banner cell (8,0) = %04x after the BASIC cold "
                        "start, want 004d" % m.word(0xA0000 + 8 * 160))
    for i in range(80):
        w = m.word(0xA0000 + 8 * 160 + i * 2)
        if w >> 8:
            problems.append("banner row 8 cell %d = %04x after the BASIC "
                            "cold start, want a clear high byte" % (i, w))
            break
    row0 = _banner_row(m, 8)
    if row0 != BIOS_BANNER_ROW0:
        problems.append("banner row 8 after the BASIC cold start = %r"
                        % row0)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "banner row 8 = %r, intact through the BASIC cold start" % row0



def case_fd_cl_seek_read(banks):
    """spec-1b-fdd.md, Transfers: a transfer addresses CL as
    the ID cylinder unconditionally; the 10h modifier only
    pre-seeks.  The core searches the track the FDC is
    positioned on (the SEEK target plus the command's head
    select), so after a SEEK to cylinder 1 a READ naming
    CL=0 -- whose home track is not the addressed slot --
    keeps the not-found error even though the ID exists in
    the image; the 10h form pre-seeks to CL and delivers
    its sector.  (The NP-line behaviour, directed
    2026-12-18; measurement queue item 4.)"""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    # Mounted after POST (the _fd_machine convention, as in
    # CORE-FD-N1-WALK): a patterned first sector present
    # during POST would be far-called by fd_try_ipl.
    p0 = bytes([0xC0]) * 1024
    p1 = bytes([0xC1]) * 1024
    m.fdc.media = {"n": 3, "sectors": {(0, 0, 1): p0, (1, 0, 1): p1}}
    m.fdc.reset()
    got_ah, cf, _ = _fdx(m, 0x10, al=0x90, bx=0, cx=0x0001, dx=0x0000)
    if got_ah != 0 or cf != 0:
        return "fail", "SEEK CL=1 AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got_ah != 0xD0 or cf != 1:
        return "fail", "READ CL=0 AH=%02x CF=%d, want D0/1 " \
            "(the CL=0 ID is outside the addressed slot)" % (got_ah, cf)
    got_ah, cf, _ = _fdx(m, 0x16, al=0x90, bx=1024, cx=0x0301, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ with 10h CL=1 AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != p1:
        return "fail", "READ with 10h did not deliver the CL=1 sector"
    return "pass", "SEEK to 1, then a no-10h READ naming CL=0 " \
        "keeps the not-found error (outside the slot); the " \
        "10h form pre-seeks to CL and delivers its sector"


def case_fd_pos_seek(banks):
    """spec-1b-fdd.md, Transfers: SEEK (AH=10h) and
    RECALIBRATE still update the recorded unit cylinder
    (05F6h).  A transfer addresses CL as the ID cylinder,
    but the core searches the track the FDC is positioned
    on: after a SEEK to cylinder 2 a READ naming CL=0 keeps
    the not-found error, while after RECALIBRATE -- which
    leaves the seek position stale -- the first transfer
    re-syncs the position from CL and delivers its sector
    (the NP-line FDC rule, directed 2026-12-18;
    measurement queue item 4)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    p0 = bytes([0x11]) * 1024
    p2 = bytes([0x22]) * 1024
    media = {"n": 3, "sectors": {(0, 0, 1): p0, (2, 0, 1): p2}}
    m = Machine(banks, media=None)
    run_post(m)
    m.fdc.media = media
    got_ah, cf, _ = _fdx(m, 0x10, al=0x90, bx=0, cx=0x0002, dx=0x0000)
    if got_ah != 0 or cf != 0:
        return "fail", "SEEK AH=%02x CF=%d, want 00/0" % (got_ah, cf)
    if m.byte(0x05F6) != 2:
        return "fail", "SEEK did not record cylinder 2 (05F6h=%02x)" % \
            m.byte(0x05F6)
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got_ah != 0xD0 or cf != 1:
        return "fail", "READ after SEEK AH=%02x CF=%d, want D0/1 " \
            "(CL=0 is outside the addressed slot)" % (got_ah, cf)
    got_ah, cf, _ = _fdx(m, 0x07, al=0x90, bx=0, cx=0x0000, dx=0x0000)
    if got_ah != 0 or cf != 0:
        return "fail", "RECALIBRATE AH=%02x CF=%d" % (got_ah, cf)
    if m.byte(0x05F6) != 0:
        return "fail", "RECALIBRATE did not reset the recorded " \
            "cylinder (05F6h=%02x)" % m.byte(0x05F6)
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0302, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ CL=2 AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != p2:
        return "fail", "READ did not deliver the CL=2 sector"
    return "pass", "SEEK/RECAL update the recorded cylinder; " \
        "transfers search the positioned slot, re-syncing " \
        "from CL after RECALIBRATE"


def case_fd_head_xor(banks):
    """spec-1b-fdd.md, Common inputs: AL bit 2 (04h) XORs the
    issued head select (DH XOR 1) -- the physical head the
    core's track slot is taken from.  The ID H a transfer
    names stays DH itself (the NP-line split: biosfd_setchrn
    takes DH raw; the prologue's head select folds AL bit 2
    in).  With DH=1 the two AL forms address the two slots
    of the positioned cylinder; flipping the select to the
    slot that holds no ID H=1 keeps the not-found error."""
    err = need_banks(banks)
    if err:
        return "fail", err
    h0 = b"\xeb\xfe" + bytes([0xAA]) * 1022
    h1 = bytes([0xBB]) * 1024
    media = {"n": 3, "sectors": {(0, 0, 1): h0, (0, 1, 1): h1}}
    m = Machine(banks, media=media)
    run_post(m)
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0001)
    if got_ah != 0 or cf != 0:
        return "fail", "READ AL=90h DH=0 AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != h0:
        return "fail", "AL=90h DH=0 did not deliver the (0,0) sector"
    got_ah, cf, _ = _fdx(m, 0x06, al=0x90, bx=1024, cx=0x0300, dx=0x0101)
    if got_ah != 0 or cf != 0:
        return "fail", "READ AL=90h DH=1 AH=%02x CF=%d" % (got_ah, cf)
    if bytes(m.uc.mem_read(0x3000 * 16, 1024)) != h1:
        return "fail", "AL=90h DH=1 did not deliver the (0,1) sector"
    got_ah, cf, _ = _fdx(m, 0x06, al=0x94, bx=1024, cx=0x0300, dx=0x0101)
    if got_ah != 0xD0 or cf != 1:
        return "fail", "READ AL=94h DH=1 AH=%02x CF=%d, want D0/1 " \
            "(the flipped select addresses the (0,0) slot, " \
            "which holds no ID H=1)" % (got_ah, cf)
    return "pass", "AL bit 2 XORs the issued head select; " \
        "the ID H stays DH"


def case_fd_mode144(banks):
    """spec-1b-fdd.md, The 1-MiB FDC interface: AL=3xh selects
    1.44 MB mode via port 4BEh (bit 4 enable + bit 0 mode), while
    AL=9xh clears bit 0."""
    m, err = _fd_machine(banks)
    if err:
        return "fail", err
    del m.port_log[:]
    got_ah, cf, _ = _fdx(m, 0x04, al=0x30)
    if got_ah == 0x40 or cf != 0:
        return "fail", "SENSE AL=30h AH=%02x CF=%d" % (got_ah, cf)
    outs30 = [e[2] for e in m.port_log if e[0] == "out" and e[1] == 0x4BE]
    if not any((v & 0x11) == 0x11 for v in outs30):
        return "fail", "AL=30h did not enable 1.44 MB mode on 4BEh (saw %s)" % outs30
    del m.port_log[:]
    _fdx(m, 0x04, al=0x90)
    outs90 = [e[2] for e in m.port_log if e[0] == "out" and e[1] == 0x4BE]
    if not any((v & 0x11) == 0x10 for v in outs90):
        return "fail", "AL=90h did not clear 1.44 MB mode on 4BEh (saw %s)" % outs90
    return "pass", "4BEh 1.44 MB mode bit set for AL=3xh and cleared for AL=9xh"


def case_int1f_noop(banks):
    """INT 1Fh AH=CDh (spec/bios/spec-1f-cd.md): for AH values
    outside the provided set {90h, 91h, 93h, CEh} the
    function's whole contract is a no-op return with CF
    forced to 0.  The probe enters with CF set and checks it
    after the call."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    seg, off = 0x0800, 0x0100
    code = bytes([0xB4, 0xCD,        # mov ah, 0cdh
                  0xF9,              # stc
                  0xCD, 0x1F,        # int 1fh
                  0xF4])             # hlt
    m.uc.mem_write(seg * 16 + off, code)
    m.stop_addrs = {seg * 16 + off + len(code) - 1}
    m.run(seg, off)
    m.stop_addrs = set()
    if m.stopped is None:
        return "fail", "probe did not reach the halt after INT 1Fh"
    cf = m.uc.reg_read(UC_X86_REG_EFLAGS) & 1
    if cf:
        return "fail", "CF still set after INT 1Fh AH=CDh, want forced to 0"
    return "pass", "INT 1Fh AH=CDh returned with CF=0 (entered with CF set)"


def _int1f_probe(m, regs):
    """Run a probe that enters INT 1Fh with CF set (STC), so a
    forced-carry contract is what gets measured; return the
    exit CF, or None when the probe never reached its halt."""
    seg, off = 0x0800, 0x0100
    code = bytes([0xF9,              # stc
                  0xCD, 0x1F,        # int 1fh
                  0xF4])             # hlt
    m.uc.mem_write(seg * 16 + off, code)
    for reg, val in regs.items():
        m.uc.reg_write(reg, val)
    m.stop_addrs = {seg * 16 + off + len(code) - 1}
    m.run(seg, off)
    m.stop_addrs = set()
    if m.stopped is None:
        return None
    return m.uc.reg_read(UC_X86_REG_EFLAGS) & 1


def _int1f_table(m, sbase, slim, dbase, dlim):
    """Write the INT 1Fh AH=90h descriptor table at 0800:0200
    (source descriptor at +10h, destination at +18h) and
    return the ES/BX register values addressing it."""
    tbl = bytearray(0x20)
    struct.pack_into("<H", tbl, 0x10, slim)
    struct.pack_into("<H", tbl, 0x12, sbase & 0xFFFF)
    tbl[0x14] = (sbase >> 16) & 0xFF
    tbl[0x15] = 0x93
    struct.pack_into("<H", tbl, 0x18, dlim)
    struct.pack_into("<H", tbl, 0x1A, dbase & 0xFFFF)
    tbl[0x1C] = (dbase >> 16) & 0xFF
    tbl[0x1D] = 0x93
    m.uc.mem_write(0x8200, bytes(tbl))
    return {UC_X86_REG_ES: 0x0800, UC_X86_REG_BX: 0x0200}


def case_int1f_move_low(banks):
    """INT 1Fh AH=90h (spec/bios/spec-1f-90.md): a move inside
    conventional memory copies CX bytes from source base + SI
    to destination base + DI, returns CF=0 and preserves the
    caller's registers."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    src = bytes((i * 7 + 3) & 0xFF for i in range(0x100))
    m.uc.mem_write(0x30000, src)
    m.uc.mem_write(0x50000, bytes(0x100))
    regs = _int1f_table(m, 0x30000, 0xFFFF, 0x50000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0x10,
                 UC_X86_REG_DI: 0x20, UC_X86_REG_CX: 0x40,
                 UC_X86_REG_DX: 0x1234})
    cf = _int1f_probe(m, regs)
    if cf is None:
        return "fail", "probe did not reach the halt after INT 1Fh"
    problems = []
    if cf:
        problems.append("CF set after a valid move")
    if bytes(m.uc.mem_read(0x50020, 0x40)) != src[0x10:0x50]:
        problems.append("destination bytes differ from source[10h..50h]")
    if m.uc.mem_read(0x50000, 1)[0] != 0:
        problems.append("destination before DI was written")
    for reg, want, name in ((UC_X86_REG_AX, 0x9000, "AX"),
                            (UC_X86_REG_BX, 0x0200, "BX"),
                            (UC_X86_REG_CX, 0x0040, "CX"),
                            (UC_X86_REG_DX, 0x1234, "DX"),
                            (UC_X86_REG_SI, 0x0010, "SI"),
                            (UC_X86_REG_DI, 0x0020, "DI"),
                            (UC_X86_REG_ES, 0x0800, "ES")):
        if m.uc.reg_read(reg) != want:
            problems.append("%s not preserved (got %04x)" %
                            (name, m.uc.reg_read(reg)))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=90h copied 40h bytes low->low, CF=0, registers preserved"


def case_int1f_move_ext(banks):
    """INT 1Fh AH=90h (spec/bios/spec-1f-90.md): a move into
    extended memory releases A20 for the copy -- the bytes
    land above 1 MiB rather than wrapping into conventional
    memory -- and leaves A20 masked on exit."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, ext_mib=15)
    run_post(m)
    del m.port_log[:]
    src = bytes((i * 5 + 1) & 0xFF for i in range(0x100))
    m.uc.mem_write(0x30000, src)
    m.uc.mem_write(0x20000, b"\xEE" * 0x100)
    m.uc.mem_write(0x120000, bytes(0x100))
    regs = _int1f_table(m, 0x30000, 0xFFFF, 0x120000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0,
                 UC_X86_REG_DI: 0, UC_X86_REG_CX: 0x100})
    cf = _int1f_probe(m, regs)
    if cf is None:
        return "fail", "probe did not reach the halt after INT 1Fh"
    problems = []
    if cf:
        problems.append("CF set after a valid extended move")
    if bytes(m.uc.mem_read(0x120000, 0x100)) != src:
        problems.append("bytes at 120000h differ from the source")
    if bytes(m.uc.mem_read(0x20000, 0x100)) != b"\xEE" * 0x100:
        problems.append("the copy wrapped into 020000h (A20 never released)")
    if m.a20_open:
        problems.append("A20 left open after the move")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=90h copied 100h bytes to 120000h, A20 masked on exit"


def case_int1f_move_wrap(banks):
    """INT 1Fh AH=90h (spec/bios/spec-1f-90.md): CX=0 moves
    65536 bytes and the 16-bit offsets wrap at the descriptor
    boundary -- with SI=8000h the second half of the copy
    comes from offset 0."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    src = bytes(i & 0xFF for i in range(0x10000))
    m.uc.mem_write(0x30000, src)
    m.uc.mem_write(0x50000, bytes(0x10000))
    regs = _int1f_table(m, 0x30000, 0xFFFF, 0x50000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0x8000,
                 UC_X86_REG_DI: 0, UC_X86_REG_CX: 0})
    cf = _int1f_probe(m, regs)
    if cf is None:
        return "fail", "probe did not reach the halt after INT 1Fh"
    problems = []
    if cf:
        problems.append("CF set after the 64 KiB wrap move")
    want = src[0x8000:] + src[:0x8000]
    if bytes(m.uc.mem_read(0x50000, 0x10000)) != want:
        problems.append("destination is not the source rotated by 8000h")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=90h CX=0 moved 65536 bytes with offset wrap, CF=0"


def case_int1f_move_limit(banks):
    """INT 1Fh AH=90h (spec/bios/spec-1f-90.md): an offset
    beyond its descriptor limit fails before any byte moves
    (CF=1); a count that crosses a limit copies only the
    in-limit prefix and then fails (CF=1)."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    src = bytes((i * 3 + 2) & 0xFF for i in range(0x100))
    m.uc.mem_write(0x30000, src)
    problems = []
    # (a) SI beyond the source limit: nothing moves.
    m.uc.mem_write(0x50000, b"\xDD" * 0x100)
    regs = _int1f_table(m, 0x30000, 0x00FF, 0x50000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0x0200,
                 UC_X86_REG_DI: 0, UC_X86_REG_CX: 0x10})
    cf = _int1f_probe(m, regs)
    if cf is None:
        return "fail", "probe (a) did not reach the halt"
    if not cf:
        problems.append("(a) SI beyond limit returned CF=0")
    if bytes(m.uc.mem_read(0x50000, 0x100)) != b"\xDD" * 0x100:
        problems.append("(a) destination written despite the bad offset")
    # (b) count crossing the source limit: 10h bytes fit.
    m.uc.mem_write(0x50000, b"\xDD" * 0x100)
    regs = _int1f_table(m, 0x30000, 0x00FF, 0x50000, 0x00FF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0x00F0,
                 UC_X86_REG_DI: 0, UC_X86_REG_CX: 0x40})
    cf = _int1f_probe(m, regs)
    if cf is None:
        return "fail", "probe (b) did not reach the halt"
    if not cf:
        problems.append("(b) limit-crossing move returned CF=0")
    if bytes(m.uc.mem_read(0x50000, 0x10)) != src[0xF0:0x100]:
        problems.append("(b) in-limit prefix was not copied")
    if m.uc.mem_read(0x50010, 1)[0] != 0xDD:
        problems.append("(b) copy ran past the source limit")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=90h limit violations return CF=1 (prefix-only on crossing)"


def case_int1f_shallow_stack(banks):
    """INT 1Fh AH=90h on the POST hand-off stack
    (spec/bios/spec-1f-90.md, "Stack contract"): the
    FreeDOS(98) kernel's SYSINIT calls the block move while
    still running on the inherited stack SS:SP = 0000:0400,
    directly above the IVT page.  The handler must run on its
    own private stack in the work-area slack: the caller's
    stack may see only the CPU interrupt frame plus eight
    transient bytes, the IVT -- in particular the DCh/DDh
    slots, planted here with the handler addresses the
    FreeDOS kernel itself installs (fork-measured
    2026-12-09) -- must be byte-identical afterwards (below
    the interrupt frame and the trampoline's eight
    transient bytes), and the private stack must stay inside
    its claimed bounds (no writes in the level-1 reserve
    0600h-0657h / 065Ah-0679h; the only low cells a level-0
    call may touch are INT1F_DEPTH at 05FCh and the GDTR
    slot at 067Ah)."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    # Plant the DOS-installed vectors in the IVT top region:
    # a sentinel pattern for C0h-FFh, with the real FreeDOS
    # kernel handler addresses in the DCh/DDh slots.
    ivt = bytearray(m.uc.mem_read(0, 0x400))
    for v in range(0xC0, 0x100):
        struct.pack_into("<HH", ivt, v * 4, 0xA500 + v, 0x5A00 + v)
    struct.pack_into("<HH", ivt, 0xDC * 4, 0x1A21, 0x038B)
    struct.pack_into("<HH", ivt, 0xDD * 4, 0x2702, 0x0060)
    m.uc.mem_write(0, bytes(ivt))
    ivt_before = bytes(m.uc.mem_read(0, 0x400))
    violations = []
    def hook(uc, access, address, size, value, user):
        if (0x600 <= address < 0x700) or (0xA1E00 <= address < 0xA1F00):
            violations.append(address)
    m.uc.hook_add(UC_HOOK_MEM_WRITE, hook)
    src = bytes((i * 7 + 3) & 0xFF for i in range(0x100))
    m.uc.mem_write(0x30000, src)
    m.uc.mem_write(0x50000, bytes(0x100))
    regs = _int1f_table(m, 0x30000, 0xFFFF, 0x50000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0x10,
                 UC_X86_REG_DI: 0x20, UC_X86_REG_CX: 0x40,
                 UC_X86_REG_SS: 0x0000, UC_X86_REG_SP: 0x0400,
                 UC_X86_REG_DS: 0x4321})
    cf = _int1f_probe(m, regs)
    if cf is None:
        return "fail", "probe did not reach the halt after INT 1Fh"
    problems = []
    if cf:
        problems.append("CF set after a valid move")
    if bytes(m.uc.mem_read(0x50020, 0x40)) != src[0x10:0x50]:
        problems.append("destination bytes differ from source[10h..50h]")
    if m.uc.reg_read(UC_X86_REG_SS) != 0 or             m.uc.reg_read(UC_X86_REG_SP) != 0x0400:
        problems.append("SS:SP not restored (got %04x:%04x)"
                        % (m.uc.reg_read(UC_X86_REG_SS),
                           m.uc.reg_read(UC_X86_REG_SP)))
    ivt_after = bytes(m.uc.mem_read(0, 0x400))
    # Exempt the CPU interrupt frame (03FAh-03FFh) and the
    # trampoline's eight transient stage-1/2 bytes
    # (03F2h-03F9h): the contract is that nothing below
    # them changes.
    diffs = [i for i in range(0x3F2) if ivt_before[i] != ivt_after[i]]
    if diffs:
        problems.append("IVT bytes changed at %s (DCh/DDh slots at "
                        "0370h-0377h)" % ", ".join("%03x" % i
                                                   for i in diffs[:6]))
    if violations:
        problems.append("writes outside the INT 1Fh private-stack "
                        "claim at %s" % ", ".join("%04x" % a
                                                  for a in violations[:6]))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH=90h on SS:SP=0000:0400 moved 40h bytes, IVT "         "byte-identical (DCh/DDh intact), private stack in bounds"


def case_int1f_shared_stack(banks):
    """INT 1Fh AH=90h called while already on the shared BIOS stack
    (for example from an FD/IDE/SASI service) keeps using the live
    stack instead of resetting SP to the fixed 0A1C0:0400 top.  A
    caller frame planted above the caller's SP must survive the call,
    and SP must return to its original value."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    uc = m.uc
    src = bytes((i * 7 + 3) & 0xFF for i in range(0x100))
    uc.mem_write(0x30000, src)
    uc.mem_write(0x50000, bytes(0x100))
    regs = _int1f_table(m, 0x30000, 0xFFFF, 0x50000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0,
                 UC_X86_REG_DI: 0, UC_X86_REG_CX: 0x100,
                 UC_X86_REG_SS: 0x0A1C0, UC_X86_REG_SP: 0x0380})
    base = 0x0A1C0 * 16
    sentinel = bytes((i * 13 + 5) & 0xFF for i in range(0x80))
    uc.mem_write(base + 0x0380, sentinel)
    spills = []

    def hook(uc_, access, address, size, value, user):
        if base + 0x0380 <= address < base + 0x0400:
            spills.append(address)

    h = uc.hook_add(UC_HOOK_MEM_WRITE, hook)
    cf = _int1f_probe(m, regs)
    uc.hook_del(h)
    if cf is None:
        return "fail", "probe did not reach the halt after INT 1Fh"
    problems = []
    if cf:
        problems.append("CF set after a valid move")
    if bytes(uc.mem_read(0x50000, 0x100)) != src:
        problems.append("moved bytes differ from source")
    if (uc.reg_read(UC_X86_REG_SS) != 0x0A1C0 or
            uc.reg_read(UC_X86_REG_SP) != 0x0380):
        problems.append("SS:SP not restored to 0A1C0:0380 (got %04x:%04x)"
                        % (uc.reg_read(UC_X86_REG_SS),
                           uc.reg_read(UC_X86_REG_SP)))
    if bytes(uc.mem_read(base + 0x0380, len(sentinel))) != sentinel:
        problems.append("caller stack above SP was overwritten "
                        "(resetting SP to the fixed top?)")
    if spills:
        problems.append("writes at %s above the caller's SP"
                        % ", ".join("%05x" % a for a in spills[:6]))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", ("shared-stack AH=90h stayed on the live stack, "
                    "SP restored, caller frame intact")


def case_int1f_nested(banks):
    """INT 1Fh AH=90h re-entrancy (spec/bios/spec-1f-90.md,
    "Re-entrancy requirement"): a nested AH=90h issued while
    an outer AH=90h is still in progress must not destroy
    the outer call's saved state or its live private-stack
    frames.  The harness drives the nesting synthetically:
    a write hook stops the outer copy mid-loop -- GDTR
    already switched to the service GDT, the level-0 frames
    live -- the full CPU context is saved, an
    independent second AH=90h runs to completion on a
    different caller stack, the context is restored and
    the outer copy resumes.  Both moves must land with
    CF=0, the outer caller's registers and IF must survive,
    the nested call must run on the level-1 stack (writes
    in 0600h-0679h, none in the level-0 range 0680h-06FFh),
    INT1F_DEPTH must be 1 while the outer call is suspended
    and 0 at the end, and the caller's GDTR must be intact
    after the pair.  A genuine synchronous re-entry (a V86
    monitor faulting inside the copy and calling the
    service itself) cannot be reproduced in the harness;
    this snapshot drive is the closest synthetic form, and
    it is fatal to a single-slot save design: the nested
    call overwrites the outer call's saved SS:SP and resets
    its stack pointer over the live frames, so the resumed
    outer call cannot complete."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    uc = m.uc
    problems = []

    # Outer move: 100h bytes 30000h -> 50000h, caller stack
    # 0900:8000.  The probe enters with STI + STC, so the
    # caller's IF preservation is measured, not assumed.
    src = bytes((i * 7 + 3) & 0xFF for i in range(0x100))
    uc.mem_write(0x30000, src)
    uc.mem_write(0x50000, bytes(0x100))
    regs = _int1f_table(m, 0x30000, 0xFFFF, 0x50000, 0xFFFF)
    regs.update({UC_X86_REG_AX: 0x9000, UC_X86_REG_SI: 0,
                 UC_X86_REG_DI: 0, UC_X86_REG_CX: 0x100,
                 UC_X86_REG_SS: 0x0900, UC_X86_REG_SP: 0x8000})
    gdtr_before = uc.reg_read(UC_X86_REG_GDTR)

    phase = ["outer"]
    mid = {"hit": False}
    region_writes = []      # (phase, address) inside [0600h, 0700h) or [A1C00h, A2000h)
    def hook(uc_, access, address, size, value, user):
        if (0x600 <= address < 0x700) or (0xA1C00 <= address < 0xA2000):
            region_writes.append((phase[0], address))
        if (phase[0] == "outer" and address == 0x50010
                and not mid["hit"]):
            mid["hit"] = True
            uc_.emu_stop()
    uc.hook_add(UC_HOOK_MEM_WRITE, hook)

    seg, off = 0x0800, 0x0100
    code = bytes([0xFB,              # sti
                  0xF9,              # stc
                  0xCD, 0x1F,        # int 1fh
                  0xF4])             # hlt
    uc.mem_write(seg * 16 + off, code)
    for reg, val in regs.items():
        uc.reg_write(reg, val)
    hlt_addr = seg * 16 + off + len(code) - 1
    m.stop_addrs = {hlt_addr}
    m.run(seg, off)
    m.stop_addrs = set()
    if not mid["hit"]:
        return "fail", "outer copy never reached its midpoint"

    # Full CPU context save: a register-by-register
    # snapshot cannot represent the segment descriptor
    # caches -- the copy engine's unreal-mode FS (selector
    # 8, cache base 0) among them; restoring FS by selector
    # alone resets its base to 8*16 and corrupts the resumed
    # copy in the harness regardless of the BIOS.  The
    # context save/restore carries the caches, so the drive
    # below tests the BIOS, not the snapshot mechanism.
    ctx = uc.context_save()
    snap_gdtr = uc.reg_read(UC_X86_REG_GDTR)
    snap_cs = uc.reg_read(UC_X86_REG_CS)
    snap_ip = uc.reg_read(UC_X86_REG_EIP) & 0xFFFF

    # Nested move: 20h bytes 40000h -> 60000h, its own
    # descriptor table at 0800:0400, caller stack 0900:7000.
    nsrc = bytes((i * 3 + 0x41) & 0xFF for i in range(0x20))
    uc.mem_write(0x40000, nsrc)
    uc.mem_write(0x60000, b"\xCC" * 0x20)
    tbl = bytearray(0x20)
    struct.pack_into("<H", tbl, 0x10, 0xFFFF)
    struct.pack_into("<H", tbl, 0x12, 0x0000)
    tbl[0x14] = 0x04            # source base 040000h
    tbl[0x15] = 0x93
    struct.pack_into("<H", tbl, 0x18, 0xFFFF)
    struct.pack_into("<H", tbl, 0x1A, 0x0000)
    tbl[0x1C] = 0x06            # destination base 060000h
    tbl[0x1D] = 0x93
    uc.mem_write(0x8400, bytes(tbl))
    for reg, val in ((UC_X86_REG_AX, 0x9000),
                     (UC_X86_REG_ES, 0x0800),
                     (UC_X86_REG_BX, 0x0400),
                     (UC_X86_REG_SI, 0), (UC_X86_REG_DI, 0),
                     (UC_X86_REG_CX, 0x20),
                     (UC_X86_REG_SS, 0x0900),
                     (UC_X86_REG_SP, 0x7000)):
        uc.reg_write(reg, val)
    phase[0] = "nested"
    m.stopped = None
    m.stop_addrs = {hlt_addr}
    m.run(seg, off)
    m.stop_addrs = set()
    if m.stopped != hlt_addr:
        return "fail", "nested call did not reach the halt"
    if uc.reg_read(UC_X86_REG_EFLAGS) & 1:
        problems.append("nested call returned CF=1")
    if bytes(uc.mem_read(0x60000, 0x20)) != nsrc:
        problems.append("nested move bytes differ")
    if struct.unpack("<H", uc.mem_read(0x5FC, 2))[0] != 1:
        problems.append("INT1F_DEPTH not 1 with the outer call "
                        "still in progress")
    if uc.reg_read(UC_X86_REG_GDTR) != snap_gdtr:
        problems.append("GDTR changed across the nested call "
                        "(outer copy would resume under a wrong GDT)")

    # Restore the outer CPU context and resume the copy.
    uc.context_restore(ctx)
    phase[0] = "resume"
    m.stopped = None
    m.stop_addrs = {hlt_addr}
    m.run(snap_cs, snap_ip)
    m.stop_addrs = set()
    if m.stopped != hlt_addr:
        problems.append("outer call did not reach the halt "
                        "after the resume")
    else:
        if uc.reg_read(UC_X86_REG_EFLAGS) & 1:
            problems.append("outer call returned CF=1")
        if not (uc.reg_read(UC_X86_REG_EFLAGS) >> 9) & 1:
            problems.append("outer caller's IF not preserved "
                            "(probe entered with IF=1)")
    if bytes(uc.mem_read(0x50000, 0x100)) != src:
        problems.append("outer move bytes differ after the "
                        "nested call")
    if (uc.reg_read(UC_X86_REG_SS) != 0x0900
            or uc.reg_read(UC_X86_REG_SP) != 0x8000):
        problems.append("outer SS:SP not restored (got %04x:%04x)"
                        % (uc.reg_read(UC_X86_REG_SS),
                           uc.reg_read(UC_X86_REG_SP)))
    if uc.reg_read(UC_X86_REG_AX) != 0x9000:
        problems.append("outer AX not preserved")
    if struct.unpack("<H", uc.mem_read(0x5FC, 2))[0] != 0:
        problems.append("INT1F_DEPTH not back to 0")
    if uc.reg_read(UC_X86_REG_GDTR) != gdtr_before:
        problems.append("caller's GDTR not restored after the "
                        "outer call")

    # Region discipline: nothing may touch MS-DOS IO.SYS (0600h-06FFh);
    # the outer call (both phases) stays out of the level-1 stack
    # (A1E00h-A1EFFh); the nested call stays out of the level-0 stack
    # (A1F00h-A1FFFh) and uses level 1.
    for ph, addr in region_writes:
        if 0x600 <= addr < 0x700:
            problems.append("%s phase clobbered low RAM (IO.SYS) at %04x"
                            % (ph, addr))
            break
    for ph, addr in region_writes:
        if ph in ("outer", "resume"):
            if 0xA1E00 <= addr < 0xA1F00:
                problems.append("%s phase wrote the level-1 "
                                "reserve at %05x" % (ph, addr))
                break
    for ph, addr in region_writes:
        if ph == "nested" and 0xA1F00 <= addr < 0xA2000:
            problems.append("nested call wrote the level-0 "
                            "stack at %05x" % addr)
            break
    if not any(ph == "nested" and 0xA1E00 <= a < 0xA1F00
               for ph, a in region_writes):
        problems.append("nested call never used the level-1 stack")
    floor0 = min([a for ph, a in region_writes
                  if ph != "nested" and 0xA1F00 <= a < 0xA2000]
                 or [0xA2000])
    floor1 = min([a for ph, a in region_writes
                  if ph == "nested" and 0xA1E00 <= a < 0xA1F00]
                 or [0xA1F00])
    if problems:
        return "fail", "; ".join(problems)
    return "pass", ("nested AH=90h inside a suspended AH=90h: "
                    "both moves landed, outer state intact, "
                    "level floors %04x / %04x" % (floor0, floor1))


def case_int1f_dispatch(banks):
    """INT 1Fh dispatch (spec/bios/spec-1f-cd.md): every AH
    other than 90h is a no-op that forces CF=0 -- the hook
    acknowledgements (80h-8Fh), the provided-but-unmeasured
    functions (91h, 93h, CEh) and values below 80h alike."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah in (0x10, 0x85, 0x91, 0x93, 0x9A, 0xCE):
        cf = _int1f_probe(m, {UC_X86_REG_AX: ah << 8})
        if cf is None:
            return "fail", "probe for AH=%02x did not reach the halt" % ah
        if cf:
            problems.append("AH=%02xh returned with CF set" % ah)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "INT 1Fh AH in {10,85,91,93,9A,CE} all return CF=0"


def case_fd_ipl_snapshot(banks):
    """Record-only companion to CORE-IPL-HANDOFF
    (spec/bios/spec-fd-ipl.md): the same probe IPL, reporting
    the full entry state -- including the class-dependent
    leftovers the asserted case must not assert -- and
    comparing it against nothing."""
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
    return "record", ("CS:IP=%04x:0000 DS=%04x ES=%04x SS:SP=%04x:%04x "
                      "AX=%04x BX=%04x CX=%04x DX=%04x SI=%04x DI=%04x "
                      "BP=%04x IF=%d [0584]=%02x"
                      % (st["CS"], st["DS"], st["ES"], st["SS"], st["SP"],
                         st["AX"], st["BX"], st["CX"], st["DX"], st["SI"],
                         st["DI"], st["BP"], 1 if st["FLAGS"] & 0x200 else 0,
                         blk[0x1C]))


# ---------------------------------------------------------------- graphics
# INT 18h AH=40h-4Ah (spec/bios/spec-18-40.md .. spec-18-4a.md;
# contracts settled 2026-12-04).  The UCW sits at DS:BX in caller
# RAM, the pattern/read buffers in ES; the planes are plain RAM in
# the 1 MiB map (spec/memory-map.md).

GFX_UCW_SEG = 0x2000
GFX_UCW_OFF = 0x0100
GFX_BUF_SEG = 0x3000
GFX_PLANES = (0xA8000, 0xB0000, 0xB8000)
_GFX_REGS = [(UC_X86_REG_AX, "AX"), (UC_X86_REG_BX, "BX"),
             (UC_X86_REG_CX, "CX"), (UC_X86_REG_DX, "DX"),
             (UC_X86_REG_SI, "SI"), (UC_X86_REG_DI, "DI"),
             (UC_X86_REG_BP, "BP"), (UC_X86_REG_DS, "DS"),
             (UC_X86_REG_ES, "ES")]


def _gfx_machine(banks):
    err = need_banks(banks)
    if err:
        return None, err
    m = Machine(banks, media=None)
    run_post(m)
    del m.port_log[:]
    return m, None


def _gfx_w8(m, off, val):
    m.uc.mem_write(GFX_UCW_SEG * 16 + GFX_UCW_OFF + off,
                   bytes([val & 0xFF]))


def _gfx_w16(m, off, val):
    m.uc.mem_write(GFX_UCW_SEG * 16 + GFX_UCW_OFF + off,
                   struct.pack("<H", val & 0xFFFF))


def _gfx_call(m, ah, ch=None):
    """Invoke INT 18h AH=ah with DS:BX at the UCW and sentinel
    values elsewhere; returns the entry register set."""
    seg, off = ivt(m, 0x18)
    regs = {UC_X86_REG_AX: (ah << 8) | 0xA5,
            UC_X86_REG_BX: GFX_UCW_OFF,
            UC_X86_REG_CX: 0xC3C3,
            UC_X86_REG_DX: 0xD4D4,
            UC_X86_REG_SI: 0x5151,
            UC_X86_REG_DI: 0xD1D1,
            UC_X86_REG_BP: 0xB9B9,
            UC_X86_REG_DS: GFX_UCW_SEG,
            UC_X86_REG_ES: GFX_BUF_SEG}
    if ch is not None:
        regs[UC_X86_REG_CX] = (ch << 8) | 0xC3
    m.invoke(seg, off, regs=regs)
    return regs


def _gfx_preserved(m, before):
    for reg, name in _GFX_REGS:
        got = m.uc.reg_read(reg)
        if got != before[reg]:
            return "%s = %04x, want preserved %04x" % (name, got,
                                                       before[reg])
    return None


def _gfx_outs(m, ports):
    return [(e[1], e[2]) for e in m.port_log
            if e[0] == "out" and e[1] in ports]


def _gfx_fill_planes(m, vals):
    for phys, val in zip(GFX_PLANES, vals):
        m.uc.mem_write(phys, bytes([val]) * 0x8000)


def _gfx_dot(m, plane, x, y):
    b = m.byte(GFX_PLANES[plane] + y * 80 + (x >> 3))
    return (b >> (7 - (x & 7))) & 1


def _gfx_count(m, plane, x0, y0, x1, y1):
    n = 0
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            n += _gfx_dot(m, plane, x, y)
    return n


def case_gfx_start(banks):
    """AH=40h: START (6Bh) to the graphics GDC command port
    A2h, PRXCRT [054Ch] bit 7 set, registers preserved
    (spec-18-40.md)."""
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    before = _gfx_call(m, 0x40)
    if ("out", 0xA2, 0x6B) not in m.port_log:
        return "fail", "AH=40h did not issue GDC START (6Bh) to A2h"
    if not (m.byte(0x054C) & 0x80):
        return "fail", "PRXCRT bit 7 clear after AH=40h"
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    return "pass", "START issued; PRXCRT bit 7 set; registers preserved"


def case_gfx_stop(banks):
    """AH=41h: STOP (0Ch) to A2h, PRXCRT bit 7 cleared, the
    other PRXCRT bits untouched (spec-18-41.md)."""
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x054C, b"\xff")
    before = _gfx_call(m, 0x41)
    if ("out", 0xA2, 0x0C) not in m.port_log:
        return "fail", "AH=41h did not issue GDC STOP (0Ch) to A2h"
    if m.byte(0x054C) != 0x7F:
        return "fail", "PRXCRT = %02x after AH=41h, want 7f" % m.byte(0x054C)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    return "pass", "STOP issued; PRXCRT bit 7 cleared only"


def case_gfx_area(banks):
    """AH=42h: the reference port sequence per area class, the
    [0597h] bits 1:0 publication and the PRXDUPD ALL-transition
    rule (spec-18-42.md)."""
    ports = {0xA4, 0xA2, 0xA0, 0x68, 0x6A}
    sync400 = [0x02, 0x4E, 0x07, 0x25, 0x87, 0x07, 0x90, 0x65]
    # (a) ALL, colour, bank 0, with the PRXDUPD toggle armed
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x054D, b"\x20")
    before = _gfx_call(m, 0x42, ch=0xC0)
    exp = ([(0xA4, 0x00), (0x68, 0x02), (0x6A, 0x04),
            (0xA2, 0x05), (0xA2, 0x0E)]
           + [(0xA0, v) for v in sync400]
           + [(0x6A, 0x83), (0x6A, 0x85), (0xA2, 0x6E), (0xA2, 0x0E)]
           + [(0xA0, v) for v in sync400]
           + [(0xA2, 0x47), (0xA0, 0x50), (0xA2, 0x46), (0xA0, 0x00),
              (0x68, 0x08), (0xA2, 0x4B), (0xA0, 0x00),
              (0xA2, 0x70), (0xA0, 0x00), (0xA0, 0x00), (0xA0, 0x00),
              (0xA0, 0x59), (0xA2, 0x20), (0xA2, 0x78), (0xA0, 0x00),
              (0xA0, 0x00), (0xA2, 0x0D), (0xA2, 0x05), (0xA2, 0x0F),
              (0xA0, 0x02), (0x6A, 0x01)])
    got = _gfx_outs(m, ports)
    if got != exp:
        return "fail", "AH=42h ALL sequence mismatch: %s" % (got,)
    if (m.byte(0x0597) & 3) != 2:
        return "fail", "[0597h] bits 1:0 = %d after ALL, want 2" \
            % (m.byte(0x0597) & 3)
    if m.byte(0x054D) != 0x2C:
        return "fail", "PRXDUPD = %02x after ALL, want 2c (toggle + bit 3)" \
            % m.byte(0x054D)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # second ALL call: the toggle condition no longer holds
    del m.port_log[:]
    _gfx_call(m, 0x42, ch=0xC0)
    if m.byte(0x054D) != 0x2C:
        return "fail", "PRXDUPD = %02x after repeated ALL, want 2c" \
            % m.byte(0x054D)
    # (b) UPPER, colour, bank 0
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_call(m, 0x42, ch=0x40)
    exp = [(0xA4, 0x00), (0x68, 0x02), (0x6A, 0x04),
           (0x6A, 0x82), (0x6A, 0x84), (0xA2, 0x47), (0xA0, 0x28),
           (0xA2, 0x70), (0xA0, 0x40), (0xA0, 0x1F), (0xA0, 0x80),
           (0xA0, 0x0C), (0xA2, 0x4B), (0xA0, 0x00), (0xA0, 0x00),
           (0xA0, 0x00)]
    if _gfx_outs(m, ports) != exp:
        return "fail", "AH=42h UPPER sequence mismatch: %s" \
            % (_gfx_outs(m, ports),)
    if (m.byte(0x0597) & 3) != 1:
        return "fail", "[0597h] bits 1:0 = %d after UPPER, want 1" \
            % (m.byte(0x0597) & 3)
    # (c) LOWER, monochrome, bank 1
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_call(m, 0x42, ch=0xB0)
    exp = [(0xA4, 0x01), (0x68, 0x03), (0x6A, 0x05),
           (0x6A, 0x82), (0x6A, 0x84), (0xA2, 0x47), (0xA0, 0x28),
           (0xA2, 0x70), (0xA0, 0x00), (0xA0, 0x00), (0xA0, 0x80),
           (0xA0, 0x0C), (0xA2, 0x4B), (0xA0, 0x00), (0xA0, 0x00),
           (0xA0, 0x00)]
    if _gfx_outs(m, ports) != exp:
        return "fail", "AH=42h LOWER sequence mismatch: %s" \
            % (_gfx_outs(m, ports),)
    if (m.byte(0x0597) & 3) != 0:
        return "fail", "[0597h] bits 1:0 = %d after LOWER, want 0" \
            % (m.byte(0x0597) & 3)
    # (d) the reserved 00b encoding takes the LOWER class
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_call(m, 0x42, ch=0x00)
    exp = [(0xA4, 0x00), (0x68, 0x02), (0x6A, 0x04),
           (0x6A, 0x82), (0x6A, 0x84), (0xA2, 0x47), (0xA0, 0x28),
           (0xA2, 0x70), (0xA0, 0x00), (0xA0, 0x00), (0xA0, 0x80),
           (0xA0, 0x0C), (0xA2, 0x4B), (0xA0, 0x00), (0xA0, 0x00),
           (0xA0, 0x00)]
    if _gfx_outs(m, ports) != exp:
        return "fail", "AH=42h 00b sequence mismatch: %s" \
            % (_gfx_outs(m, ports),)
    return "pass", "ALL/UPPER/LOWER/00b sequences, [0597h] and PRXDUPD rules conform"


def case_gfx_palette(banks):
    """AH=43h: GBCPC {12 34 56 78} repacks to palette port
    bytes A8=62 AA=84 AC=51 AE=73, in that order
    (spec-18-43.md)."""
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(GFX_UCW_SEG * 16 + GFX_UCW_OFF + 4,
                   bytes([0x12, 0x34, 0x56, 0x78]))
    before = _gfx_call(m, 0x43)
    exp = [(0xA8, 0x62), (0xAA, 0x84), (0xAC, 0x51), (0xAE, 0x73)]
    got = _gfx_outs(m, {0xA8, 0xAA, 0xAC, 0xAE})
    if got != exp:
        return "fail", "palette writes %s, want %s" % (got, exp)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    return "pass", "palette port bytes and order conform"


def case_gfx_border(banks):
    """AH=44h: the GBBCC byte goes to the border colour port
    6Ch unchanged (spec-18-44.md)."""
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    for val in (0x70, 0x20):
        _gfx_w8(m, 1, val)
        del m.port_log[:]
        before = _gfx_call(m, 0x44)
        if ("out", 0x6C, val) not in m.port_log:
            return "fail", "AH=44h did not write %02x to port 6Ch" % val
        bad = _gfx_preserved(m, before)
        if bad:
            return "fail", bad
    return "pass", "border colour byte reaches port 6Ch"


def _gfx_dotw_setup(m, ch, on_ptn, dotm, x, y, lng, pattern):
    _gfx_w8(m, 0x00, on_ptn)
    _gfx_w8(m, 0x02, dotm)
    _gfx_w16(m, 0x08, x)
    _gfx_w16(m, 0x0A, y)
    _gfx_w16(m, 0x0C, lng)
    _gfx_w16(m, 0x0E, 0x0200)
    # the pattern buffer sits in DS (spec-18-45.md: the
    # reference reads it at DS:GBWDPA, not ES)
    m.uc.mem_write(GFX_UCW_SEG * 16 + 0x0200, bytes(pattern))
    return _gfx_call(m, 0x45, ch=ch)


def case_gfx_dotw(banks):
    """AH=45h dot write: three-plane GBON_PTN operations, the
    +200 UPPER Y offset, the four single-plane raster
    operations, and unaligned runs with a masked tail chunk
    (spec-18-45.md)."""
    # (a) three planes: SET / CLEAR / SET from GBON_PTN 0b101
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0xFF, 0x00))
    before = _gfx_dotw_setup(m, 0xB0, 0x05, 0, 0, 0, 8, [0xFF])
    for plane, want in ((0, 0xFF), (1, 0x00), (2, 0xFF)):
        got = m.byte(GFX_PLANES[plane])
        if got != want:
            return "fail", "three-plane: plane %d byte = %02x, want %02x" \
                % (plane + 1, got, want)
    if (m.byte(0x054D) & 3) != 3:
        return "fail", "PRXDUPD bits 1:0 = %d, want last op 3 (SET)" \
            % (m.byte(0x054D) & 3)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # (b) UPPER offset: CH bits 7:6 == 01b moves Y by +200
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_dotw_setup(m, 0x70, 0x07, 0, 0, 0, 8, [0xFF])
    if m.byte(GFX_PLANES[0] + 200 * 80) != 0xFF:
        return "fail", "UPPER offset: row 200 not written"
    if m.byte(GFX_PLANES[0]) != 0x00:
        return "fail", "UPPER offset: row 0 written"
    # (c) single-plane raster operations on plane 1
    for op, want in ((0, 0xF0), (1, 0xCC), (2, 0x0C), (3, 0xFC)):
        m, err = _gfx_machine(banks)
        if err:
            return "fail", err
        _gfx_fill_planes(m, (0x00, 0x00, 0x00))
        m.uc.mem_write(GFX_PLANES[0], b"\x3c")
        _gfx_dotw_setup(m, 0x00, 0, op, 0, 0, 8, [0xF0])
        got = m.byte(GFX_PLANES[0])
        if got != want:
            return "fail", "op %d: byte = %02x, want %02x" % (op, got, want)
        if (m.byte(0x054D) & 3) != op:
            return "fail", "op %d: PRXDUPD bits 1:0 = %d" \
                % (op, m.byte(0x054D) & 3)
    # (d) unaligned start, masked tail: X=4, 10 dots of 1s
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_dotw_setup(m, 0x00, 0, 0, 4, 0, 10, [0xFF, 0xFF])
    if m.byte(GFX_PLANES[0]) != 0x0F or m.byte(GFX_PLANES[0] + 1) != 0xFC:
        return "fail", "unaligned run: bytes %02x %02x, want 0f fc" \
            % (m.byte(GFX_PLANES[0]), m.byte(GFX_PLANES[0] + 1))
    return "pass", "plane ops, UPPER offset, raster ops and tail masking conform"


def case_gfx_dotr(banks):
    """AH=46h dot read: the round-trip property - AH=46h
    inverts AH=45h, three-plane and single-plane
    (spec-18-46.md)."""
    # (a) three planes
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_dotw_setup(m, 0xB0, 0x07, 0, 0, 0, 13, [0xAB, 0xC0])
    for i, off in enumerate((0x0400, 0x0500, 0x0600)):
        _gfx_w16(m, 0x10 + 2 * i, off)
        m.uc.mem_write(GFX_BUF_SEG * 16 + off, b"\x00\x00")
    _gfx_w16(m, 0x08, 0)
    _gfx_w16(m, 0x0A, 0)
    _gfx_w16(m, 0x0C, 13)
    before = _gfx_call(m, 0x46, ch=0xB0)
    for i, off in enumerate((0x0400, 0x0500, 0x0600)):
        b0 = m.byte(GFX_BUF_SEG * 16 + off)
        b1 = m.byte(GFX_BUF_SEG * 16 + off + 1)
        if b0 != 0xAB or (b1 & 0xF8) != 0xC0:
            return "fail", "three-plane readback buffer %d: %02x %02x" \
                % (i + 1, b0, b1)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # (b) single plane (plane 2): only GBRBUF1 is filled
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_dotw_setup(m, 0x10, 0, 0, 8, 0, 8, [0x3C])
    _gfx_w16(m, 0x10, 0x0400)
    _gfx_w16(m, 0x12, 0x0500)
    _gfx_w16(m, 0x14, 0x0600)
    for off in (0x0400, 0x0500, 0x0600):
        m.uc.mem_write(GFX_BUF_SEG * 16 + off, b"\xee")
    _gfx_w16(m, 0x08, 8)
    _gfx_w16(m, 0x0A, 0)
    _gfx_w16(m, 0x0C, 8)
    _gfx_call(m, 0x46, ch=0x10)
    if m.byte(GFX_BUF_SEG * 16 + 0x0400) != 0x3C:
        return "fail", "single-plane readback = %02x, want 3c" \
            % m.byte(GFX_BUF_SEG * 16 + 0x0400)
    for off in (0x0500, 0x0600):
        if m.byte(GFX_BUF_SEG * 16 + off) != 0xEE:
            return "fail", "single-plane read touched buffer at %04x" % off
    return "pass", "round trip holds for three-plane and single-plane reads"


def _gfx_vect_setup(m, ah, ch, dotm, dsp, typ, x1, y1, x2, y2,
                    ptn0, ptn1):
    _gfx_w8(m, 0x00, 0x07)
    _gfx_w8(m, 0x02, dotm)
    _gfx_w8(m, 0x03, dsp)
    _gfx_w16(m, 0x08, x1)
    _gfx_w16(m, 0x0A, y1)
    _gfx_w16(m, 0x16, x2)
    _gfx_w16(m, 0x18, y2)
    _gfx_w8(m, 0x20, ptn0)
    _gfx_w8(m, 0x21, ptn1)
    _gfx_w8(m, 0x28, typ)
    return _gfx_call(m, ah, ch=ch)


def case_gfx_line(banks):
    """AH=47h line (GBDTYP=01h): the pattern consumption order
    (GBDOTI[1] first), the slope interpolation, the diagonal
    and the vertical (spec-18-47.md)."""
    # (a) horizontal, COMPLEMENT: GBDOTI[1]=00 leaves dots
    # 0-7, GBDOTI[0]=FF flips dots 8-15
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    before = _gfx_vect_setup(m, 0x47, 0x00, 1, 0, 1, 0, 0, 15, 0,
                             0xFF, 0x00)
    if m.byte(GFX_PLANES[0]) != 0x00 or m.byte(GFX_PLANES[0] + 1) != 0xFF:
        return "fail", "pattern order: bytes %02x %02x, want 00 ff" \
            % (m.byte(GFX_PLANES[0]), m.byte(GFX_PLANES[0] + 1))
    if m.word(0x054E) != 0x00FF:
        return "fail", "PRXGLS = %04x, want 00ff" % m.word(0x054E)
    if (m.byte(0x054D) & 3) != 1:
        return "fail", "PRXDUPD bits 1:0 = %d, want 1" % (m.byte(0x054D) & 3)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # (b) slope (0,0)->(10,5): minor offsets (i+1)>>1
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_vect_setup(m, 0x47, 0x00, 0, 0, 1, 0, 0, 10, 5, 0xFF, 0xFF)
    want = {(i, (i + 1) >> 1) for i in range(11)}
    for (x, y) in want:
        if not _gfx_dot(m, 0, x, y):
            return "fail", "slope: dot (%d,%d) missing" % (x, y)
    if _gfx_count(m, 0, 0, 0, 15, 6) != len(want):
        return "fail", "slope: %d dots set, want %d" \
            % (_gfx_count(m, 0, 0, 0, 15, 6), len(want))
    # (c) 45-degree diagonal (0,0)->(5,5)
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_vect_setup(m, 0x47, 0x00, 0, 0, 1, 0, 0, 5, 5, 0xFF, 0xFF)
    for i in range(6):
        if not _gfx_dot(m, 0, i, i):
            return "fail", "diagonal: dot (%d,%d) missing" % (i, i)
    if _gfx_count(m, 0, 0, 0, 7, 6) != 6:
        return "fail", "diagonal: stray dots"
    # (d) vertical (3,2)->(3,7)
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_vect_setup(m, 0x47, 0x00, 0, 0, 1, 3, 2, 3, 7, 0xFF, 0xFF)
    for y in range(2, 8):
        if not _gfx_dot(m, 0, 3, y):
            return "fail", "vertical: dot (3,%d) missing" % y
    if _gfx_count(m, 0, 0, 0, 7, 9) != 6:
        return "fail", "vertical: stray dots"
    return "pass", "pattern order, slope, diagonal and vertical conform"


def case_gfx_rect(banks):
    """AH=47h rectangle (GBDTYP=02h, GBDSP=0): the outline of
    (10,10)->(30,25), 2*(15+20) dots, interior empty
    (spec-18-47.md)."""
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    before = _gfx_vect_setup(m, 0x47, 0x00, 0, 0, 2, 10, 10, 30, 25,
                             0xFF, 0xFF)
    for (x, y) in ((10, 10), (30, 10), (10, 25), (30, 25),
                   (20, 10), (20, 25), (10, 17), (30, 17)):
        if not _gfx_dot(m, 0, x, y):
            return "fail", "rectangle: edge dot (%d,%d) missing" % (x, y)
    if _gfx_dot(m, 0, 20, 17):
        return "fail", "rectangle: interior dot (20,17) set"
    n = _gfx_count(m, 0, 0, 0, 40, 30)
    if n != 70:
        return "fail", "rectangle: %d dots, want 70" % n
    if m.word(0x054E) != 0xFFFF:
        return "fail", "PRXGLS = %04x, want ffff" % m.word(0x054E)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    return "pass", "rectangle outline conforms"


def _gfx_arc_s(r, i, m_):
    k = (i << 12) // m_
    rt = int(32768.0 * (1.0 - math.sqrt(
        1.0 - (0.70710678118654 * k / 4096.0) ** 2)))
    return (rt * r + (1 << 14)) >> 15


def _gfx_arc_setup(m, typ, mdot, dsp, lng1, cir, x, y):
    _gfx_w8(m, 0x00, 0x07)
    _gfx_w8(m, 0x02, 0)
    _gfx_w8(m, 0x03, dsp)
    _gfx_w16(m, 0x08, x)
    _gfx_w16(m, 0x0A, y)
    _gfx_w16(m, 0x0C, lng1)
    _gfx_w16(m, 0x1A, mdot)
    _gfx_w16(m, 0x1C, cir)
    _gfx_w8(m, 0x20, 0xFF)
    _gfx_w8(m, 0x21, 0xFF)
    _gfx_w8(m, 0x28, typ)
    return _gfx_call(m, 0x48, ch=0x00)


def case_gfx_arc(banks):
    """AH=48h circle/arc: the octant pixel set for r=10, the
    GBDTYP=04h GBMDOT mask, and GBDTYP=03h ignoring the mask
    (spec-18-48.md)."""
    r = 10
    m_ = (10000 * r + 14141) // 14142
    pts = {(100 + i, 100 + _gfx_arc_s(r, i, m_)) for i in range(m_ + 1)}
    # (a) GBDSP=1, GBDTYP=4, no mask
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    before = _gfx_arc_setup(m, 4, 0, 1, 100, r + 1, 100, 100)
    for (x, y) in pts:
        if not _gfx_dot(m, 0, x, y):
            return "fail", "arc: dot (%d,%d) missing" % (x, y)
    if _gfx_count(m, 0, 90, 90, 120, 110) != len(pts):
        return "fail", "arc: %d dots, want %d" \
            % (_gfx_count(m, 0, 90, 90, 120, 110), len(pts))
    if m.word(0x054E) != 0xFFFF:
        return "fail", "PRXGLS = %04x, want ffff" % m.word(0x054E)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # (b) GBDTYP=4 with GBMDOT=3: the first three dots masked
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_arc_setup(m, 4, 3, 1, 100, r + 1, 100, 100)
    if _gfx_dot(m, 0, 100, 100):
        return "fail", "arc mask: masked dot (100,100) drawn"
    if _gfx_count(m, 0, 90, 90, 120, 110) != len(pts) - 3:
        return "fail", "arc mask: %d dots, want %d" \
            % (_gfx_count(m, 0, 90, 90, 120, 110), len(pts) - 3)
    # (c) GBDTYP=3 ignores GBMDOT
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_arc_setup(m, 3, 3, 1, 100, r + 1, 100, 100)
    if not _gfx_dot(m, 0, 100, 100):
        return "fail", "arc GBDTYP=3: dot (100,100) missing (mask applied?)"
    if _gfx_count(m, 0, 90, 90, 120, 110) != len(pts):
        return "fail", "arc GBDTYP=3: %d dots, want %d" \
            % (_gfx_count(m, 0, 90, 90, 120, 110), len(pts))
    # (d) GBDSP=0: (x + s(i), y + i)
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_arc_setup(m, 4, 0, 0, 100, r + 1, 100, 100)
    for i in range(m_ + 1):
        if not _gfx_dot(m, 0, 100 + _gfx_arc_s(r, i, m_), 100 + i):
            return "fail", "arc GBDSP=0: dot %d missing" % i
    return "pass", "arc pixel set, mask rule and directions conform"


def _gfx_text_setup(m, dotm, dsp, lng1, lng2, pattern, x, y):
    _gfx_w8(m, 0x00, 0x07)
    _gfx_w8(m, 0x02, dotm)
    _gfx_w8(m, 0x03, dsp)
    _gfx_w16(m, 0x08, x)
    _gfx_w16(m, 0x0A, y)
    _gfx_w16(m, 0x0C, lng1)
    _gfx_w16(m, 0x1E, lng2)
    for i, b in enumerate(pattern):
        _gfx_w8(m, 0x20 + i, b)
    return _gfx_call(m, 0x49, ch=0x00)


def case_gfx_text(banks):
    """AH=49h graphic character: pattern bytes consumed
    GBDOTI[7] first, MSB first, rows stepping in the GBDSP
    second direction; the plain 8x8 form; the pattern store
    at [054Eh..0555h] (spec-18-49.md)."""
    pattern = [0x81, 0x42, 0x24, 0x18, 0xFF, 0x01, 0x80, 0x7E]
    # (a) GBDSP=2 (dots +x, rows -y), 8x8 from (10,20)
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    before = _gfx_text_setup(m, 0, 2, 8, 8, pattern, 10, 20)
    for row in range(8):
        pat = pattern[7 - row]
        for j in range(8):
            want = (pat >> (7 - j)) & 1
            got = _gfx_dot(m, 0, 10 + j, 20 - row)
            if got != want:
                return "fail", "text: dot (%d,%d) = %d, want %d" \
                    % (10 + j, 20 - row, got, want)
    stored = bytes(m.uc.mem_read(0x054E, 8))
    if stored != bytes(pattern):
        return "fail", "pattern store at 054eh = %s" % stored.hex()
    if (m.byte(0x054D) & 3) != 0:
        return "fail", "PRXDUPD bits 1:0 = %d, want 0" % (m.byte(0x054D) & 3)
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # (b) plain form: GBLNG1 = GBLNG2 = 0 - NP21W computes
    # 8 rows by 7 dots (spec-18-49.md); the 8th dot of each
    # pattern byte is not drawn
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0x00, 0x00, 0x00))
    _gfx_text_setup(m, 0, 2, 0, 0, pattern, 10, 20)
    for row in range(8):
        pat = pattern[7 - row]
        for j in range(7):
            want = (pat >> (7 - j)) & 1
            if _gfx_dot(m, 0, 10 + j, 20 - row) != want:
                return "fail", "text plain form: dot (%d,%d) wrong" \
                    % (10 + j, 20 - row)
        if _gfx_dot(m, 0, 17, 20 - row):
            return "fail", "text plain form: 8th dot drawn in row %d" % row
    # (c) text REPLACE leaves 0-bits untouched: COMPLEMENT on a
    # filled plane flips only the 1-bits of one row
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    _gfx_fill_planes(m, (0xFF, 0x00, 0x00))
    _gfx_text_setup(m, 1, 2, 8, 1,
                    [0, 0, 0, 0, 0, 0, 0, 0x7E], 10, 20)
    if m.byte(GFX_PLANES[0] + 20 * 80 + 1) != 0xE0:
        return "fail", "text op: byte1 = %02x, want e0" \
            % m.byte(GFX_PLANES[0] + 20 * 80 + 1)
    if m.byte(GFX_PLANES[0] + 20 * 80 + 2) != 0x7F:
        return "fail", "text op: byte2 = %02x, want 7f" \
            % m.byte(GFX_PLANES[0] + 20 * 80 + 2)
    return "pass", "byte order, plain form, pattern store and op semantics conform"


def case_gfx_mode(banks):
    """AH=4Ah drawing mode set: CH bit 4 drives PRXDUPD bit 3,
    gated on PRXCRT bit 0 (spec-18-4a.md)."""
    # (a) flash: CH=06h sets bit 3
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    before = _gfx_call(m, 0x4A, ch=0x06)
    if not (m.byte(0x054D) & 0x08):
        return "fail", "AH=4Ah CH=06h: PRXDUPD bit 3 clear"
    bad = _gfx_preserved(m, before)
    if bad:
        return "fail", bad
    # (b) flashless: CH=16h clears bit 3, other bits kept
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x054D, b"\xff")
    _gfx_call(m, 0x4A, ch=0x16)
    if m.byte(0x054D) != 0xF7:
        return "fail", "AH=4Ah CH=16h: PRXDUPD = %02x, want f7" \
            % m.byte(0x054D)
    # (c) gate: PRXCRT bit 0 set - no change
    m, err = _gfx_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x054C, b"\x01")
    _gfx_call(m, 0x4A, ch=0x06)
    if m.byte(0x054D) & 0x08:
        return "fail", "AH=4Ah acted despite the PRXCRT bit-0 gate"
    return "pass", "PRXDUPD bit 3 follows CH bit 4; the gate holds"




def _cmt_call(m, ah, al=0x00):
    seg, off = ivt(m, 0x1A)
    m.invoke(seg, off, regs={UC_X86_REG_AX: (ah << 8) | al})
    return m.uc.reg_read(UC_X86_REG_AX)


def case_cmt_open(banks):
    """INT 1Ah cassette open/close (spec-1a-cmt.md, project
    assignment): AH=00h programs the USART (writes to 93h)
    and the rate latch - AL=02h (CAS2:, 600 bit/s) sets the
    divider bit at 95h, AL=01h (CAS1:, 1200 bit/s) clears
    it; AH=04h closes; status returns in AH."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, cmt=b"")
    run_post(m)
    ax = _cmt_call(m, 0x00, 0x02)
    if ax >> 8 != 0:
        return "fail", "AH=00h AL=02h returned AH=%02x, want 00" % (ax >> 8)
    if not any(e[0] == "out" and e[1] == 0x93 for e in m.port_log):
        return "fail", "open wrote nothing to the USART command port 93h"
    if m.cmt.latch_lo is None or not (m.cmt.latch_lo & 0x10):
        return "fail", "CAS2: open left latch byte %r, want bit 4 set" \
            % (m.cmt.latch_lo,)
    ax = _cmt_call(m, 0x00, 0x01)
    if ax >> 8 != 0:
        return "fail", "AH=00h AL=01h returned AH=%02x, want 00" % (ax >> 8)
    if m.cmt.latch_lo is None or (m.cmt.latch_lo & 0x10):
        return "fail", "CAS1: open left latch byte %r, want bit 4 clear" \
            % (m.cmt.latch_lo,)
    ax = _cmt_call(m, 0x04)
    if ax >> 8 != 0:
        return "fail", "AH=04h close returned AH=%02x, want 00" % (ax >> 8)
    return "pass", "open programs the USART and the rate latch; close returns 00h"


def case_cmt_recv(banks):
    """INT 1Ah AH=01h receive (spec-1a-cmt.md, project
    assignment): bytes arrive in stream order with AH=00h;
    when the supplied stream is spent, the bench presents a
    framing error and the call returns AH=01h."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, cmt=b"Hi!")
    run_post(m)
    ax = _cmt_call(m, 0x00, 0x02)
    if ax >> 8 != 0:
        return "fail", "open returned AH=%02x, want 00" % (ax >> 8)
    for want in b"Hi!":
        ax = _cmt_call(m, 0x01)
        if ax >> 8 != 0 or (ax & 0xFF) != want:
            return "fail", "receive returned AX=%04x, want AH=00 AL=%02x" \
                % (ax, want)
    ax = _cmt_call(m, 0x01)
    if ax >> 8 != 0x01:
        return "fail", "receive at end-of-stream returned AH=%02x, want 01" \
            % (ax >> 8)
    return "pass", "stream bytes in order; end-of-stream reports AH=01h"


def case_cmt_xmit(banks):
    """INT 1Ah AH=02h transmit (spec-1a-cmt.md, project
    assignment): the byte in AL reaches the data port and
    the call returns AH=00h."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, cmt=b"")
    run_post(m)
    ax = _cmt_call(m, 0x00, 0x01)
    if ax >> 8 != 0:
        return "fail", "open returned AH=%02x, want 00" % (ax >> 8)
    for byte in b"XY":
        ax = _cmt_call(m, 0x02, byte)
        if ax >> 8 != 0:
            return "fail", "transmit of %02x returned AH=%02x, want 00" \
                % (byte, ax >> 8)
    if bytes(m.cmt.tx) != b"XY":
        return "fail", "data port captured %r, want b'XY'" % bytes(m.cmt.tx)
    return "pass", "transmitted bytes reach the data port in order"



# ---- cassette end-to-end: boot to the BASIC and type at it ----

# Make-code tables, transcribed from the keyboard module's
# translation tables (src/bios/keyboard.c keymap_lo / keymap_hi).
# A shifted character is SHIFT make (70h), key make, SHIFT
# break (F0h).
_KB_LO = ("\x1b1234567890-^\\" "\x08\t" "qwertyuiop@["
          "\r" "asdfghjkl;:]" "zxcvbnm,./\\" " ")
_KB_HI = ("\x1b!\"#\u0024%&\'()" "\x00=~|" "\x08\t" "QWERTYUIOP`{"
          "\r" "ASDFGHJKL+*}" "ZXCVBNM<>?_" " ")
_KB_PLAIN = {}
_KB_SHIFT = {}
for _i in range(0x35):
    if _KB_LO[_i] and _KB_LO[_i] not in _KB_PLAIN:
        _KB_PLAIN[_KB_LO[_i]] = _i
    if _KB_HI[_i] and _KB_HI[_i] != _KB_LO[_i] and _KB_HI[_i] not in _KB_SHIFT:
        _KB_SHIFT[_KB_HI[_i]] = _i


def _key_bytes(text):
    out = []
    for ch in text:
        if ch in _KB_PLAIN:
            out.append(_KB_PLAIN[ch])
        else:
            out += [0x70, _KB_SHIFT[ch], 0xF0]
    return out


_ALL_REGS = None  # filled lazily (unicorn consts)


def _deliver_make(m, make):
    """Queue one make code at the device and run the INT 09h
    handler (delivery substituted, as in the keyboard cases),
    preserving the guest register state around the call."""
    global _ALL_REGS
    if _ALL_REGS is None:
        from unicorn.x86_const import (
            UC_X86_REG_AX as _AX, UC_X86_REG_BX as _BX,
            UC_X86_REG_CX as _CX, UC_X86_REG_DX as _DX,
            UC_X86_REG_SI as _SI, UC_X86_REG_DI as _DI,
            UC_X86_REG_BP as _BP, UC_X86_REG_SP as _SP,
            UC_X86_REG_CS as _CS, UC_X86_REG_DS as _DS,
            UC_X86_REG_ES as _ES, UC_X86_REG_SS as _SS,
            UC_X86_REG_IP as _IP, UC_X86_REG_EFLAGS as _FL)
        _ALL_REGS = [_AX, _BX, _CX, _DX, _SI, _DI, _BP, _SP,
                     _CS, _DS, _ES, _SS, _IP, _FL]
    saved = [m.uc.reg_read(r) for r in _ALL_REGS]
    m.kbd_rx += bytes([make])
    seg, off = ivt(m, 0x09)
    m.invoke(seg, off)
    for r, v in zip(_ALL_REGS, saved):
        m.uc.reg_write(r, v)


def _screen_text(m):
    raw = m.uc.mem_read(0xA0000, 0x4000)
    return "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F
                   else " " for i in range(2000))


def _drive(m, text, done, first=False, slices=3000):
    """Run the machine in slices, feeding `text` as
    keystrokes, until done() holds.  When the CPU sits in
    the keyboard wait's HLT with a key queued, IP steps
    past the HLT - the position the interrupt return would
    land on."""
    pending = _key_bytes(text)
    for _ in range(slices):
        if done():
            return True
        delivered = 0
        while pending and delivered < 6 and m.byte(0x0528) < 12:
            _deliver_make(m, pending.pop(0))
            delivered += 1
        if first:
            m.run(0xE800, 0x0000, budget=200000)
            first = False
            continue
        cs = m.uc.reg_read(UC_X86_REG_CS)
        ip = m.uc.reg_read(UC_X86_REG_IP)
        if (m.byte(0x0528) > 0
                and m.uc.mem_read(cs * 16 + ip, 1) == b"\xf4"):
            ip += 1     # HLT: the delivered key wakes it
        m.run(cs, ip, budget=200000)
    return done()


def _prog_seg(m):
    return m.word(0x1A10)   # the [1410] cell (segment 0060)


def _prog_bytes(m, n):
    return m.uc.mem_read(_prog_seg(m) * 16, n)


def _cmt_frame(files):
    """Frame cassette files (spec/bios/spec-1a-cmt.md):
    leader D3h x10, the 6-byte name block (00h-padded),
    the tokenized image verbatim, 1Ah + zero padding."""
    out = bytearray()
    for name, payload in files:
        out += b"\xd3" * 10
        nb = name.encode("ascii")
        out += nb + b"\x00" * (6 - len(nb))
        out += payload
        out += b"\x1a\x00\x00\x00\x00"
    return bytes(out)


# Tokenized images, hand-built by the encoding rules the
# tokenizer mirrors (PRINT = C0h, space run = 01h, small
# integers = 10h+v, '*' = F5h; a record is link, line
# number, body, 00h; the image ends with a 0000h link).
_IMG_PRINT_1 = bytes([0x08, 0x00, 0x0A, 0x00, 0xC0, 0x01, 0x11,
                      0x00, 0x00, 0x00])          # 10 PRINT 1
_IMG_PRINT_42 = bytes([0x0A, 0x00, 0x0A, 0x00, 0xC0, 0x01, 0x16,
                       0xF5, 0x17, 0x00, 0x00, 0x00])  # 10 PRINT 6*7


def _boot_cmt_case(banks, stream):
    err = need_banks(banks)
    if err:
        return None, err
    m = Machine(banks, media=None, cmt=stream)
    run_post(m)
    if not _drive(m, "\r", lambda: "Ok" in _screen_text(m), first=True):
        return None, "boot did not reach the BASIC Ok prompt"
    return m, None


def case_cmt_load(banks):
    """End to end (spec/basic/cassette-load.md): a framed
    stream holds a decoy file and the target; LOAD
    "CAS2:test" skips the decoy by name, installs the
    target image in the program area, and RUN prints its
    result."""
    stream = _cmt_frame([("aaaa", _IMG_PRINT_1),
                         ("test", _IMG_PRINT_42)])
    m, err = _boot_cmt_case(banks, stream)
    if err:
        return "fail", err
    if not _drive(m, 'LOAD "CAS2:test"\r',
                  lambda: _prog_bytes(m, len(_IMG_PRINT_42))
                  == _IMG_PRINT_42):
        return "fail", "loaded image not in the program area; screen: %r" \
            % _screen_text(m)[:500]
    if not _drive(m, "RUN\r", lambda: "42" in _screen_text(m)):
        return "fail", "RUN did not print 42; screen: %r" \
            % _screen_text(m)[:500]
    return "pass", "decoy skipped by name; image installed and RUN prints 42"


def case_cmt_load_trunc(banks):
    """A stream cut short mid-payload is a load error
    (?IO) and installs nothing: a program stored before
    the LOAD survives byte for byte."""
    stream = _cmt_frame([("test", _IMG_PRINT_42)])[:21]
    m, err = _boot_cmt_case(banks, stream)
    if err:
        return "fail", err
    if not _drive(m, "10 PRINT 1\r",
                  lambda: _prog_bytes(m, len(_IMG_PRINT_1))
                  == _IMG_PRINT_1):
        return "fail", "typed line was not stored; screen: %r" \
            % _screen_text(m)[:500]
    if not _drive(m, 'LOAD "CAS2:test"\r',
                  lambda: "?IO" in _screen_text(m)):
        return "fail", "truncated load printed no ?IO; screen: %r" \
            % _screen_text(m)[:500]
    if _prog_bytes(m, len(_IMG_PRINT_1)) != _IMG_PRINT_1:
        return "fail", "the failed load disturbed the stored program"
    return "pass", "truncated stream: ?IO, stored program untouched"


def case_cmt_load_big(banks):
    """An image larger than the published span is an
    error (?IO), not a truncation, and installs nothing."""
    rec = bytes([0xCD, 0x00, 0x0A, 0x00, 0xFF]) + b"A" * 199 + b"\x00"
    payload = rec * 320 + b"\x00\x00"
    stream = _cmt_frame([("test", payload)])
    m, err = _boot_cmt_case(banks, stream)
    if err:
        return "fail", err
    if not _drive(m, 'LOAD "CAS2:test"\r',
                  lambda: "?IO" in _screen_text(m), slices=6000):
        return "fail", "oversize load printed no ?IO; screen: %r" \
            % _screen_text(m)[:500]
    if _prog_bytes(m, 2) != b"\x00\x00":
        return "fail", "the oversize load installed a partial image"
    return "pass", "oversize image: ?IO, nothing installed"


def case_ide_ipl(banks):
    """Fixed-disk IPL boot (spec/bios/spec-1b-ide.md): loads 1024 bytes
    (LBA 0..1) with 'IPL1' signature to 1FC0:0000, publishes 0584h=80h,
    and enters with CS:IP=1FC0:0000, DS=0, BP=0, IF=1."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None, ide_present=True, ide_rom=load_ide_rom())
    sec0 = bytearray(512)
    sec0[0:8] = b"\xEB\x06\x90\x90IPL1"
    sec0[8] = 0xF4  # HLT
    sec0[510:512] = b"\x55\xAA"
    sec1 = bytes(((i * 13) + 5) & 0xFF for i in range(512))
    m.ide.sectors[0] = bytes(sec0)
    m.ide.sectors[1] = sec1

    entered = {}

    def hook(uc, address, size, ud):
        if address == 0x1FC00:
            entered["cs"] = uc.reg_read(UC_X86_REG_CS)
            entered["ip"] = uc.reg_read(UC_X86_REG_IP)
            entered["ds"] = uc.reg_read(UC_X86_REG_DS)
            entered["bp"] = uc.reg_read(UC_X86_REG_BP)
            entered["if"] = (uc.reg_read(UC_X86_REG_EFLAGS) >> 9) & 1
            uc.emu_stop()
        elif address == 0xE8000 and m.window == 7:
            entered["fallback"] = True
            uc.emu_stop()

    m.uc.hook_add(UC_HOOK_CODE, hook)
    m.run(0xF800, 0x7FF0)
    if entered.get("fallback") or "cs" not in entered:
        return "fail", "did not enter fixed-disk IPL at 1FC0:0000 (entered=%r)" % (entered,)
    problems = []
    if (entered["cs"], entered["ip"]) != (0x1FC0, 0x0000):
        problems.append("CS:IP=%04x:%04x, want 1fc0:0000" % (entered["cs"], entered["ip"]))
    if entered["ds"] != 0:
        problems.append("DS=%04x, want 0000" % entered["ds"])
    if entered["bp"] != 0:
        problems.append("BP=%04x, want 0000" % entered["bp"])
    if entered["if"] != 1:
        problems.append("IF=%d, want 1" % entered["if"])
    boot_dev = m.byte(0x0584)
    if boot_dev != 0x80:
        problems.append("[0584]=%02x, want 80" % boot_dev)
    loaded = bytes(m.uc.mem_read(0x1FC00, 1024))
    if loaded != bytes(sec0) + sec1:
        problems.append("1FC0:0000..03FF does not match LBA 0..1")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "fixed-disk IPL1 loaded to 1FC0:0000 with [0584]=80h"


def case_ide_rom_pack(banks):
    """spec/option-rom/spec-ide-rom.md (image form, header
    and entry table): pc98ide.bin is exactly 8 KiB with the
    content FFh-filled beyond the linked span, bank 3 of the
    container carries the same 8 KiB at its head, the header
    carries the AA55h signature and 2Ah byte at 09h, the stub
    slots are CB 90 90 triples, and the four live entries are
    independent 3-byte near jumps landing at 40h or later."""
    rom = load_ide_rom()
    if rom is None:
        return "fail", "IDE ROM image not built (dist/banks/pc98ide.bin)"
    err = need_banks(banks)
    if err:
        return "fail", err
    problems = []
    if banks[3][:8192] != rom:
        problems.append("bank 3 head differs from pc98ide.bin")
    if rom[0x09:0x0C] != bytes([0x55, 0xAA, 0x2A]):
        problems.append("header at 09h = %s, want 55 aa 2a" % rom[0x09:0x0C].hex())
    for off in (0x00, 0x03, 0x06, 0x12, 0x1B, 0x1E, 0x21, 0x24,
                0x27, 0x2A, 0x2D, 0x30, 0x33, 0x36, 0x39, 0x3C):
        if rom[off:off + 3] != bytes([0xCB, 0x90, 0x90]):
            problems.append("stub slot at %02xh = %s, want cb 90 90"
                            % (off, rom[off:off + 3].hex()))
    for off in (0x0C, 0x0F, 0x15, 0x18):
        if rom[off] != 0xE9:
            problems.append("entry at %02xh starts %02x, want e9 (jmp rel16)"
                            % (off, rom[off]))
            continue
        rel = struct.unpack("<h", rom[off + 1:off + 3])[0]
        target = off + 3 + rel
        if not (0x40 <= target < 0x2000):
            problems.append("entry at %02xh targets %03xh, want 40h..1fffh"
                            % (off, target))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "8 KiB image, bank 3 carries it, header and entry table per spec"


def case_ide_rom_claim(banks):
    """Install + initialise contracts
    (spec/option-rom/spec-ide-rom.md): with the ROM mapped
    and a disk present, POST far-calls install, which writes
    D8h to the report cell at 04D8h and claims classes 0/8
    for D800h; initialise publishes unit 0 in DISK_EQUIP and
    the IDENTIFY geometry in the cache at 05F0h."""
    err = need_banks(banks)
    if err:
        return "fail", err
    rom = load_ide_rom()
    if rom is None:
        return "fail", "IDE ROM image not built (dist/banks/pc98ide.bin)"
    m = Machine(banks, media=None, ide_present=True, ide_rom=rom)
    run_post(m)
    problems = []
    if m.word(0x04B0) != 0xD800:
        problems.append("class 0 cell = %04x, want d800" % m.word(0x04B0))
    if m.word(0x04C0) != 0xD800:
        problems.append("class 8 cell = %04x, want d800" % m.word(0x04C0))
    if m.byte(0x04D8) != 0xD8:
        problems.append("report cell [04d8] = %02x, want d8" % m.byte(0x04D8))
    if m.byte(0x055D) != 0x01:
        problems.append("DISK_EQUIP upper byte = %02x, want 01 (unit 0)"
                        % m.byte(0x055D))
    cache = (m.word(0x05F0), m.word(0x05F2), m.word(0x05F4))
    if cache != (1505, 8, 17):
        problems.append("geometry cache = %r, want (1505, 8, 17)" % (cache,))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "install claimed classes 0/8, report D8h, unit 0 and cache published"


def case_ide_rom_firstclaim(banks):
    """First claim wins + publication follows ownership
    (spec/option-rom/spec-ide-rom.md, Install/Initialise):
    entered directly, the install entry leaves a pre-claimed
    class 0 cell untouched and claims only class 8; the
    initialise entry of a non-owning ROM still probes and
    publishes the geometry cache, but writes no DISK_EQUIP
    bit."""
    err = need_banks(banks)
    if err:
        return "fail", err
    rom = load_ide_rom()
    if rom is None:
        return "fail", "IDE ROM image not built (dist/banks/pc98ide.bin)"
    m = Machine(banks, media=None, ide_present=True, ide_rom=rom)
    m.uc.mem_write(0x04B0, struct.pack("<H", 0xC000))
    m.invoke(0xD800, 0x000C, regs={UC_X86_REG_BX: 0x04D8,
                                   UC_X86_REG_DS: 0})
    problems = []
    if m.word(0x04B0) != 0xC000:
        problems.append("class 0 cell = %04x, want c000 (pre-claim kept)"
                        % m.word(0x04B0))
    if m.word(0x04C0) != 0xD800:
        problems.append("class 8 cell = %04x, want d800" % m.word(0x04C0))
    if m.byte(0x04D8) != 0xD8:
        problems.append("report cell [04d8] = %02x, want d8" % m.byte(0x04D8))
    m.invoke(0xD800, 0x000F, regs={UC_X86_REG_DS: 0})
    if m.byte(0x055D) != 0x00:
        problems.append("DISK_EQUIP upper byte = %02x, want 00 "
                        "(non-owner publishes nothing)" % m.byte(0x055D))
    cache = (m.word(0x05F0), m.word(0x05F2), m.word(0x05F4))
    if cache != (1505, 8, 17):
        problems.append("geometry cache = %r, want (1505, 8, 17)" % (cache,))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "first claim wins; non-owning IDE publishes cache only"


def case_ide_rom_nodisk(banks):
    """ROM present, disk absent
    (spec/option-rom/spec-ide-rom.md): install still claims
    classes 0/8 for D800h and reports D8h, but initialise
    publishes no DISK_EQUIP bit and zeroes the geometry
    cache; the service answers SENSE for the absent unit
    with AH=60h/CF=1 and INITIALIZE with success."""
    err = need_banks(banks)
    if err:
        return "fail", err
    rom = load_ide_rom()
    if rom is None:
        return "fail", "IDE ROM image not built (dist/banks/pc98ide.bin)"
    m = Machine(banks, media=None, ide_present=False, ide_rom=rom)
    run_post(m)
    problems = []
    if m.word(0x04B0) != 0xD800 or m.word(0x04C0) != 0xD800:
        problems.append("classes 0/8 = %04x/%04x, want d800/d800"
                        % (m.word(0x04B0), m.word(0x04C0)))
    if m.byte(0x04D8) != 0xD8:
        problems.append("report cell [04d8] = %02x, want d8" % m.byte(0x04D8))
    if m.byte(0x055D) != 0x00:
        problems.append("DISK_EQUIP upper byte = %02x, want 00"
                        % m.byte(0x055D))
    cache = (m.word(0x05F0), m.word(0x05F2), m.word(0x05F4))
    if cache != (0, 0, 0):
        problems.append("geometry cache = %r, want (0, 0, 0)" % (cache,))
    out, cf = _ide_service_call(m, 0x04, al=0x00)
    if (out["AX"] >> 8, cf) != (0x60, 1):
        problems.append("SENSE absent unit: AH=%02x CF=%d, want 60/1"
                        % (out["AX"] >> 8, cf))
    out, cf = _ide_service_call(m, 0x03, al=0x00)
    if (out["AX"], cf) != (0x0000, 0):
        problems.append("INITIALIZE absent unit: AX=%04x CF=%d, want 0000/0"
                        % (out["AX"], cf))
    if m.byte(0x055D) != 0x00:
        problems.append("DISK_EQUIP upper byte after INITIALIZE = %02x, want 00"
                        % m.byte(0x055D))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "claimed but unpublished: no bit, zero cache, 60h SENSE"


def case_kbd_special(banks):
    """Non-ASCII make code 3Ah (Up arrow) enqueues as (AL=00h, AH=3Ah)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    m.kbd_rx += b"\x3a"
    seg, off = ivt(m, 0x09)
    m.invoke(seg, off)
    seg18, off18 = ivt(m, 0x18)
    m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0x0000})
    ax = m.uc.reg_read(UC_X86_REG_AX) & 0xFFFF
    if ax != 0x3A00:
        return "fail", "AH=00h returned AX=%04x, want 3a00" % ax
    return "pass", "make code 3Ah read back as AX=3A00h"


def case_kbd_xfer(banks):
    """NFER queues; a plain XFER stays out; CTRL+XFER queues as B5h.

    WX3 processes a plain XFER from its own INT 09h hook, so a
    queued copy made it convert twice and corrupt the prompt line.
    The NECAI front end reads CTRL+XFER from the queue instead."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    seg, off = ivt(m, 0x09)
    for code in (0x73, 0x35, 0xB5, 0x51, 0xD1):
        m.kbd_rx += bytes([code])
        m.invoke(seg, off)
    if m.byte(0x053A) & 0x08 == 0:
        return "fail", "GRPH state not set"
    if m.byte(0x0528) != 1:
        return "fail", "expected NFER only; queue count %d" % m.byte(0x0528)
    seg18, off18 = ivt(m, 0x18)
    m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0})
    actual = m.uc.reg_read(UC_X86_REG_AX) & 0xffff
    if actual != 0x5100:
        return "fail", "got %04x, expected 5100" % actual
    m.kbd_rx += bytes([0xF3])
    m.invoke(seg, off)
    if m.byte(0x053A) & 0x08 or m.byte(0x0528):
        return "fail", "GRPH break did not clear state or modified queue"
    for code in (0x74, 0x35, 0x35 | 0x80, 0x74 | 0x80):
        m.kbd_rx += bytes([code])
        m.invoke(seg, off)
    if m.byte(0x0528) != 1:
        return "fail", "CTRL+XFER queue count %d" % m.byte(0x0528)
    m.invoke(seg18, off18, regs={UC_X86_REG_AX: 0})
    actual = m.uc.reg_read(UC_X86_REG_AX) & 0xffff
    if actual != 0xB500:
        return "fail", "CTRL+XFER got %04x, expected b500" % actual
    return "pass", "NFER queued, XFER unqueued, CTRL+XFER is B500h"


def case_int1c_read(banks):
    """INT 1Ch AH=00h reads 6 bytes from uPD4990A RTC into ES:BX."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    m.uc.mem_write(0x30000, b"\xAA" * 6)
    seg1c, off1c = ivt(m, 0x1C)
    m.invoke(seg1c, off1c, regs={UC_X86_REG_AX: 0x0000,
                                 UC_X86_REG_ES: 0x3000,
                                 UC_X86_REG_BX: 0x0000})
    got = bytes(m.uc.mem_read(0x30000, 6))
    if got == b"\xAA" * 6:
        return "fail", "INT 1Ch AH=00h did not write to ES:BX"
    return "pass", "INT 1Ch AH=00h wrote 6 RTC bytes to ES:BX"


def case_int1c_read_4990(banks):
    """POST switches the calendar out of the 4993 reset
    format, so INT 1Ch AH=00h returns the device's true
    time, unprefixed (spec/bios/bios-functions.md, INT 1Ch).
    The stub device starts in the fork's reset state (mode
    FFh); with the mode left alone the read comes back
    nibble-shifted and this case fails."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    # 2026-12-09 (Wednesday) 16:45:30, as latch fields:
    # (year BCD, month, weekday, day, hour, minute, second).
    m.cal_time = (0x26, 12, 3, 0x09, 0x16, 0x45, 0x30)
    run_post(m)
    if m.cal_mode & 0x20:
        return "fail", "POST left the calendar in the 4993 " \
            "extended format (mode=%02x)" % m.cal_mode
    m.uc.mem_write(0x30000, b"\xAA" * 6)
    seg1c, off1c = ivt(m, 0x1C)
    m.invoke(seg1c, off1c, regs={UC_X86_REG_AX: 0x0000,
                                 UC_X86_REG_ES: 0x3000,
                                 UC_X86_REG_BX: 0x0000})
    got = bytes(m.uc.mem_read(0x30000, 6))
    want = bytes([0x26, (12 << 4) | 3, 0x09, 0x16, 0x45, 0x30])
    if got != want:
        return "fail", "INT 1Ch AH=00h returned %s, want %s" % (
            got.hex(), want.hex())
    return "pass", "POST selected the 4990 format and INT 1Ch " \
        "returned 2026-12-09 16:45:30"


def _case_selftest_entry(banks):
    return case_selftest()

# ------------------------------------------------------------------
# INT 1Ch calendar / interval timer (spec-1c-00.md .. spec-1c-03.md)
# and the INT 1Ah banked module (spec-1a-10.md .. spec-1a-bank.md)
# ------------------------------------------------------------------

_CAL_BLOCK = bytes([0x91, 0xC5, 0x28, 0x23, 0x59, 0x58])
_PRT_INIT_SEQ = [(0x37, 0x0D), (0x46, 0x82), (0x46, 0x00),
                 (0x46, 0x01), (0x46, 0x0F), (0x37, 0x0C)]


def _port_outs(m):
    return [(e[1], e[2]) for e in m.port_log if e[0] == "out"]


def case_cal_read(banks):
    """spec-1c-00.md: AH=00h stores the 6-byte BCD block at
    ES:BX (year, month|weekday, day, hour, minute, second)
    and preserves every register."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    m.clock.time = bytearray(_CAL_BLOCK)
    out = _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0055,
                              UC_X86_REG_BX: 0,
                              UC_X86_REG_CX: 0x1234,
                              UC_X86_REG_DX: 0x5678,
                              UC_X86_REG_ES: 0x2000})
    problems = []
    got = bytes(m.uc.mem_read(0x20000, 6))
    if got != _CAL_BLOCK:
        problems.append("block %s, want %s"
                        % (got.hex(), _CAL_BLOCK.hex()))
    if (out["AX"], out["CX"], out["DX"]) != (0x0055, 0x1234, 0x5678):
        problems.append("registers not preserved: %s" % out)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "calendar block read back in the spec layout"


def case_cal_write(banks):
    """spec-1c-01.md: AH=01h shifts the block into the clock
    (second first) and TIMESET commits it; a following read
    returns the same block."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x20000, _CAL_BLOCK)
    out = _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0155,
                              UC_X86_REG_BX: 0,
                              UC_X86_REG_CX: 0x1234,
                              UC_X86_REG_DX: 0x5678,
                              UC_X86_REG_ES: 0x2000})
    problems = []
    if bytes(m.clock.time) != _CAL_BLOCK:
        problems.append("chip holds %s, want %s"
                        % (bytes(m.clock.time).hex(),
                           _CAL_BLOCK.hex()))
    if (out["AX"], out["CX"], out["DX"]) != (0x0155, 0x1234, 0x5678):
        problems.append("registers not preserved: %s" % out)
    _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0000,
                        UC_X86_REG_BX: 0x0010,
                        UC_X86_REG_ES: 0x2000})
    if bytes(m.uc.mem_read(0x20010, 6)) != _CAL_BLOCK:
        problems.append("read-back after write differs")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "calendar write commits; read-back matches"


def case_timer_set(banks):
    """spec-1c-02.md: AH=02h stores CX at [058Ah] and the
    callback at the INT 07h vector, programs the PIT for a
    10 ms tick (77h=36h, 71h=00h,60h) and unmasks IRQ0;
    registers are preserved."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    out = _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0255,
                              UC_X86_REG_BX: 0x0400,
                              UC_X86_REG_CX: 0x1234,
                              UC_X86_REG_DX: 0x5678,
                              UC_X86_REG_ES: 0x3000})
    problems = []
    if m.word(0x058A) != 0x1234:
        problems.append("[058Ah]=%04x, want 1234" % m.word(0x058A))
    if ivt(m, 0x07) != (0x3000, 0x0400):
        problems.append("INT 07h vector %s, want (3000, 0400)"
                        % (ivt(m, 0x07),))
    outs = _port_outs(m)
    if (0x77, 0x36) not in outs:
        problems.append("no PIT control write 77h=36h")
    if [v for (p, v) in outs if p == 0x71] != [0x00, 0x60]:
        problems.append("PIT divisor writes %s, want [00, 60]"
                        % [v for (p, v) in outs if p == 0x71])
    if (0x02, 0x7C) not in outs:
        problems.append("no IRQ0 unmask write (02h=7C from the "
                        "POST mask 7Dh)")
    if (out["AX"], out["CX"], out["DX"]) != (0x0255, 0x1234, 0x5678):
        problems.append("registers not preserved: %s" % out)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "count/vector stored, PIT programmed, IRQ0 unmasked"


def case_timer_cont(banks):
    """spec-1c-03.md: AH=03h reloads the divisor (71h only,
    no 77h write) and refreshes the IRQ0 unmask, in the
    fresh state and while armed; [058Ah] is untouched and
    registers are preserved."""
    problems = []
    for armed in (False, True):
        m, err = _census_machine(banks)
        if err:
            return "fail", err
        if armed:
            _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0200,
                                UC_X86_REG_BX: 0,
                                UC_X86_REG_CX: 5,
                                UC_X86_REG_ES: 0x3000})
            del m.port_log[:]
        before = m.word(0x058A)
        out = _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0355,
                                  UC_X86_REG_CX: 0x1234,
                                  UC_X86_REG_DX: 0x5678})
        outs = _port_outs(m)
        tag = "armed" if armed else "fresh"
        if [v for (p, v) in outs if p == 0x71] != [0x00, 0x60]:
            problems.append("%s: divisor writes %s"
                            % (tag, [v for (p, v) in outs if p == 0x71]))
        if any(p == 0x77 for (p, v) in outs):
            problems.append("%s: unexpected 77h control write" % tag)
        if (0x02, 0x7C) not in outs:
            problems.append("%s: no IRQ0 unmask refresh" % tag)
        if m.word(0x058A) != before:
            problems.append("%s: [058Ah] changed" % tag)
        if (out["AX"], out["CX"], out["DX"]) != (0x0355, 0x1234, 0x5678):
            problems.append("%s: registers not preserved" % tag)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "continue sequence identical fresh and armed"


def case_timer_irq(banks):
    """spec-1c-02.md delivery: the vector-08h handler counts
    [058Ah] down; a non-final tick EOIs and runs the
    continue sequence; the final tick masks IRQ0, EOIs,
    reloads nothing and invokes the callback through
    INT 07h."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    # Callback stub at 3000:0000: mov byte [0600h], AAh; iret
    m.uc.mem_write(0x30000, bytes([0xC6, 0x06, 0x00, 0x06, 0xAA, 0xCF]))
    m.uc.mem_write(0x0600, b"\x00")
    _call_int(m, 0x1C, {UC_X86_REG_AX: 0x0200,
                        UC_X86_REG_BX: 0,
                        UC_X86_REG_CX: 2,
                        UC_X86_REG_ES: 0x3000})
    seg, off = ivt(m, 0x08)
    problems = []
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0xAAAA})
    if m.word(0x058A) != 1:
        problems.append("after tick 1 [058Ah]=%04x, want 1"
                        % m.word(0x058A))
    if m.byte(0x0600) != 0:
        problems.append("callback fired on a non-final tick")
    outs = _port_outs(m)
    if (0x00, 0x20) not in outs:
        problems.append("tick 1: no EOI (00h=20h)")
    if [v for (p, v) in outs if p == 0x71] != [0x00, 0x60]:
        problems.append("tick 1: no continue divisor reload")
    del m.port_log[:]
    m.invoke(seg, off, regs={UC_X86_REG_AX: 0xAAAA})
    if m.word(0x058A) != 0:
        problems.append("after tick 2 [058Ah]=%04x, want 0"
                        % m.word(0x058A))
    if m.byte(0x0600) != 0xAA:
        problems.append("callback not invoked at expiry")
    mask = m.pic[0x02]["mask"]
    if not (mask is not None and mask & 1):
        problems.append("IRQ0 not masked at expiry (mask %s)"
                        % ("??" if mask is None else "%02x" % mask))
    outs = _port_outs(m)
    if (0x00, 0x20) not in outs:
        problems.append("tick 2: no EOI")
    if any(p == 0x71 for (p, v) in outs):
        problems.append("tick 2: divisor reloaded on the final tick")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "countdown, continue, mask+EOI+callback at expiry"


def case_timer_freerun(banks):
    """spec/bios/harness-timer.md: the PIT/PIC model delivers a
    free-running IRQ0 to the BIOS INT 08h handler; the handler
    EOIs, counts [058Ah] down and chains to INT 07h at expiry."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, timer_irq=True)
    run_post(m)
    # Callback at 0000:1000h: inc word [0300h]; iret
    m.uc.mem_write(0x1000, bytes([0xFF, 0x06, 0x00, 0x03, 0xCF]))
    m.uc.mem_write(0x001C, struct.pack("<HH", 0x1000, 0x0000))
    m.uc.mem_write(0x0300, b"\x00\x00")
    m.uc.mem_write(0x058A, struct.pack("<H", 1))
    mask = m.pic[0x02]["mask"]
    m.port_out(0x02, (0xFF if mask is None else mask) & 0xFE)
    m.uc.reg_write(UC_X86_REG_DS, 0)
    m.uc.reg_write(UC_X86_REG_ES, 0)
    m.uc.reg_write(UC_X86_REG_SS, 0)
    m.uc.reg_write(UC_X86_REG_SP, 0x8000)
    m.uc.mem_write(0x2000, bytes([0xFB, 0xEB, 0xFE]))  # sti; jmp $
    m.stopped = None
    m.run(0, 0x2000, budget=1_000_000)
    problems = []
    if m.timer_ticks < 1:
        problems.append("no IRQ0 delivered")
    if m.word(0x0300) != 1:
        problems.append("INT 07h callback count %04x, want 1"
                        % m.word(0x0300))
    if not (m.pic[0x02]["mask"] is not None
            and m.pic[0x02]["mask"] & 1):
        problems.append("IRQ0 not masked at expiry")
    if (0x00, 0x20) not in _port_outs(m):
        problems.append("BIOS handler sent no EOI")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "free-running IRQ0 -> INT 08h EOI + INT 07h callback"


def case_timer_noop(banks):
    """spec-1c (census): AH>=04h returns at once -- no port
    traffic, no work-area change, registers preserved."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah in (0x04, 0x05, 0x80, 0xFF):
        n0 = len(m.port_log)
        out = _call_int(m, 0x1C, {UC_X86_REG_AX: (ah << 8) | 0x55,
                                  UC_X86_REG_BX: 0x1111,
                                  UC_X86_REG_CX: 0x2222,
                                  UC_X86_REG_DX: 0x3333})
        if (out["AX"], out["BX"], out["CX"], out["DX"]) !=                 ((ah << 8) | 0x55, 0x1111, 0x2222, 0x3333):
            problems.append("AH=%02xh: registers changed: %s"
                            % (ah, out))
        if len(m.port_log) != n0:
            problems.append("AH=%02xh: port traffic" % ah)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "AH>=04h immediate return"



DOS_ENTRY_STUB = bytes([
    0xFA,                       # cli
    0x31, 0xC0,                 # xor ax, ax
    0x8E, 0xD8,                 # mov ds, ax
    0x8E, 0xC0,                 # mov es, ax
    0xB8, 0x30, 0x00,           # mov ax, 0030h
    0x8E, 0xD0,                 # mov ss, ax
    0xBC, 0xFE, 0xFF,           # mov sp, 0FFFEh
    0xEA, 0x00, 0x00, 0x00, 0xF8,   # ljmp F800:0000
])


def case_dos_entry_pack(banks):
    """spec/bios/spec-dos-fixed-entry.md: the packaged bank 7
    carries the DOS fixed entries -- the warm re-entry
    prologue at window 611Eh (FD80:091Eh, the target every
    NEC MS-DOS IO.SYS far-jumps to on its return-to-BIOS
    exit) and the lone retf at window 7FECh (FD80:27ECh,
    the seat DOS forces into the INT 1Eh vector)."""
    err = need_banks(banks)
    if err:
        return "fail", err
    b7 = banks[7]
    problems = []
    got = b7[0x611E:0x611E + len(DOS_ENTRY_STUB)]
    if got != DOS_ENTRY_STUB:
        problems.append("bank 7 +611Eh = %s, want the re-entry "
                        "prologue %s" % (got.hex(), DOS_ENTRY_STUB.hex()))
    if b7[0x7FEC] != 0xCB:
        problems.append("bank 7 +7FECh = %02x, want CBh (retf)"
                        % b7[0x7FEC])
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "DOS fixed entries: prologue at 611Eh, retf at 7FECh"


def case_dos_entry_enter(banks):
    """spec/bios/spec-dos-fixed-entry.md, contract 1:
    entering at F800:611Eh from the DOS exit's state
    (DS = 0; SS:SP and every other register untrusted)
    must land on bios_entry with the POST stack
    (0030:FFFE) already loaded, and POST must proceed
    to the normal BASIC hand-over.  The drive starts
    after a completed POST (bank 7 in the window),
    scrambles every register the exit does not
    guarantee, and starts at the island."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    uc = m.uc
    seen = {}

    def hook(uc_, address, size, ud):
        if address == 0xF8000 and "entry" not in seen:
            seen["entry"] = (uc_.reg_read(UC_X86_REG_SS),
                             uc_.reg_read(UC_X86_REG_SP))
        if address == 0xE8000 and m.window == 7:
            seen["handover"] = True
            uc_.emu_stop()

    uc.hook_add(UC_HOOK_CODE, hook)
    for reg, val in ((UC_X86_REG_DS, 0x0000),
                     (UC_X86_REG_ES, 0x9999),
                     (UC_X86_REG_SS, 0x1111),
                     (UC_X86_REG_SP, 0x2222),
                     (UC_X86_REG_AX, 0xBEEF),
                     (UC_X86_REG_BX, 0xCAFE),
                     (UC_X86_REG_CX, 0x1234),
                     (UC_X86_REG_DX, 0x5678),
                     (UC_X86_REG_SI, 0x9ABC),
                     (UC_X86_REG_DI, 0xDEF0),
                     (UC_X86_REG_BP, 0x3456)):
        uc.reg_write(reg, val)
    uc.reg_write(UC_X86_REG_EFLAGS, 0x0202)   # IF=1: trust nothing
    m.run(0xF800, 0x611E)
    problems = []
    if "entry" not in seen:
        problems.append("bios_entry (F800:0000) never reached from 611Eh")
    elif seen["entry"] != (0x0030, 0xFFFE):
        problems.append("at bios_entry SS:SP = %04x:%04x, want "
                        "0030:FFFE (the island loads the POST stack "
                        "before the jump)" % seen["entry"])
    if "handover" not in seen:
        problems.append("POST did not reach the BASIC hand-over "
                        "after the re-entry")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "611Eh re-entry: POST stack at bios_entry, hand-over reached"


def case_dos_entry_thunk(banks):
    """spec/bios/spec-dos-fixed-entry.md, contract 2: the
    INT 1Eh seat at window 7FECh (FD80:27ECh) is a lone
    retf -- a far call there returns to the caller with
    every register and the flags untouched and the stack
    balanced.  (The genuine thunk calls an unidentified
    routine first; ours is deliberately a safe return,
    recorded as a divergence in the sheet.)"""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    uc = m.uc
    ret_seg, ret_off = 0x0800, 0x0200
    uc.mem_write(ret_seg * 16 + ret_off, b"\xF4")   # hlt cell
    ss, sp = 0x0900, 0x8000
    uc.mem_write(ss * 16 + sp - 4, struct.pack("<HH", ret_off, ret_seg))
    regs = (("AX", UC_X86_REG_AX, 0x1234),
            ("BX", UC_X86_REG_BX, 0x5678),
            ("CX", UC_X86_REG_CX, 0x9ABC),
            ("DX", UC_X86_REG_DX, 0xDEF0),
            ("SI", UC_X86_REG_SI, 0x1357),
            ("DI", UC_X86_REG_DI, 0x2468),
            ("BP", UC_X86_REG_BP, 0x1111),
            ("DS", UC_X86_REG_DS, 0x2222),
            ("ES", UC_X86_REG_ES, 0x3333))
    uc.reg_write(UC_X86_REG_SS, ss)
    uc.reg_write(UC_X86_REG_SP, sp - 4)
    for _name, reg, val in regs:
        uc.reg_write(reg, val)
    uc.reg_write(UC_X86_REG_EFLAGS, 0x0A03)
    flags_before = uc.reg_read(UC_X86_REG_EFLAGS) & 0x0FD5
    m.stop_addrs = {ret_seg * 16 + ret_off}
    m.run(0xF800, 0x7FEC)
    m.stop_addrs = set()
    problems = []
    if m.stopped != ret_seg * 16 + ret_off:
        problems.append("far call to F800:7FEC did not return to the "
                        "caller (stopped = %r)" % (m.stopped,))
    else:
        if uc.reg_read(UC_X86_REG_SP) != sp:
            problems.append("SP = %04x after retf, want %04x (stack "
                            "balanced)" % (uc.reg_read(UC_X86_REG_SP), sp))
        for name, reg, val in regs:
            got = uc.reg_read(reg)
            if got != val:
                problems.append("%s = %04x, want %04x (the thunk "
                                "touches nothing)" % (name, got, val))
        if uc.reg_read(UC_X86_REG_EFLAGS) & 0x0FD5 != flags_before:
            problems.append("EFLAGS changed across the thunk")
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "7FECh thunk: retf, registers/flags/stack preserved"
def case_prt_init(banks):
    """spec-1a-10.md: nibble 0 (AH=10h and the 90h/F0h
    aliases) runs the measured initialize sequence and
    returns AH = the final status bit 2."""
    problems = []
    for ah in (0x10, 0x90, 0xF0):
        for ready, want_ah in ((True, 1), (False, 0)):
            m, err = _census_machine(banks)
            if err:
                return "fail", err
            m.prt_ready = ready
            out = _call_int(m, 0x1A, {UC_X86_REG_AX: (ah << 8) | 0x41})
            outs = _port_outs(m)
            seq = [(p, v) for (p, v) in outs if p != 0x5F]
            tag = "AH=%02xh ready=%s" % (ah, ready)
            if seq != _PRT_INIT_SEQ:
                problems.append("%s: sequence %s" % (tag, seq))
            if sum(1 for (p, v) in outs if p == 0x5F) != 65536:
                problems.append("%s: delay is %d 5Fh writes, want 65536"
                                % (tag, sum(1 for (p, v) in outs
                                            if p == 0x5F)))
            if not m.port_log or m.port_log[-1] != ("in", 0x42):
                problems.append("%s: last op is not the status read"
                                % tag)
            if (out["AX"] >> 8) != want_ah or (out["AX"] & 0xFF) != 0x41:
                problems.append("%s: AX=%04x, want AH=%02x AL=41"
                                % (tag, out["AX"], want_ah))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "initialize sequence and status return, all aliases"


def case_prt_write(banks):
    """spec-1a-11.md: nibble 1 (AH=11h, 91h, F1h, B1h)
    writes AL to port 40h between the strobe pair
    (46h=0Eh, 46h=0Fh) and returns AX=010Fh."""
    problems = []
    for ah in (0x11, 0x91, 0xF1, 0xB1):
        m, err = _census_machine(banks)
        if err:
            return "fail", err
        out = _call_int(m, 0x1A, {UC_X86_REG_AX: (ah << 8) | 0x41,
                                  UC_X86_REG_BX: 0x1111,
                                  UC_X86_REG_CX: 0x2222})
        tag = "AH=%02xh" % ah
        if bytes(m.prt_data) != b"A":
            problems.append("%s: printer data %r, want b'A'"
                            % (tag, bytes(m.prt_data)))
        if [v for (p, v) in _port_outs(m) if p == 0x46] != [0x0E, 0x0F]:
            problems.append("%s: strobe writes %s"
                            % (tag, [v for (p, v) in _port_outs(m)
                                     if p == 0x46]))
        if out["AX"] != 0x010F:
            problems.append("%s: AX=%04x, want 010F" % (tag, out["AX"]))
        if (out["BX"], out["CX"]) != (0x1111, 0x2222):
            problems.append("%s: BX/CX not preserved" % tag)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "write + strobe + return, all aliases incl. B1h"


def case_prt_status(banks):
    """spec-1a-12.md: nibble 2 reads port 42h once and
    returns AH = its bit 2; AL is preserved."""
    problems = []
    for ready, want in ((True, 1), (False, 0)):
        m, err = _census_machine(banks)
        if err:
            return "fail", err
        m.prt_ready = ready
        out = _call_int(m, 0x1A, {UC_X86_REG_AX: 0x1241})
        if out["AX"] != (want << 8) | 0x41:
            problems.append("ready=%s: AX=%04x, want %04x"
                            % (ready, out["AX"], (want << 8) | 0x41))
        if m.port_log != [("in", 0x42)]:
            problems.append("ready=%s: port log %s, want one 42h read"
                            % (ready, m.port_log))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "status sense in both states"


def case_prt_string(banks):
    """spec-1a-30.md: AH=30h prints exactly CX bytes from
    ES:BX (a NUL inside the count is printed), advances BX
    by CX, ends with CX=0, AH=00h, AL=0Fh; CX=0 prints
    nothing and preserves AL."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x20000, b"A\x00B")
    out = _call_int(m, 0x1A, {UC_X86_REG_AX: 0x3000,
                              UC_X86_REG_BX: 0,
                              UC_X86_REG_CX: 3,
                              UC_X86_REG_DX: 0x5678,
                              UC_X86_REG_ES: 0x2000})
    problems = []
    if bytes(m.prt_data) != b"A\x00B":
        problems.append("printed %r, want b'A\\x00B'"
                        % bytes(m.prt_data))
    if (out["BX"], out["CX"]) != (3, 0):
        problems.append("BX=%04x CX=%04x, want 3/0"
                        % (out["BX"], out["CX"]))
    if out["AX"] != 0x000F:
        problems.append("AX=%04x, want 000F" % out["AX"])
    if out["DX"] != 0x5678:
        problems.append("DX not preserved")
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    out = _call_int(m, 0x1A, {UC_X86_REG_AX: 0x3041,
                              UC_X86_REG_BX: 0,
                              UC_X86_REG_CX: 0,
                              UC_X86_REG_ES: 0x2000})
    if bytes(m.prt_data) or out["AX"] != 0x0041:
        problems.append("CX=0: data %r AX=%04x, want none/0041"
                        % (bytes(m.prt_data), out["AX"]))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "counted string printed verbatim; CX=0 no-op"


def case_1a_default(banks):
    """spec-1a-bank.md: bit-4-clear AH values outside the
    cassette group and 30h return at once with AH=00h and
    no other effect."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah in (0x06, 0x07, 0x0E, 0x20, 0x40):
        n0 = len(m.port_log)
        out = _call_int(m, 0x1A, {UC_X86_REG_AX: (ah << 8) | 0x41,
                                  UC_X86_REG_BX: 0x1111,
                                  UC_X86_REG_CX: 0x2222,
                                  UC_X86_REG_DX: 0x3333})
        if (out["AX"], out["BX"], out["CX"], out["DX"]) != \
                (0x0041, 0x1111, 0x2222, 0x3333):
            problems.append("AH=%02xh: %s" % (ah, out))
        if len(m.port_log) != n0:
            problems.append("AH=%02xh: port traffic" % ah)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "legacy default returns AH=00h"


def case_1a_stubs(banks):
    """spec-1a-bank.md: nibbles 3, 4, C are stubs and
    5, 6, E, F return AH=00h with no effect in the
    reference (device-absent) state."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []
    for ah in (0x13, 0x14, 0x15, 0x16, 0x1C, 0x1E, 0x1F):
        n0 = len(m.port_log)
        out = _call_int(m, 0x1A, {UC_X86_REG_AX: (ah << 8) | 0x41,
                                  UC_X86_REG_BX: 0x1111,
                                  UC_X86_REG_CX: 0x2222})
        if out["AX"] != 0x0041 or out["BX"] != 0x1111 \
                or out["CX"] != 0x2222:
            problems.append("AH=%02xh: %s" % (ah, out))
        if len(m.port_log) != n0:
            problems.append("AH=%02xh: port traffic" % ah)
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "stub nibbles return AH=00h"


def case_1a_gates(banks):
    """spec-1a-bank.md: the device nibbles' gates and
    returns.  Absent (both flags clear): 7, 8, 9, A, B, D
    are AH=00h no-ops.  Nibble 9 senses both flags
    (00/01/81h in the states set up here); D returns 06h
    under [05B3h] bit 7; 7/8/B return AH=04h, AL=4Dh
    under their gate -- on this harness's open bus every
    status read is FFh and the transform of FFh is 044Dh
    (the present-state protocol is CORE-1A-PRESENT);
    nibble A runs its two device writes and the printer
    initialize under [0458h] bit 1."""
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    problems = []

    def call(ah):
        n0 = len(m.port_log)
        out = _call_int(m, 0x1A, {UC_X86_REG_AX: (ah << 8) | 0x41})
        return out["AX"], len(m.port_log) - n0

    for ah in (0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1D):
        ax, nports = call(ah)
        if ax != 0x0041 or nports:
            problems.append("absent AH=%02xh: AX=%04x ports=%d"
                            % (ah, ax, nports))
    m.uc.mem_write(0x0458, bytes([0x02]))
    ax, _ = call(0x19)
    if ax != 0x0141:
        problems.append("9h [0458h] only: AX=%04x, want 0141" % ax)
    ax, _ = call(0x17)
    if ax != 0x044D:
        problems.append("7h present: AX=%04x, want 044D" % ax)
    ax, _ = call(0x18)
    if ax != 0x044D:
        problems.append("8h present: AX=%04x, want 044D" % ax)
    m.uc.mem_write(0x05B3, bytes([0x80]))
    # The 7h call above recorded the full mode ([0458h]
    # bit 2), which the 9h readout also reports; reset the
    # cell to the state this check sets up.
    m.uc.mem_write(0x0458, bytes([0x02]))
    ax, _ = call(0x19)
    if ax != 0x8141:
        problems.append("9h both flags: AX=%04x, want 8141" % ax)
    ax, _ = call(0x1D)
    if ax != 0x0641:
        problems.append("Dh present: AX=%04x, want 0641" % ax)
    m.uc.mem_write(0x0458, bytes([0x00]))
    ax, _ = call(0x19)
    if ax != 0x0041:
        problems.append("9h [05B3h] only: AX=%04x, want 0041" % ax)
    ax, _ = call(0x1B)
    if ax != 0x044D:
        problems.append("Bh present: AX=%04x, want 044D" % ax)
    # Nibble A: fresh machine, [0458h] bit 1 set.
    m, err = _census_machine(banks)
    if err:
        return "fail", err
    m.uc.mem_write(0x0458, bytes([0x02]))
    out = _call_int(m, 0x1A, {UC_X86_REG_AX: 0x1A41})
    outs = _port_outs(m)
    if outs[:2] != [(0x142, 0x04), (0x149, 0x00)]:
        problems.append("Ah: device writes %s" % outs[:2])
    seq = [(p, v) for (p, v) in outs if p != 0x5F][2:]
    if seq != _PRT_INIT_SEQ:
        problems.append("Ah: init sequence %s" % seq)
    if out["AX"] != 0x0141:
        problems.append("Ah: AX=%04x, want 0141" % out["AX"])
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "gates, sense returns and nibble-A sequence"

def case_1a_present(banks):
    """spec-1a-bank.md (the 2026-12-06 present-state round)
    and spec-parallel-1284.md: with the 1284 stub present,
    the device nibbles run the measured protocol -- the
    conversion-adapter test, the mode-set sequences, the
    status transform, and the work-area mode bookkeeping
    ([0458h] bit 2 = the recorded current mode, [05B3h]
    bit 5 = I/O mode in effect)."""
    problems = []

    def machine(f1=0, f2=0):
        m, err = _census_machine(banks)
        if err:
            return None, err
        m.pp1284.present = True
        if f1:
            m.uc.mem_write(0x0458, bytes([f1]))
        if f2:
            m.uc.mem_write(0x05B3, bytes([f2]))
        return m, None

    def call(m, ah):
        n0 = len(m.port_log)
        out = _call_int(m, 0x1A, {UC_X86_REG_AX: (ah << 8) | 0x41})
        outs = [(e[1], e[2]) for e in m.port_log[n0:]
                if e[0] == "out" and 0x140 <= e[1] <= 0x14E]
        return out["AX"], outs

    TEST = [(0x149, 0x10), (0x14E, 0x00), (0x142, 0x04),
            (0x140, 0x7F), (0x140, 0xFF), (0x142, 0x04),
            (0x149, 0x00)]
    SET7 = [(0x149, 0x10), (0x14E, 0x00), (0x142, 0x04),
            (0x142, 0x00), (0x142, 0x04)]

    # Nibble 7 from the simple mode: test + set sequence.
    m, err = machine(f1=0x02)
    if err:
        return "fail", err
    ax, outs = call(m, 0x17)
    if ax != 0x05FD:
        problems.append("7h: AX=%04x, want 05FD" % ax)
    if outs != TEST + SET7:
        problems.append("7h: writes %s" % (outs,))
    if m.pp1284.mode != 0x10 or not (m.byte(0x458) & 0x04):
        problems.append("7h: mode=%02x [0458h]=%02x"
                        % (m.pp1284.mode, m.byte(0x458)))
    if m.pp1284.status_reads != 3:
        problems.append("7h: %d status reads, want 3"
                        % m.pp1284.status_reads)

    # Nibble 7 with the full mode already recorded: the
    # short sequence (no mode-register writes).
    m, err = machine(f1=0x06)
    if err:
        return "fail", err
    ax, outs = call(m, 0x17)
    if outs != [(0x142, 0x04), (0x140, 0x7F), (0x140, 0xFF),
                (0x14E, 0x00), (0x142, 0x04), (0x142, 0x00),
                (0x142, 0x04)]:
        problems.append("7h short: writes %s" % (outs,))
    if ax != 0x05FD:
        problems.append("7h short: AX=%04x, want 05FD" % ax)

    # The adapter signature (status bit 1 follows data
    # bit 7): AH=06h, AL preserved, mode restored.
    m, err = machine(f1=0x02)
    if err:
        return "fail", err
    m.pp1284.status_script = [0x00, 0xFF]
    ax, _ = call(m, 0x17)
    if ax != 0x0641 or m.pp1284.mode != 0x00:
        problems.append("7h adapter: AX=%04x mode=%02x"
                        % (ax, m.pp1284.mode))

    # Nibble 8 from the simple mode: switch, read, restore;
    # the recorded mode is untouched.
    m, err = machine(f1=0x02)
    if err:
        return "fail", err
    ax, outs = call(m, 0x18)
    if ax != 0x05FD:
        problems.append("8h: AX=%04x, want 05FD" % ax)
    if outs != TEST + [(0x149, 0x10), (0x142, 0x04),
                       (0x142, 0x04), (0x149, 0x00)]:
        problems.append("8h: writes %s" % (outs,))
    if m.pp1284.mode != 0x00 or m.byte(0x458) != 0x02:
        problems.append("8h: mode=%02x [0458h]=%02x"
                        % (m.pp1284.mode, m.byte(0x458)))

    # Nibble 8 in the full mode already: one bare read.
    m, err = machine(f1=0x06)
    if err:
        return "fail", err
    m.pp1284.mode = 0x10
    ax, outs = call(m, 0x18)
    if ax != 0x05FD or outs or m.pp1284.status_reads != 1:
        problems.append("8h full: AX=%04x writes %s reads %d"
                        % (ax, outs, m.pp1284.status_reads))

    # Nibble B: the I/O-mode set (ECR 20h, [05B3h] bit 5).
    m, err = machine(f2=0x80)
    if err:
        return "fail", err
    ax, outs = call(m, 0x1B)
    if ax != 0x05FD:
        problems.append("Bh: AX=%04x, want 05FD" % ax)
    if outs != TEST + [(0x149, 0x10), (0x14E, 0x20),
                       (0x142, 0x04), (0x142, 0x00), (0x142, 0x04)]:
        problems.append("Bh: writes %s" % (outs,))
    if m.byte(0x5B3) != 0xA0 or not (m.byte(0x458) & 0x04):
        problems.append("Bh: [05B3h]=%02x [0458h]=%02x"
                        % (m.byte(0x5B3), m.byte(0x458)))

    # The status transform at swept points (raw status).
    for raw, want in ((0x00, 0x05B0), (0xFF, 0x044D),
                      (0x02, 0x03A0), (0xDF, 0x006D),
                      (0xC8, 0x05FD)):
        m, err = machine(f1=0x02)
        if err:
            return "fail", err
        m.pp1284.raw_status = raw
        ax, _ = call(m, 0x17)
        if ax != want:
            problems.append("xform %02x: AX=%04x, want %04x"
                            % (raw, ax, want))

    # Nibble 9: the full readout (both cells' high bits).
    m, err = machine(f1=0x06, f2=0xE0)
    if err:
        return "fail", err
    ax, _ = call(m, 0x19)
    if ax != 0xE341:
        problems.append("9h full: AX=%04x, want E341" % ax)
    m, err = machine(f1=0x02, f2=0x20)
    if err:
        return "fail", err
    ax, _ = call(m, 0x19)
    if ax != 0x2141:
        problems.append("9h mode bit: AX=%04x, want 2141" % ax)

    # Nibble C: an equipped block answers the mode error.
    m, err = machine(f2=0x80)
    if err:
        return "fail", err
    ax, outs = call(m, 0x1C)
    if ax != 0x0641 or outs:
        problems.append("Ch: AX=%04x writes %s" % (ax, outs))

    # Nibble A: the mode bookkeeping clears (full-mode bit
    # and the I/O bit), the return is the initialize's.
    m, err = machine(f1=0x06, f2=0xA0)
    if err:
        return "fail", err
    ax, _ = call(m, 0x1A)
    if ax != 0x0141 or m.byte(0x458) != 0x02 or m.byte(0x5B3) != 0x80:
        problems.append("Ah: AX=%04x [0458h]=%02x [05B3h]=%02x"
                        % (ax, m.byte(0x458), m.byte(0x5B3)))
    if problems:
        return "fail", "; ".join(problems)
    return "pass", "adapter test, mode sets, transform, bookkeeping"


def case_post_1284(banks):
    """spec-parallel-1284.md: POST probes the mode
    register's bit 4 both ways; a present block publishes
    [0458h] bit 1 and [05B3h] bit 7, an absent one leaves
    both clear."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks)
    m.pp1284.present = True
    run_post(m)
    if not (m.byte(0x458) & 0x02) or not (m.byte(0x5B3) & 0x80):
        return "fail", "present: [0458h]=%02x [05B3h]=%02x, want bits set" \
            % (m.byte(0x458), m.byte(0x5B3))
    m = Machine(banks)
    run_post(m)
    if (m.byte(0x458) & 0x02) or (m.byte(0x5B3) & 0x80):
        return "fail", "absent: [0458h]=%02x [05B3h]=%02x, want bits clear" \
            % (m.byte(0x458), m.byte(0x5B3))
    return "pass", "the bit-4 flip probe publishes both gate flags"


def case_lio_f990_table(banks):
    """spec/basic/graphics-lio.md (F9900h entry table,
    2026-12-19): the ROM publishes the implemented graph-LIO
    services at F990:0000 in the genuine table format.  After
    a DOS-style IVT clear, installing the table records and
    invoking the installed vectors reaches GINIT (A0h),
    GSCREEN (A1h) and GPSET (A6h) without trapping."""
    err = need_banks(banks)
    if err:
        return "fail", err
    m = Machine(banks, media=None)
    run_post(m)
    problems = []
    if bytes(m.uc.mem_read(0xF9901, 3)) != b"\0\0\0":
        problems.append("table header tail bytes are not zero")
    count = m.byte(0xF9900)
    if count != 16:
        return "fail", "F9900 entry count %d, want 16" % count
    entries = {}
    for i in range(count):
        vec = m.word(0xF9904 + i * 4)
        off = m.word(0xF9906 + i * 4)
        if vec != 0xA0 + i:
            problems.append("slot %d vector %02xh, want %02xh"
                            % (i, vec, 0xA0 + i))
        if vec in entries:
            problems.append("duplicate vector %02xh in table" % vec)
        entries[vec] = off
    want = set(range(0xA0, 0xB0))
    if set(entries) != want:
        problems.append("table vectors %s, want %s"
                        % (sorted(entries), sorted(want)))
    table_phys = 0xF9900
    for vec, off in sorted(entries.items()):
        tramp = bytes(m.uc.mem_read(table_phys + off, 5))
        if len(tramp) != 5 or tramp[0] != 0xEA or \
                struct.unpack_from("<H", tramp, 3)[0] != 0xF800:
            problems.append("vector %02xh offset %04xh is not "
                            "an F800 trampoline: %s"
                            % (vec, off, tramp.hex()))
    # Simulate DOS clearing the high vectors, then installing the
    # ROM table exactly as a caller does.
    for vec in want:
        m.uc.mem_write(vec * 4, struct.pack("<HH", 0x5D5A, 0x0060))
    for vec, off in entries.items():
        m.uc.mem_write(vec * 4, struct.pack("<HH", off, 0xF990))

    del m.port_log[:]
    ax_in = 0x12A5
    out = _call_int(m, 0xA0, {UC_X86_REG_AX: ax_in})
    if out["AX"] != 0x00A5:
        problems.append("GINIT AX=%04x, want 00a5 (AH=00, AL kept)"
                        % out["AX"])
    if [m.byte(0x5D0 + i) for i in range(8)] != [7, 0, 0, 0, 0, 0, 0, 1]:
        problems.append("GINIT state cells = %s"
                        % [m.byte(0x5D0 + i) for i in range(8)])
    if (m.word(0x5D8), m.word(0x5DA),
            m.word(0x5DC), m.word(0x5DE)) != (0, 0, 639, 399):
        problems.append("GINIT viewport %s"
                        % ((m.word(0x5D8), m.word(0x5DA),
                            m.word(0x5DC), m.word(0x5DE)),))
    outs = _port_outs(m)
    for pair in ((0x6A, 0), (0xA8, 0x37), (0xAA, 0x15),
                 (0xAC, 0x26), (0xAE, 0x04), (0x6C, 0)):
        if pair not in outs:
            problems.append("GINIT missed out %02x=%02x" % pair)

    # A1 GSCREEN minimal observed form (0,0): draw page 0 + START.
    m.uc.mem_write(0x0800 * 16 + 0x0100, b"\0\0\0\0")
    del m.port_log[:]
    out = _call_int(m, 0xA1,
                    {UC_X86_REG_AX: 0x1234,
                     UC_X86_REG_BX: 0x0100,
                     UC_X86_REG_DS: 0x0800})
    outs = _port_outs(m)
    if (0xA6, 0x00) not in outs or (0xA2, 0x0D) not in outs:
        problems.append("GSCREEN (0,0) outs %s" % outs)
    if out["AX"] != 0x1234:
        problems.append("GSCREEN AX=%04x, want preserved 1234"
                        % out["AX"])

    # A6 GPSET via the installed F990 vector writes (0,0)=colour 1.
    m.uc.mem_write(0x0800 * 16 + 0x0100,
                   struct.pack("<HHB", 0, 0, 1) + b"\0")
    out = _call_int(m, 0xA6,
                    {UC_X86_REG_AX: 0x015A,
                     UC_X86_REG_BX: 0x0100,
                     UC_X86_REG_DS: 0x0800})
    if out["AX"] != 0x005A:
        problems.append("GPSET AX=%04x, want 005a" % out["AX"])
    if (m.byte(0xA8000) & 0x80) == 0:
        problems.append("GPSET did not set plane-0 bit at (0,0)")
    if (m.byte(0xB0000) & 0x80) or (m.byte(0xB8000) & 0x80):
        problems.append("GPSET set bits outside plane 0")
    # AD GPUT2 minimal stub returns AH=00h with AL preserved.
    out = _call_int(m, 0xAD,
                    {UC_X86_REG_AX: 0x015A,
                     UC_X86_REG_BX: 0x0100,
                     UC_X86_REG_DS: 0x0800})
    if out["AX"] != 0x005A:
        problems.append("GPUT2 AX=%04x, want 005a" % out["AX"])
    if problems:
        return "fail", "; ".join(problems)
    return "pass", ("F990 table lists A0h-A8h, ADh; DOS-style reinstall "
                    "reaches GINIT/GSCREEN/GPSET/GPUT2 without trapping")


CASE_FUNCS = {
    "CORE-SELFTEST": _case_selftest_entry,
    "CORE-POST-WA": case_post_wa,
    "CORE-POST-IVT-FILL": case_post_ivt_fill,
    "CORE-POST-CURSOR": case_post_cursor,
    "CORE-DISP-CLEAR": case_disp_clear,
    "CORE-DISP-MODE": case_disp_mode,
    "CORE-DISP-ATRSEL": case_disp_atrsel,
    "CORE-DISP-CURSOR": case_disp_cursor,
    "CORE-DISP-START": case_disp_start,
    "CORE-KBD-READ": case_kbd_read,
    "CORE-KBD-BLOCK": case_kbd_block,
    "CORE-KBD-DEQUEUE": case_kbd_dequeue,
    "CORE-KBD-SENSE": case_kbd_sense,
    "CORE-KBD-SHIFT": case_kbd_shift,
    "CORE-IPL-HANDOFF": case_ipl_handoff,
    "CORE-KCG-MODE": case_kcg_mode,
    "CORE-FONT-READ-ANK": case_font_read_ank,
    "CORE-FONT-READ-KANJI": case_font_read_kanji,
    "CORE-FONT-GAIJI": case_font_gaiji,
    "CORE-BUZZER": case_buzzer,
    "CORE-DISP-AREA-MULT": case_disp_area_mult,
    "CORE-RS232C-SET": case_rs232c_set,
    "CORE-RS232C-RECEIVE": case_rs232c_receive,
    "CORE-MOUSE-8255": case_mouse_8255,
    "CORE-MOUSE-IRQ": case_mouse_irq,
    "CORE-FD-VERIFY": case_fd_verify,
    "CORE-FD-DIAGREAD": case_fd_diagread,
    "CORE-FD-SHALLOW-STACK": case_fd_shallow_stack,
    "CORE-FD-PRESERVES-TEXT-VRAM": case_fd_preserves_text_vram,
    "CORE-INT1B-CALLER-STACK": case_int1b_caller_stack,
    "CORE-FD-SENSE": case_fd_sense,
    "CORE-FD-READID": case_fd_readid,
    "CORE-FD-RESULTPUB": case_fd_resultpub,
    "CORE-FD-BOUNCE": case_fd_bounce,
    "CORE-DOS-ENTRY-PACK": case_dos_entry_pack,
    "CORE-DOS-ENTRY-ENTER": case_dos_entry_enter,
    "CORE-DOS-ENTRY-THUNK": case_dos_entry_thunk,
    "CORE-FD-BADCMD": case_fd_badcmd,
    "CORE-FD-STALE-N": case_fd_stale_n,
    "CORE-FD-FORMAT-PARAM": case_fd_format_param,
    "CORE-FD-MODESET": case_fd_modeset,
    "CORE-FD-STACK-OVERLAP": case_fd_stack_overlap,
    "CORE-FD-UNITMAP": case_fd_unitmap,
    "CORE-FD-UNREG": case_fd_unreg,
    "CORE-FD-IFACE-INIT": case_fd_iface_init,
    "CORE-FD-N0-WALK": case_fd_n0_walk,
    "CORE-FD-N1-WALK": case_fd_n1_walk,
    "CORE-FD-NOREADY": case_fd_noready,
    "CORE-IPL-HANDOFF-N1": case_ipl_handoff_n1,
    "CORE-FD-FORMAT-MEDIA": case_fd_format_media,
    "CORE-FD-WRITE": case_fd_write,
    "CORE-FD-DMA-READ": case_fd_dma_read,
    "CORE-FD-DMA-WRITE": case_fd_dma_write,
    "CORE-FD-FORMAT": case_fd_format,
    "CORE-FD-MIXED-N": case_fd_mixed_n,
    "CORE-FD-DUPVIEW-READ": case_fd_dupview_read,
    "CORE-FD-CL-SEEK-READ": case_fd_cl_seek_read,
    "CORE-FD-SLOT-DISPATCH": case_fd_slot_dispatch,
    "CORE-FD-POS-SEEK": case_fd_pos_seek,
    "CORE-FD-HEAD-XOR": case_fd_head_xor,
    "CORE-FD-MODE144": case_fd_mode144,
    "CORE-IDE-POST-PRESENT": case_ide_post_present,
    "CORE-IDE-POST-ABSENT": case_ide_post_absent,
    "CORE-IDE-SENSE": case_ide_sense,
    "CORE-IDE-EXTSENSE": case_ide_extended_sense,
    "CORE-IDE-LBA-READ": case_ide_lba_read,
    "CORE-IDE-UNIT1": case_ide_unit1,
    "CORE-IDE-UNIT1-WRITE": case_ide_unit1_write,
    "CORE-IDE-UNIT1-ABSENT": case_ide_unit1_absent,
    "CORE-IDE-UNIT1-ONLY": case_ide_unit1_only,
    "CORE-IDE-UNIT1-INIT": case_ide_unit1_initialize,
    "CORE-IDE-CHS-READ": case_ide_chs_read,
    "CORE-IDE-WRITE-ERRORS": case_ide_write_and_errors,
    "CORE-IDE-ATA-ERRORS": case_ide_ata_errors,
    "CORE-IDE-VERIFY": case_ide_verify,
    "CORE-IDE-FORMAT": case_ide_format,
    "CORE-IDE-FORMAT-ERRORS": case_ide_format_errors,
    "CORE-IDE-IPL": case_ide_ipl,
    "CORE-IDE-ROM-PACK": case_ide_rom_pack,
    "CORE-IDE-ROM-CLAIM": case_ide_rom_claim,
    "CORE-IDE-ROM-FIRSTCLAIM": case_ide_rom_firstclaim,
    "CORE-IDE-ROM-NODISK": case_ide_rom_nodisk,
    "CORE-KBD-SPECIAL": case_kbd_special,
    "CORE-KBD-XFER": case_kbd_xfer,
    "CORE-INT1C-READ": case_int1c_read,
    "CORE-INT1C-READ-4990": case_int1c_read_4990,
    "CORE-TIMER-SET": case_timer_set,
    "CORE-TIMER-CONT": case_timer_cont,
    "CORE-TIMER-IRQ": case_timer_irq,
    "CORE-TIMER-FREERUN": case_timer_freerun,
    "CORE-TIMER-NOOP": case_timer_noop,
    "CORE-POST-BIOSFLAG1": case_post_biosflag1,
    "CORE-POST-EXTMEM-NONE": case_post_extmem_none,
    "CORE-POST-EXTMEM-16M": case_post_extmem_16m,
    "CORE-POST-EXTMEM-32M": case_post_extmem_32m,
    "CORE-POST-A20-HANDOVER": case_post_a20_handover,
    "CORE-POST-PIC-HANDOVER": case_post_pic_handover,
    "CORE-POST-TIMER-ARM": case_post_timer_arm,
    "CORE-POST-INT08-EOI": case_post_int08_eoi,
    "CORE-POST-INT0A-EOI": case_post_int0a_eoi,
    "CORE-ITF-A20-RESTORE": case_itf_a20_restore,
    "CORE-ITF-PACK": case_itf_pack,
    "CORE-ITF-DISP": case_itf_disp,
    "CORE-ITF-NOSUM": case_itf_nosum,
    "CORE-ITF-MENU": case_itf_menu,
    "CORE-ITF-MENU-AMBIENT": case_itf_menu_ambient,
    "CORE-POST-BANNER": case_post_banner,
    "CORE-INT1F-NOOP": case_int1f_noop,
    "CORE-INT1F-MOVE-LOW": case_int1f_move_low,
    "CORE-INT1F-MOVE-EXT": case_int1f_move_ext,
    "CORE-INT1F-MOVE-WRAP": case_int1f_move_wrap,
    "CORE-INT1F-MOVE-LIMIT": case_int1f_move_limit,
    "CORE-INT1F-SHALLOW-STACK": case_int1f_shallow_stack,
    "CORE-INT1F-SHARED-STACK": case_int1f_shared_stack,
    "CORE-INT1F-NESTED": case_int1f_nested,
    "CORE-INT1F-DISPATCH": case_int1f_dispatch,
    "CORE-FD-IPL-SNAPSHOT": case_fd_ipl_snapshot,
    "CORE-GFX-START": case_gfx_start,
    "CORE-GFX-STOP": case_gfx_stop,
    "CORE-GFX-AREA": case_gfx_area,
    "CORE-GFX-PALETTE": case_gfx_palette,
    "CORE-GFX-BORDER": case_gfx_border,
    "CORE-GFX-DOTW": case_gfx_dotw,
    "CORE-GFX-DOTR": case_gfx_dotr,
    "CORE-GFX-LINE": case_gfx_line,
    "CORE-GFX-RECT": case_gfx_rect,
    "CORE-GFX-ARC": case_gfx_arc,
    "CORE-GFX-TEXT": case_gfx_text,
    "CORE-GFX-MODE": case_gfx_mode,
    "CORE-LIO-F990-TABLE": case_lio_f990_table,
    "CORE-CMT-OPEN": case_cmt_open,
    "CORE-CMT-RECV": case_cmt_recv,
    "CORE-CMT-XMIT": case_cmt_xmit,
    "CORE-CMT-LOAD": case_cmt_load,
    "CORE-CMT-LOAD-TRUNC": case_cmt_load_trunc,
    "CORE-CMT-LOAD-BIG": case_cmt_load_big,
    "CORE-CAL-READ": case_cal_read,
    "CORE-CAL-WRITE": case_cal_write,
    "CORE-PRT-INIT": case_prt_init,
    "CORE-PRT-WRITE": case_prt_write,
    "CORE-PRT-STATUS": case_prt_status,
    "CORE-PRT-STRING": case_prt_string,
    "CORE-1A-DEFAULT": case_1a_default,
    "CORE-1A-STUBS": case_1a_stubs,
    "CORE-1A-GATES": case_1a_gates,
    "CORE-1A-PRESENT": case_1a_present,
    "CORE-POST-1284": case_post_1284,
}


_WORKER_BANKS = None


def _init_worker(banks):
    global _WORKER_BANKS
    _WORKER_BANKS = banks


def _run_case_item(cid):
    func = CASE_FUNCS.get(cid)
    if func is None:
        return cid, "fail", "unknown core case"
    try:
        status, detail = func(_WORKER_BANKS)
    except Exception as exc:  # harness error: report, do not hide
        status, detail = "fail", "harness error: %r" % (exc,)
    return cid, status, detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("-j", "--jobs", type=int, default=0,
                    help="worker processes (0 = auto, 1 = serial)")
    args = ap.parse_args()
    banks = load_banks()
    case_ids = [c.strip() for c in args.cases.split(",") if c.strip()]
    jobs = args.jobs if args.jobs > 0 else (os.cpu_count() or 1)
    if args.verbose or len(case_ids) <= 1:
        jobs = 1
    else:
        jobs = min(jobs, len(case_ids))

    if jobs == 1:
        _init_worker(banks)
        for cid in case_ids:
            _, status, detail = _run_case_item(cid)
            print(json.dumps({"case": cid, "status": status,
                              "detail": detail}), flush=True)
        return 0

    if banks is not None and any(cid.startswith("CORE-FD-") for cid in case_ids):
        _get_fd_snap(banks)

    with ProcessPoolExecutor(
        max_workers=jobs,
        initializer=_init_worker,
        initargs=(banks,),
    ) as pool:
        futures = [pool.submit(_run_case_item, cid) for cid in case_ids]
        for fut in as_completed(futures):
            cid, status, detail = fut.result()
            print(json.dumps({"case": cid, "status": status,
                              "detail": detail}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
