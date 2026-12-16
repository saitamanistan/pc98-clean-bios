import argparse
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets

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

                # Mute channel A volume -> keyboard note clears
                ssg_data[8] = 0
                win.frame_worker._snap["ssg"] = tuple(ssg_data)
                win._refresh_opna_view()
                self.assertIsNone(win.opna_ssg[0][1].note)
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
            action_texts = [a.text() for a in view_menu.actions() if not a.isSeparator()]
            self.assertIn("GDC / Palette", action_texts)
            self.assertIn("FM / OPNA", action_texts)
            self.assertIn("200-Line Scanlines", action_texts)
            scan_act = next(a for a in view_menu.actions() if a.text() == "200-Line Scanlines")
            self.assertFalse(win.scanlines_200)
            self.assertFalse(scan_act.isChecked())
            scan_act.trigger()
            self.assertTrue(win.scanlines_200)

            self.assertIn("OpenGL Renderer", action_texts)
            gl_act = next(a for a in view_menu.actions() if a.text() == "OpenGL Renderer")
            self.assertFalse(gl_act.isChecked())
            self.assertIsInstance(win.screen_lbl, back_console.Pc98Screen)
            if back_console.QtOpenGLWidgets is not None:
                win.screen_lbl.set_frame(b"\x11" * (640 * 400 * 3))
                gl_act.trigger()
                self.assertTrue(gl_act.isChecked())
                self.assertIsInstance(win.screen_lbl, back_console.Pc98OpenGLScreen)
                self.assertIsNotNone(win.screen_lbl._frame)
                gl_act.trigger()
                self.assertIsInstance(win.screen_lbl, back_console.Pc98Screen)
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
        args = argparse.Namespace(
            bank7=None, font=None, fdd1=None, fdd2=None,
            mcp_port=0, no_mcp=True, headless_smoke=True, opna=False,
        )
        win = back_console.BackConsoleWindow(args)
        win.timer.stop()
        try:
            self.assertEqual(win.opna_volume.minimum(), 0)
            self.assertEqual(win.opna_volume.maximum(), 400)
            self.assertEqual(win.opna_volume.value(), 100)
            self.assertEqual(win.opna_volume_label.text(), "100%")

            win.opna_volume.setValue(250)
            self.assertEqual(win.opna_volume_label.text(), "250%")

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
            self.assertEqual(win.opna_fm_volume.maximum(), 400)
            self.assertEqual(win.opna_fm_volume.value(), 100)
            self.assertEqual(win.opna_fm_volume_label.text(), "100%")
            self.assertEqual(win.opna_ssg_volume.minimum(), 0)
            self.assertEqual(win.opna_ssg_volume.maximum(), 400)
            self.assertEqual(win.opna_ssg_volume.value(), 100)
            self.assertEqual(win.opna_ssg_volume_label.text(), "100%")

            calls = []
            orig_mix = win.lib.pc98_set_opna_mix
            win.lib.pc98_set_opna_mix = lambda m, fm, ssg: calls.append((fm, ssg))
            try:
                win.opna_fm_volume.setValue(220)
                win.opna_ssg_volume.setValue(60)
                self.assertEqual(win.opna_fm_volume_label.text(), "220%")
                self.assertEqual(win.opna_ssg_volume_label.text(), "60%")
                self.assertEqual(calls, [(220, 100), (220, 60)])
            finally:
                win.lib.pc98_set_opna_mix = orig_mix
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
