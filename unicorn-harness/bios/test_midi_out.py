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

    def test_channel_mode_cc_sends_all_notes_and_sound_off(self):
        sent = []

        class _FakeWinmm:
            def midiOutShortMsg(self, _handle, msg):
                sent.append(msg.value)

        dev = midi_out.WinMmMidiOutput()
        dev._handle = object()
        dev._winmm = _FakeWinmm()
        # CC #124 (Omni Mode Off) on channel 2
        dev.feed(bytes([0xB2, 0x7C, 0x00]))
        self.assertEqual(sent, [
            0x00007CB2,  # Omni Mode Off (original)
            0x00007BB2,  # All Notes Off (CC #123)
            0x000078B2,  # All Sound Off (CC #120)
        ])

    def test_channel_notes_program_and_volume_tracking(self):
        p = midi_out.MidiStreamParser()
        # Ch0: Prog 5, Vol 90, chord C3 (48) + E3 (52) + G3 (55)
        p.feed(bytes([
            0xC0, 0x05,
            0xB0, 0x07, 0x5A,
            0x90, 0x30, 0x64,
            0x90, 0x34, 0x64,
            0x90, 0x37, 0x64,
        ]))
        self.assertEqual(p.programs[0], 5)
        self.assertEqual(p.volumes[0], 90)
        self.assertEqual(sorted(p.active_notes[0]), [48, 52, 55])

        # Note On with vel=0 turns off E3; 0x80 turns off C3
        p.feed(bytes([0x90, 0x34, 0x00, 0x80, 0x30, 0x40]))
        self.assertEqual(sorted(p.active_notes[0]), [55])

        # CC #124 (Omni Mode Off) clears active notes on that channel
        p.feed(bytes([0xB0, 0x7C, 0x00]))
        self.assertEqual(sorted(p.active_notes[0]), [])

        # reset() clears active notes on all channels
        p.feed(bytes([0x91, 0x3C, 0x7F]))
        self.assertEqual(sorted(p.active_notes[1]), [60])
        p.reset()
        self.assertEqual(sorted(p.active_notes[1]), [])

    def test_master_volume_sysex_and_reset_all_channels(self):
        sent_short = []
        sent_sysex = []
        reset_called = []

        class _FakeWinmm:
            def midiOutShortMsg(self, _handle, msg):
                sent_short.append(msg.value)

            def midiOutReset(self, _handle):
                reset_called.append(True)

        dev = midi_out.WinMmMidiOutput()
        dev._handle = object()
        dev._winmm = _FakeWinmm()
        dev._send_sysex = lambda raw: sent_sysex.append(raw)

        # Master volume 50% -> GM Universal Real-Time Master Volume SysEx
        dev.set_master_volume(50)
        self.assertEqual(dev.master_volume, 50)
        self.assertEqual(dev.status()["master_volume"], 50)
        self.assertEqual(len(sent_sysex), 1)
        self.assertEqual(sent_sysex[0][:5], bytes([0xF0, 0x7F, 0x7F, 0x04, 0x01]))
        self.assertEqual(sent_sysex[0][-1], 0xF7)
        val14 = sent_sysex[0][5] | (sent_sysex[0][6] << 7)
        self.assertAlmostEqual(val14, 8192, delta=2)

        # Reset sends CC #123 and CC #120 on all 16 channels and calls midiOutReset
        dev.feed(bytes([0x90, 0x3C, 0x7F]))
        self.assertEqual(sorted(dev._parser.active_notes[0]), [60])
        sent_short.clear()
        dev.reset()
        self.assertEqual(sorted(dev._parser.active_notes[0]), [])
        self.assertEqual(len(sent_short), 32)
        self.assertEqual(reset_called, [True])


if __name__ == "__main__":
    unittest.main()
