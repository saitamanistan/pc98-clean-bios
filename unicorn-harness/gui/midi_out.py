# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lightweight MIDI stream parser and Windows winmm.dll output backend."""

import ctypes
import sys
import time


def _channel_msg_len(status):
    hi = status & 0xF0
    if hi in (0xC0, 0xD0):
        return 2
    if hi in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
        return 3
    return 0


class MidiStreamParser:
    """Parse raw MIDI bytes (including running status and SysEx)."""

    def __init__(self, on_short=None, on_sysex=None):
        self.on_short = on_short
        self.on_sysex = on_sysex
        self._running_status = 0
        self._msg = bytearray()
        self._expected = 0
        self._in_sysex = False
        self._sysex = bytearray()
        self.bytes_seen = 0
        self.short_count = 0
        self.note_on_count = 0
        self.sysex_count = 0
        self.recent_events = []
        self.first_events = []
        self.recent_sysex = []
        self.cc_counts = {}
        self._t0 = None
        self.active_notes = [set() for _ in range(16)]
        self.programs = [0] * 16
        self.volumes = [100] * 16
        self.expressions = [127] * 16
        self.bank_msb = [0] * 16
        self.bank_lsb = [0] * 16

    def reset(self):
        self._running_status = 0
        self._msg.clear()
        self._expected = 0
        self._in_sysex = False
        self._sysex.clear()
        for s in self.active_notes:
            s.clear()
        for i in range(16):
            self.expressions[i] = 127
            self.bank_msb[i] = 0
            self.bank_lsb[i] = 0

    def clear_stats(self):
        self.bytes_seen = 0
        self.short_count = 0
        self.note_on_count = 0
        self.sysex_count = 0
        self.recent_events.clear()
        self.first_events.clear()
        self.recent_sysex.clear()
        self.cc_counts.clear()
        self._t0 = None

    def _record_event(self, text):
        if self._t0 is None:
            self._t0 = time.monotonic()
        if len(self.first_events) < 200:
            dt_ms = int((time.monotonic() - self._t0) * 1000)
            self.first_events.append(f"+{dt_ms}ms {text}")
        self.recent_events.append(text)
        if len(self.recent_events) > 64:
            del self.recent_events[:-64]

    def feed(self, data):
        for b in data:
            b &= 0xFF
            self.bytes_seen += 1
            if b >= 0xF8:
                # Real-time message: emit immediately without disturbing state
                self.short_count += 1
                self._record_event(f"RT {b:02X}")
                if self.on_short is not None:
                    self.on_short(b, 0, 0)
                continue

            if self._in_sysex:
                self._sysex.append(b)
                if b == 0xF7:
                    raw = bytes(self._sysex)
                    self.sysex_count += 1
                    hex_full = raw.hex(" ").upper()
                    self.recent_sysex.append(hex_full)
                    if len(self.recent_sysex) > 16:
                        del self.recent_sysex[:-16]
                    self._record_event(f"SysEx ({len(raw)}B): {raw[:8].hex().upper()}")
                    if self.on_sysex is not None:
                        self.on_sysex(raw)
                    self._sysex.clear()
                    self._in_sysex = False
                elif b & 0x80:
                    # Aborted SysEx by another status byte
                    self._sysex.clear()
                    self._in_sysex = False
                else:
                    continue
                if b == 0xF7:
                    continue

            if b == 0xF0:
                self._in_sysex = True
                self._sysex = bytearray([0xF0])
                self._msg.clear()
                self._expected = 0
                self._running_status = 0
                continue

            if b & 0x80:
                if b >= 0xF0:
                    self._running_status = 0
                    self._msg.clear()
                    if b == 0xF1 or b == 0xF3:
                        self._expected = 2
                        self._msg.append(b)
                    elif b == 0xF2:
                        self._expected = 3
                        self._msg.append(b)
                    else:
                        self._expected = 0
                        if self.on_short is not None:
                            self.on_short(b, 0, 0)
                else:
                    self._running_status = b
                    self._expected = _channel_msg_len(b)
                    self._msg = bytearray([b])
                continue

            # Data byte (0x00..0x7F)
            if self._expected == 0:
                if self._running_status:
                    self._expected = _channel_msg_len(self._running_status)
                    self._msg = bytearray([self._running_status])
                else:
                    continue
            self._msg.append(b)
            if len(self._msg) >= self._expected:
                st = self._msg[0]
                d1 = self._msg[1] if len(self._msg) > 1 else 0
                d2 = self._msg[2] if len(self._msg) > 2 else 0
                self._msg.clear()
                self._expected = 0
                self.short_count += 1
                ch = st & 0x0F
                hi = st & 0xF0
                if hi == 0x90 and d2 > 0:
                    self.note_on_count += 1
                    self.active_notes[ch].add(d1 & 0x7F)
                    self._record_event(f"NoteOn ch={ch} key={d1} vel={d2}")
                elif hi == 0x80 or (hi == 0x90 and d2 == 0):
                    self.active_notes[ch].discard(d1 & 0x7F)
                    self._record_event(f"NoteOff ch={ch} key={d1}")
                elif hi == 0xC0:
                    self.programs[ch] = d1 & 0x7F
                    self._record_event(f"Prog ch={ch} prog={d1}")
                elif hi == 0xB0:
                    cc = d1 & 0x7F
                    self.cc_counts[cc] = self.cc_counts.get(cc, 0) + 1
                    if cc == 0:
                        self.bank_msb[ch] = d2 & 0x7F
                    elif cc == 32:
                        self.bank_lsb[ch] = d2 & 0x7F
                    elif cc == 7:
                        self.volumes[ch] = d2 & 0x7F
                    elif cc == 11:
                        self.expressions[ch] = d2 & 0x7F
                    elif cc in (120, 123, 124, 125, 126, 127):
                        self.active_notes[ch].clear()
                    self._record_event(f"CC ch={ch} cc={d1} val={d2}")
                else:
                    self._record_event(f"{st:02X} {d1:02X} {d2:02X}")
                if self.on_short is not None:
                    self.on_short(st, d1, d2)


