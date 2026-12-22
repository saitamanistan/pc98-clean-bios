import array
import ctypes
import pathlib
import struct
import sys
import types
import unittest

GUI_DIR = pathlib.Path(__file__).resolve().parent.parent / "gui"
if str(GUI_DIR) not in sys.path:
    sys.path.insert(0, str(GUI_DIR))

from PySide6 import QtCore, QtWidgets  # noqa: E402
import back_console  # noqa: E402


class _FakeCore:
    def __init__(self):
        self.locks = 0
        self.unlocks = 0
        self.calls = []

    def pc98_emu_lock(self, m):
        self.locks += 1

    def pc98_emu_unlock(self, m):
        self.unlocks += 1

    def __getattr__(self, name):
        def fn(*args):
            self.calls.append(name)
            return 0
        return fn


class _FakeLib:
    def __init__(self, core):
        self._lib = core


class GuiPerfTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_pcm_bytes_lut_matches_reference_across_gains(self):
        win = types.SimpleNamespace(running=False, machine=None, lib=None)
        out = back_console.OpnaAudioOutput(win)
        samples = [-32768, -20000, -1000, -1, 0, 1, 1000, 20000, 32767, 12345, -12345, 7]
        for idx, val in enumerate(samples):
            out.pcm[idx] = val
        frames = len(samples) // 2
        for gain in (0.0, 0.5, 1.0, 2.5, 4.0):
            out.set_gain(gain)
            got = out._pcm_bytes(frames)
            expected = array.array(
                "h",
                (max(-32768, min(32767, int(v * gain))) for v in samples),
            ).tobytes()
            self.assertEqual(got, expected, f"mismatch for gain={gain}")
        self.assertEqual(struct.unpack("<4h", out._pcm_bytes(2)),
                         tuple(max(-32768, min(32767, int(v * 4.0))) for v in samples[:4]))

    def test_capture_snapshot_batches_emu_lock_once(self):
        core = _FakeCore()
        win = types.SimpleNamespace(
            lib=_FakeLib(core),
            _heat_shadow=(ctypes.c_uint8 * 256)(),
        )
        worker = back_console._FrameWorker(win)
        snap = worker._capture_snapshot(win, 12345)
        self.assertEqual(core.locks, 1)
        self.assertEqual(core.unlocks, 1)
        self.assertGreaterEqual(len(core.calls), 15)
        self.assertIn("regs", snap)
        self.assertIn("heat_dirty", snap)
        self.assertIn("io_rw", snap)
        self.assertIn("io_values", snap)

    def test_frame_worker_reuses_fixed_frame_buffer(self):
        win = types.SimpleNamespace()
        worker = back_console._FrameWorker(win)
        self.assertEqual(ctypes.sizeof(worker._frame_buf), 640 * 400 * 3)


if __name__ == "__main__":
    unittest.main()
