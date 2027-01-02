# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unit tests for the MPU-401 MIDI stream parser."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import midi_out


class MidiStreamParserTest(unittest.TestCase):
    def test_note_on_running_status_and_program_change(self):
        shorts = []
        p = midi_out.MidiStreamParser(on_short=lambda s, d1, d2: shorts.append((s, d1, d2)))
        # Program Change ch0=5, Note On ch0 key=60 vel=100, running status key=64 vel=90
        p.feed(bytes([0xC0, 0x05, 0x90, 0x3C, 0x64, 0x40, 0x5A]))
        self.assertEqual(shorts, [
            (0xC0, 0x05, 0x00),
            (0x90, 0x3C, 0x64),
            (0x90, 0x40, 0x5A),
        ])
        self.assertEqual(p.bytes_seen, 7)
        self.assertEqual(p.short_count, 3)
        self.assertEqual(p.note_on_count, 2)
        self.assertEqual(len(p.recent_events), 3)
        self.assertIn("NoteOn ch=0 key=60 vel=100", p.recent_events)
        p.clear_stats()
        self.assertEqual(p.bytes_seen, 0)
        self.assertEqual(p.recent_events, [])

    def test_sysex_and_realtime_interleaved(self):
        shorts = []
        sysex = []
        p = midi_out.MidiStreamParser(
            on_short=lambda s, d1, d2: shorts.append((s, d1, d2)),
            on_sysex=lambda raw: sysex.append(raw),
        )
        # GM System On SysEx with interleaved Timing Clock (0xF8)
        p.feed(bytes([0xF0, 0x7E, 0x7F, 0xF8, 0x09, 0x01, 0xF7]))
        self.assertEqual(shorts, [(0xF8, 0, 0)])
        self.assertEqual(sysex, [bytes([0xF0, 0x7E, 0x7F, 0x09, 0x01, 0xF7])])

    def test_non_windows_open_is_safe_noop(self):
        dev = midi_out.WinMmMidiOutput()
        if sys.platform != "win32":
            self.assertFalse(dev.open())
            self.assertFalse(dev.is_open)
            dev.feed(bytes([0x90, 0x3C, 0x7F]))
            dev.reset()
            dev.close()


if __name__ == "__main__":
    unittest.main()
