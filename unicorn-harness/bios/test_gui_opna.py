import argparse
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gui"))
import back_console


class GuiOpnaTest(unittest.TestCase):
    def test_ssg_channels_have_keyboards_and_update_notes(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            self.assertEqual(len(win.opna_channels), 6)
            self.assertEqual(len(win.opna_ssg), 3)
            for _, keyboard in win.opna_ssg:
                self.assertIsInstance(keyboard, back_console.FmKeyboard)

            win.show()
            win.opna_dock.show()
            win.opna_dock.raise_()
            opna_data = (1, 0, 0, 0, 0, 0) + (0,) * 18
            # Channel A: period 284 (0x11C) -> ~440 Hz (MIDI 69 / A4), tone on, vol 15
            ssg_data = [0] * 14
            ssg_data[0] = 0x1C
            ssg_data[1] = 0x01
            ssg_data[7] = 0x3E
            ssg_data[8] = 15
            counters = [0] * len(back_console.Pc98AccessCounters._fields_)

            class StubWorker:
                def __init__(self, snap):
                    self._snap = snap

                def take_snapshot(self):
                    return self._snap

            orig_worker = win.frame_worker
            win.frame_worker = StubWorker({
                "opna": opna_data,
                "ssg": tuple(ssg_data),
                "counters": tuple(counters),
            })
            try:
                win._refresh_opna_view()
                self.assertEqual(win.opna_ssg[0][1].note, 69)
                self.assertIn("SSG A", win.opna_ssg[0][0].text())
                self.assertIn("A4", win.opna_ssg[0][0].text())
                self.assertIsNone(win.opna_ssg[1][1].note)
                self.assertIsNone(win.opna_ssg[2][1].note)

                # Mute channel A volume -> keyboard note clears & changed field turns hot
                ssg_data[8] = 0
                win.frame_worker._snap["ssg"] = tuple(ssg_data)
                win._refresh_opna_view()
                self.assertIsNone(win.opna_ssg[0][1].note)
                _, _, vol_lbl = win.opna_ssg_noise_lamps[0]
                self.assertIn("#6cb2ff", vol_lbl.text())
            finally:
                win.frame_worker = orig_worker
        finally:
            win.close()

    def test_view_menu_includes_gdc_and_opna_docks(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            view_menu = next(
                a.menu() for a in win.menuBar().actions() if a.text().replace("&", "") == "View"
            )
            view_texts = [a.text() for a in view_menu.actions() if not a.isSeparator()]
            self.assertIn("GDC / Palette", view_texts)
            self.assertIn("FM / OPNA", view_texts)
            screen_menu = next(
                a.menu() for a in win.menuBar().actions() if a.text().replace("&", "") == "Screen"
            )
            action_texts = [a.text() for a in screen_menu.actions() if not a.isSeparator()]
            self.assertIn("200-Line Scanlines", action_texts)
            scan_act = next(a for a in screen_menu.actions() if a.text() == "200-Line Scanlines")
            self.assertFalse(win.scanlines_200)
            self.assertFalse(scan_act.isChecked())
            self.assertIn("4:3 CRT Aspect Ratio", action_texts)
            aspect_act = next(a for a in screen_menu.actions() if a.text() == "4:3 CRT Aspect Ratio")
            self.assertFalse(win.aspect_4_3)
            self.assertFalse(aspect_act.isChecked())
            win.screen_lbl.resize(800, 600)
            self.assertEqual(win.screen_lbl.target_rect().size(), QtCore.QSize(640, 400))
            aspect_act.trigger()
            self.assertTrue(win.aspect_4_3)
            self.assertTrue(win.screen_lbl.aspect_4_3)
            self.assertEqual(win.screen_lbl.target_rect().size(), QtCore.QSize(640, 480))
            win.screen_lbl.resize(640, 400)
            self.assertEqual(win.screen_lbl.target_rect().size(), QtCore.QSize(533, 400))
            scan_act.trigger()
            self.assertTrue(win.scanlines_200)
        finally:
            win.close()

    def test_hardware_menu_cpu_speed_presets(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            self.assertEqual(win.cpu_ips_limit, 0)
            hw_menu = next(
                a.menu() for a in win.menuBar().actions() if a.text().replace("&", "") == "Hardware"
            )
            cpu_menu = next(
                a.menu() for a in hw_menu.actions() if a.menu() and a.text() == "CPU Speed"
            )
            actions = {a.text(): a for a in cpu_menu.actions() if not a.isSeparator()}
            self.assertIn("Unlimited", actions)
            self.assertIn("V30 8MHz (~1 MIPS)", actions)
            self.assertTrue(actions["Unlimited"].isChecked())

            actions["V30 8MHz (~1 MIPS)"].trigger()
            self.assertEqual(win.cpu_ips_limit, 1_000_000)
            self.assertTrue(actions["V30 8MHz (~1 MIPS)"].isChecked())

            actions["Unlimited"].trigger()
            self.assertEqual(win.cpu_ips_limit, 0)
        finally:
            win.close()

    def test_opna_volume_slider_and_pcm_gain(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with tempfile.TemporaryDirectory() as tmpdir:
            settings = QtCore.QSettings(os.path.join(tmpdir, "test.ini"), QtCore.QSettings.IniFormat)
            args = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings,
            )
            win = back_console.BackConsoleWindow(args)
            win.timer.stop()
            try:
                self.assertEqual(win.opna_volume.minimum(), 0)
                self.assertEqual(win.opna_volume.maximum(), 600)
                self.assertEqual(win.opna_volume.value(), 400)
                self.assertEqual(win.opna_volume_label.text(), "400%")

                gains = []
                win.opna_output_gain.connect(gains.append)
                win.opna_volume.setValue(100)
                self.assertEqual(win.opna_volume_label.text(), "100%")
                self.assertEqual(gains[-1], 1.0)
                win.opna_volume.setValue(400)
                self.assertEqual(win.opna_volume_label.text(), "400%")
                self.assertEqual(gains[-1], 4.0)

                out = back_console.OpnaAudioOutput(win)
                out.set_gain(2.5)
                out.pcm[0] = 1000
                out.pcm[1] = 20000
                out.pcm[2] = -20000
                out.pcm[3] = -100
                scaled = out._pcm_bytes(2)
                import struct
                self.assertEqual(struct.unpack("<4h", scaled), (2500, 32767, -32768, -250))

                self.assertEqual(win.opna_fm_volume.minimum(), 0)
                self.assertEqual(win.opna_fm_volume.maximum(), 150)
                self.assertEqual(win.opna_fm_volume.value(), 100)
                self.assertEqual(win.opna_fm_volume_label.text(), "100%")
                self.assertEqual(win.opna_ssg_volume.minimum(), 0)
                self.assertEqual(win.opna_ssg_volume.maximum(), 150)
                self.assertEqual(win.opna_ssg_volume.value(), 100)
                self.assertEqual(win.opna_ssg_volume_label.text(), "100%")

                calls = []
                orig_mix = win.lib.pc98_set_opna_mix
                win.lib.pc98_set_opna_mix = lambda m, fm, ssg: calls.append((fm, ssg))
                try:
                    win.opna_fm_volume.setValue(150)
                    win.opna_ssg_volume.setValue(60)
                    self.assertEqual(win.opna_fm_volume_label.text(), "150%")
                    self.assertEqual(win.opna_ssg_volume_label.text(), "60%")
                    self.assertEqual(calls, [(150, 100), (150, 60)])
                finally:
                    win.lib.pc98_set_opna_mix = orig_mix
            finally:
                win.close()

    def test_persists_view_docks_and_opna_volumes(self):
        import tempfile
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with tempfile.TemporaryDirectory() as tmpdir:
            ini_path = os.path.join(tmpdir, "back_console.ini")
            settings1 = QtCore.QSettings(ini_path, QtCore.QSettings.IniFormat)
            args1 = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings1,
            )
            win1 = back_console.BackConsoleWindow(args1)
            win1.timer.stop()
            win1.gdc_dock.hide()
            win1.opna_dock.hide()
            win1._act_scanlines.setChecked(True)
            win1.opna_volume.setValue(125)
            win1.opna_fm_volume.setValue(140)
            win1.opna_ssg_volume.setValue(75)
            win1.opna_mute.setChecked(True)
            win1.close()

            settings2 = QtCore.QSettings(ini_path, QtCore.QSettings.IniFormat)
            args2 = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings2,
            )
            win2 = back_console.BackConsoleWindow(args2)
            win2.timer.stop()
            win2.show()
            try:
                self.assertTrue(win2.gdc_dock.isHidden())
                self.assertTrue(win2.opna_dock.isHidden())
                self.assertTrue(win2.scanlines_200)
                self.assertTrue(win2._act_scanlines.isChecked())
                self.assertEqual(win2.opna_volume.value(), 125)
                self.assertEqual(win2.opna_fm_volume.value(), 140)
                self.assertEqual(win2.opna_ssg_volume.value(), 75)
                self.assertTrue(win2.opna_mute.isChecked())
            finally:
                win2.close()

    def test_hardware_menu_machine_model_and_persistence(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with tempfile.TemporaryDirectory() as tmpdir:
            ini_path = os.path.join(tmpdir, "machine.ini")
            settings1 = QtCore.QSettings(ini_path, QtCore.QSettings.IniFormat)
            args1 = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings1,
            )
            win1 = back_console.BackConsoleWindow(args1)
            win1.timer.stop()
            try:
                self.assertEqual(win1.machine_model, 2)
                hw_menu = next(
                    a.menu() for a in win1.menuBar().actions()
                    if a.text().replace("&", "") == "Hardware"
                )
                model_menu = next(
                    a.menu() for a in hw_menu.actions()
                    if a.menu() and a.text() == "Machine Model"
                )
                labels = [a.text() for a in model_menu.actions() if not a.isSeparator()]
                self.assertEqual(labels, [
                    "PC-9801 (8-color)",
                    "PC-9821 (16-color)",
                    "PC-9821 (256-color PEGC)",
                ])
                actions = {a.text(): a for a in model_menu.actions() if not a.isSeparator()}
                self.assertTrue(actions["PC-9821 (256-color PEGC)"].isChecked())
                actions["PC-9801 (8-color)"].trigger()
                self.assertEqual(win1.machine_model, 0)
                self.assertEqual(win1.cfg.machine_model, 0)
                self.assertEqual(win1.lib.pc98_get_machine_model(win1.machine), 0)
                self.assertTrue(actions["PC-9801 (8-color)"].isChecked())
            finally:
                win1.close()

            settings2 = QtCore.QSettings(ini_path, QtCore.QSettings.IniFormat)
            args2 = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings2,
            )
            win2 = back_console.BackConsoleWindow(args2)
            win2.timer.stop()
            try:
                self.assertEqual(win2.machine_model, 0)
                self.assertEqual(win2.cfg.machine_model, 0)
                self.assertEqual(win2.lib.pc98_get_machine_model(win2.machine), 0)
            finally:
                win2.close()

    def test_hardware_menu_sound_buffer_presets_and_persistence(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertEqual(back_console.OpnaAudioOutput.buffer_bytes(80), 15360)
        self.assertEqual(back_console.OpnaAudioOutput.buffer_bytes(40), 7680)
        with tempfile.TemporaryDirectory() as tmpdir:
            ini_path = os.path.join(tmpdir, "ui.ini")
            settings1 = QtCore.QSettings(ini_path, QtCore.QSettings.IniFormat)
            args1 = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings1,
            )
            win1 = back_console.BackConsoleWindow(args1)
            win1.timer.stop()
            try:
                self.assertEqual(win1.opna_buffer_ms, 80)
                sound_menu = next(
                    a.menu() for a in win1.menuBar().actions() if a.text().replace("&", "") == "Sound"
                )
                buf_menu = next(
                    a.menu() for a in sound_menu.actions() if a.menu() and a.text() == "Sound Buffer"
                )
                actions = {a.text(): a for a in buf_menu.actions() if not a.isSeparator()}
                self.assertIn("20 ms", actions)
                self.assertIn("40 ms", actions)
                self.assertIn("80 ms (Default)", actions)
                self.assertIn("120 ms", actions)
                self.assertIn("200 ms", actions)
                self.assertTrue(actions["80 ms (Default)"].isChecked())

                actions["40 ms"].trigger()
                self.assertEqual(win1.opna_buffer_ms, 40)
                self.assertTrue(actions["40 ms"].isChecked())
            finally:
                win1.close()

            settings2 = QtCore.QSettings(ini_path, QtCore.QSettings.IniFormat)
            args2 = argparse.Namespace(
                bank7=None, font=None, fdd1=None, fdd2=None,
                mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
                settings=settings2,
            )
            win2 = back_console.BackConsoleWindow(args2)
            win2.timer.stop()
            try:
                self.assertEqual(win2.opna_buffer_ms, 40)
                sound_menu = next(
                    a.menu() for a in win2.menuBar().actions() if a.text().replace("&", "") == "Sound"
                )
                buf_menu = next(
                    a.menu() for a in sound_menu.actions() if a.menu() and a.text() == "Sound Buffer"
                )
                actions = {a.text(): a for a in buf_menu.actions() if not a.isSeparator()}
                self.assertTrue(actions["40 ms"].isChecked())
            finally:
                win2.close()

    def test_frame_budget_paces_ips_limit_across_frame(self):
        interval = 100.0 / 5642.0
        self.assertEqual(back_console._FrameWorker._frame_budget(0, interval, 0.005), 0)
        self.assertEqual(back_console._FrameWorker._frame_budget(1_000_000, interval, 0.0), 0)
        mid = back_console._FrameWorker._frame_budget(1_000_000, interval, interval * 0.5)
        full = back_console._FrameWorker._frame_budget(1_000_000, interval, interval)
        over = back_console._FrameWorker._frame_budget(1_000_000, interval, interval * 2.0)
        self.assertGreater(mid, 0)
        self.assertLess(mid, full)
        self.assertEqual(mid, int(1_000_000 * interval * 0.5))
        self.assertEqual(full, int(1_000_000 * interval))
        self.assertEqual(over, full)

    def test_audio_pump_does_not_skip_when_cpu_lock_held(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

        class StubLock:
            def acquire(self, blocking=True):
                return False

            def release(self):
                raise AssertionError("release should not be called")

        class StubLib:
            lock = StubLock()
            calls = 0

            def pc98_read_opna_pcm(self, machine, pcm, frames):
                self.calls += 1
                pcm[0] = 100
                pcm[1] = -100
                return min(4, frames)

        class StubWindow:
            running = True
            machine = 1
            lib = StubLib()

        class StubIO:
            def __init__(self):
                self.written = []

            def write(self, data):
                self.written.append(data)
                return len(data)

        class StubSink:
            def bytesFree(self):
                return 1024

        audio = back_console.OpnaAudioOutput(StubWindow())
        audio.sink = StubSink()
        audio.io = StubIO()
        audio.set_gain(1.0)
        audio.pump()
        self.assertEqual(audio.window.lib.calls, 1)
        self.assertEqual(len(audio.io.written), 1)
        self.assertEqual(len(audio.io.written[0]), 16)

    def test_audio_pump_prefills_half_buffer_on_start(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

        class StubLib:
            def pc98_read_opna_pcm(self, machine, pcm, frames):
                return 0

        class StubWindow:
            running = True
            machine = 1
            lib = StubLib()

        class StubIO:
            def __init__(self):
                self.written = []

            def write(self, data):
                self.written.append(data)
                return len(data)

        class StubSink:
            def __init__(self):
                self.io = StubIO()

            def start(self):
                return self.io

            def bufferSize(self):
                return 1600  # half = 800 bytes (200 frames)

            def bytesFree(self):
                return 800

        audio = back_console.OpnaAudioOutput(StubWindow())
        audio.sink = StubSink()
        audio.pump()
        self.assertEqual(len(audio.sink.io.written), 1)
        self.assertEqual(audio.sink.io.written[0], b"\x00" * 800)

    def test_opna_adpcm_debug_label_updates(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            win.show()
            win.opna_dock.show()
            win.opna_dock.raise_()
            class StubWorker:
                def __init__(self, snap):
                    self._snap = snap

                def take_snapshot(self):
                    return self._snap

            orig_worker = win.frame_worker
            win.frame_worker = StubWorker({
                "opna": (1,) + (0,) * 23,
                "ssg": (0,) * 14,
                "adpcm": (0x90, 0xC0, 0xBA, 0x49, 0xFF, 0, 0, 0),
                "counters": (0,) * len(back_console.Pc98AccessCounters._fields_),
            })
            try:
                win._refresh_opna_view()
                txt = win.opna_adpcm_label.text()
                self.assertIn("PLAY", txt)
                self.assertIn("RPT", txt)
                self.assertIn("LR", txt)
                self.assertIn("255", txt)
            finally:
                win.frame_worker = orig_worker
        finally:
            win.close()

    def test_opna_rhythm_label_shows_active_drums(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            win.show()
            win.opna_dock.show()
            win.opna_dock.raise_()

            class StubWorker:
                def __init__(self, snap):
                    self._snap = snap

                def take_snapshot(self):
                    return self._snap

            orig_worker = win.frame_worker
            win.frame_worker = StubWorker({
                "opna": (1,) + (0,) * 23,
                "ssg": (0,) * 14,
                "adpcm": (0,) * 8,
                "rhythm": (0x09, 0x3F, 0xDF, 0xC0, 0xC0, 0xCA, 0xC0, 0xC0),
                "counters": (0,) * len(back_console.Pc98AccessCounters._fields_),
            })
            try:
                win._refresh_opna_view()
                bd_css = win.opna_rhythm_boxes["BD"].styleSheet()
                hh_css = win.opna_rhythm_boxes["HH"].styleSheet()
                sd_css = win.opna_rhythm_boxes["SD"].styleSheet()
                self.assertNotEqual(bd_css, sd_css)
                self.assertNotEqual(hh_css, sd_css)
                self.assertNotEqual(bd_css, hh_css)
                win.frame_worker._snap["rhythm"] = (0, 0x3F, 0xDF, 0xC0, 0xC0, 0xCA, 0xC0, 0xC0)
                win._refresh_opna_view()
                self.assertEqual(win.opna_rhythm_boxes["BD"].styleSheet(), sd_css)
            finally:
                win.frame_worker = orig_worker
        finally:
            win.close()

    def test_execution_buttons_live_in_disasm_dock_not_toolbar(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            tb = win.findChild(QtWidgets.QToolBar, "ControlsToolBar")
            dock = win.findChild(QtWidgets.QDockWidget, "DebuggerDock")
            self.assertIsNotNone(tb)
            self.assertIsNotNone(dock)
            tb_texts = {b.text() for b in tb.findChildren(QtWidgets.QPushButton)}
            dock_texts = {b.text() for b in dock.findChildren(QtWidgets.QPushButton)}
            for label in ("BOOT", "RESET", "STEP IN", "OVER"):
                self.assertNotIn(label, tb_texts)
                self.assertIn(label, dock_texts)
            self.assertNotIn(win.btn_stop, tb.findChildren(QtWidgets.QPushButton))
            self.assertIn(win.btn_stop, dock.findChildren(QtWidgets.QPushButton))
        finally:
            win.close()

    def test_on_reset_while_running_does_not_crash(self):
        import time
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            win.on_boot()
            time.sleep(0.03)
            win.on_reset()
            self.assertTrue(win.machine)
            self.assertTrue(win.frame_worker.is_alive())
        finally:
            win.close()

    def test_emulation_menu_has_soft_and_cold_reset(self):
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            emu_menu = next(
                (a.menu() for a in win.menuBar().actions() if a.menu() and "Emulation" in a.text()),
                None,
            )
            self.assertIsNotNone(emu_menu)
            labels = [a.text() for a in emu_menu.actions()]
            self.assertIn("Reset (Cold)", labels)
            self.assertIn("Reset (Soft)", labels)
            win.on_soft_reset()
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
