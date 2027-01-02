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
                return 0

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
                return 0

            def midiOutReset(self, _handle):
                reset_called.append(True)
                return 0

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

        # Reset sends CC #123, CC #120, CC #121 on all 16 channels and calls midiOutReset
        dev.feed(bytes([0x90, 0x3C, 0x7F]))
        self.assertEqual(sorted(dev._parser.active_notes[0]), [60])
        sent_short.clear()
        dev.reset()
        self.assertEqual(sorted(dev._parser.active_notes[0]), [])
        self.assertEqual(len(sent_short), 48)
        self.assertEqual(reset_called, [True])

    def test_midihdr_uses_1byte_packing_matching_win64_mmeapi(self):
        import ctypes
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual(ctypes.sizeof(midi_out._MIDIHDR), 112)
            self.assertEqual(midi_out._MIDIHDR.lpNext.offset, 28)

    def test_expression_cc11_tracked_and_exposed_in_status(self):
        dev = midi_out.WinMmMidiOutput()
        dev._handle = object()
        dev._winmm = type("_W", (), {
            "midiOutShortMsg": lambda self, h, m: 0,
            "midiOutReset": lambda self, h: 0,
        })()
        dev._send_sysex = lambda raw: None
        self.assertEqual(dev.status()["channels"][0]["expression"], 127)
        dev.feed(bytes([0xB0, 0x0B, 0x20]))
        self.assertEqual(dev.status()["channels"][0]["expression"], 32)
        dev.reset()
        self.assertEqual(dev.status()["channels"][0]["expression"], 127)

    def test_mouseif_move_bypasses_emu_lock(self):
        import back_console
        self.assertIn("pc98_mouseif_move", back_console._LockedCore._NO_EMU_LOCK)

    def test_recent_sysex_full_hex_and_test_note_unmutes_ch0(self):
        sent = []

        class _FakeWinmm:
            def midiOutShortMsg(self, _handle, msg):
                sent.append(msg.value)
                return 0
                return 0

            def midiOutReset(self, _handle):
                return 0

        dev = midi_out.WinMmMidiOutput()
        dev._handle = object()
        dev._winmm = _FakeWinmm()
        dev._send_sysex = lambda raw: None
        dev._parser.on_sysex = lambda raw: None
        gs_reset = bytes([0xF0, 0x41, 0x10, 0x42, 0x12, 0x40, 0x00, 0x7F, 0x00, 0x41, 0xF7])
        dev.feed(gs_reset)
        self.assertIn("F0 41 10 42 12 40 00 7F 00 41 F7", dev.status()["recent_sysex"])

        # Mute ch0 expression, then call test_note() -> must restore CC#7 & CC#11
        dev.feed(bytes([0xB0, 0x0B, 0x00]))
        sent.clear()
        self.assertTrue(dev.test_note())
        self.assertIn(0x006407B0, sent)  # CC #7 = 100
        self.assertIn(0x007F0BB0, sent)  # CC #11 = 127
        self.assertIn(0x00643C90, sent)  # NoteOn ch0 C4 vel=100

    def test_bank_select_lsb_normalized_to_zero_for_gs_synth(self):
        sent = []

        class _FakeWinmm:
            def midiOutShortMsg(self, _handle, msg):
                sent.append(msg.value)
                return 0

        dev = midi_out.WinMmMidiOutput()
        dev._handle = object()
        dev._winmm = _FakeWinmm()
        # SC-88 Bank Select LSB=1 (SC-55 map) on ch0 -> Microsoft GS Wavetable Synth
        # mutes channels with LSB!=0, so WinMmMidiOutput normalizes CC#32 to 0.
        dev.feed(bytes([0xB0, 0x20, 0x01, 0xC0, 0x04]))
        self.assertEqual(dev.status()["channels"][0]["bank_lsb"], 1)
        self.assertEqual(sent, [
            0x000020B0,  # CC #32 forced to 0
            0x000004C0,  # Program Change 4
        ])


if __name__ == "__main__":
    unittest.main()