class _MIDIHDR(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("lpData", ctypes.c_char_p),
        ("dwBufferLength", ctypes.c_uint32),
        ("dwBytesRecorded", ctypes.c_uint32),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", ctypes.c_uint32),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
        ("dwOffset", ctypes.c_uint32),
        ("dwReserved", ctypes.c_size_t * 8),
    ]


class WinMmMidiOutput:
    """Windows winmm.dll MIDI output backend (safe no-op on non-Windows)."""

    def __init__(self, device_id=0xFFFFFFFF):
        self.device_id = device_id  # MIDI_MAPPER (-1)
        self.master_volume = 100
        self._handle = None
        self._winmm = None
        self._last_short_rc = 0
        self._last_sysex_rc = 0
        self._parser = MidiStreamParser(
            on_short=self._send_short,
            on_sysex=self._send_sysex,
        )

    @property
    def is_open(self):
        return self._handle is not None

    def open(self):
        if sys.platform != "win32":
            return False
        if self._handle is not None:
            return True
        try:
            winmm = ctypes.windll.winmm
            winmm.midiOutOpen.argtypes = [
                ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint,
                ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint,
            ]
            winmm.midiOutOpen.restype = ctypes.c_uint
            winmm.midiOutShortMsg.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            winmm.midiOutShortMsg.restype = ctypes.c_uint
            winmm.midiOutPrepareHeader.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(_MIDIHDR), ctypes.c_uint,
            ]
            winmm.midiOutPrepareHeader.restype = ctypes.c_uint
            winmm.midiOutLongMsg.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(_MIDIHDR), ctypes.c_uint,
            ]
            winmm.midiOutLongMsg.restype = ctypes.c_uint
            winmm.midiOutUnprepareHeader.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(_MIDIHDR), ctypes.c_uint,
            ]
            winmm.midiOutUnprepareHeader.restype = ctypes.c_uint
            winmm.midiOutReset.argtypes = [ctypes.c_void_p]
            winmm.midiOutReset.restype = ctypes.c_uint
            winmm.midiOutClose.argtypes = [ctypes.c_void_p]
            winmm.midiOutClose.restype = ctypes.c_uint
            handle = ctypes.c_void_p()
            rc = winmm.midiOutOpen(
                ctypes.byref(handle),
                ctypes.c_uint(self.device_id & 0xFFFFFFFF),
                ctypes.c_size_t(0),
                ctypes.c_size_t(0),
                ctypes.c_uint(0),
            )
            if rc != 0:
                return False
            self._winmm = winmm
            self._handle = handle
            if self.master_volume != 100:
                self._send_master_volume()
            return True
        except Exception:
            self._winmm = None
            self._handle = None
            return False

    def _send_short(self, status, d1, d2):
        if not self._handle or not self._winmm:
            return
        # Roland SC-88 games (e.g. Brandish VT) send CC #32 (Bank Select LSB)
        # = 1..3 to choose the SC-55/SC-88 sound map. Microsoft GS Wavetable
        # Synth only has LSB=0 and silences channels with LSB!=0, so normalize
        # CC #32 to 0 on Windows software MIDI output.
        if (status & 0xF0) == 0xB0 and (d1 & 0x7F) == 32:
            d2 = 0
        msg = (status & 0xFF) | ((d1 & 0xFF) << 8) | ((d2 & 0xFF) << 16)
        self._last_short_rc = int(self._winmm.midiOutShortMsg(self._handle, ctypes.c_uint32(msg)))
        # MIDI 1.0 channel mode messages (CC #124..#127: Omni Off/On, Mono/Poly)
        # implicitly trigger All Notes Off on hardware synths (e.g. SC-55/SC-88),
        # but Microsoft GS Wavetable Synth may leave sustained notes hanging.
        if (status & 0xF0) == 0xB0 and (d1 & 0x7F) in (124, 125, 126, 127):
            ch = status & 0x0F
            self._winmm.midiOutShortMsg(
                self._handle, ctypes.c_uint32((0xB0 | ch) | (123 << 8)))
            self._winmm.midiOutShortMsg(
                self._handle, ctypes.c_uint32((0xB0 | ch) | (120 << 8)))

    def _send_sysex(self, raw):
        if not self._handle or not self._winmm or not raw:
            return
        buf = ctypes.create_string_buffer(raw, len(raw))
        hdr = _MIDIHDR()
        hdr.lpData = ctypes.cast(buf, ctypes.c_char_p)
        hdr.dwBufferLength = len(raw)
        hdr.dwBytesRecorded = len(raw)
        rc_p = int(self._winmm.midiOutPrepareHeader(
            self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)))
        if rc_p == 0:
            rc_l = int(self._winmm.midiOutLongMsg(
                self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)))
            deadline = time.monotonic() + 0.05
            while not (hdr.dwFlags & 0x00000001) and time.monotonic() < deadline:
                time.sleep(0.001)
            self._winmm.midiOutUnprepareHeader(
                self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            self._last_sysex_rc = rc_l
        else:
            self._last_sysex_rc = rc_p

    def feed(self, data):
        if data and self._handle is not None:
            self._parser.feed(data)

    def _send_master_volume(self):
        val14 = int(round(self.master_volume * 16383 / 100))
        val14 = max(0, min(16383, val14))
        lo = val14 & 0x7F
        hi = (val14 >> 7) & 0x7F
        # GM Universal Real-Time Device Control: Master Volume
        self._send_sysex(bytes([0xF0, 0x7F, 0x7F, 0x04, 0x01, lo, hi, 0xF7]))

    def set_master_volume(self, percent):
        self.master_volume = max(0, min(100, int(percent)))
        if self._handle and self._winmm:
            self._send_master_volume()

    def test_note(self, note=60, velocity=100):
        if not self.is_open:
            if not self.open():
                return False
        self._send_master_volume()
        self._send_short(0xB0, 0, 0)
        self._send_short(0xB0, 32, 0)
        self._send_short(0xB0, 7, 100)
        self._send_short(0xB0, 11, 127)
        self._send_short(0xC0, 0, 0)
        self._send_short(0x90, note & 0x7F, velocity & 0x7F)
        return True

    def clear_stats(self):
        self._parser.clear_stats()

    def status(self):
        return {
            "platform": sys.platform,
            "is_open": self.is_open,
            "device_id": self.device_id,
            "master_volume": self.master_volume,
            "bytes_sent": self._parser.bytes_seen,
            "short_count": self._parser.short_count,
            "note_on_count": self._parser.note_on_count,
            "sysex_count": self._parser.sysex_count,
            "last_short_rc": self._last_short_rc,
            "last_sysex_rc": self._last_sysex_rc,
            "cc_counts": {str(k): v for k, v in sorted(self._parser.cc_counts.items())},
            "recent_sysex": list(self._parser.recent_sysex[-16:]),
            "first_events": list(self._parser.first_events),
            "recent_events": list(self._parser.recent_events[-32:]),
            "channels": [
                {
                    "ch": ch,
                    "program": self._parser.programs[ch],
                    "bank_msb": self._parser.bank_msb[ch],
                    "bank_lsb": self._parser.bank_lsb[ch],
                    "volume": self._parser.volumes[ch],
                    "expression": self._parser.expressions[ch],
                    "notes": sorted(self._parser.active_notes[ch]),
                }
                for ch in range(16)
            ],
        }

    def reset(self):
        self._parser.reset()
        if self._handle and self._winmm:
            for ch in range(16):
                self._winmm.midiOutShortMsg(
                    self._handle, ctypes.c_uint32((0xB0 | ch) | (123 << 8)))
                self._winmm.midiOutShortMsg(
                    self._handle, ctypes.c_uint32((0xB0 | ch) | (120 << 8)))
                self._winmm.midiOutShortMsg(
                    self._handle, ctypes.c_uint32((0xB0 | ch) | (121 << 8)))
            self._winmm.midiOutReset(self._handle)
            self._send_master_volume()

    def close(self):
        self._parser.reset()
        if self._handle and self._winmm:
            try:
                self._winmm.midiOutReset(self._handle)
                self._winmm.midiOutClose(self._handle)
            except Exception:
                pass
        self._handle = None
        self._winmm = None
