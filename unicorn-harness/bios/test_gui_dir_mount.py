"""Unit tests for mounting a host directory as a virtual FDD/HDD image."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

GUI_DIR = Path(__file__).resolve().parents[1] / "gui"
if str(GUI_DIR) not in sys.path:
    sys.path.insert(0, str(GUI_DIR))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import archive_mount  # noqa: E402
import back_console  # noqa: E402


class _FakeLib:
    def __init__(self, rc: int = 0) -> None:
        self.rc = rc
        self.swaps: list[tuple[int, bytes | None]] = []

    def pc98_swap_media(self, _machine, drive_id: int, path: bytes | None) -> int:
        self.swaps.append((drive_id, path))
        return self.rc


class _DummyWindow:
    _resolve_media_path = back_console.BackConsoleWindow._resolve_media_path
    _mount_media_path = back_console.BackConsoleWindow._mount_media_path
    _mount_directory_dialog = back_console.BackConsoleWindow._mount_directory_dialog

    def __init__(self) -> None:
        self._archive_session = archive_mount.ArchiveSession()
        self.lib = _FakeLib()
        self.machine = object()
        self._last_media_dir = ""
        self._fdd1_path = None
        self._fdd2_path = None
        self._hdd1_path = None
        self._hdd2_path = None
        self.fdd_labels_updated = 0
        self.hdd_labels_updated = 0
        self.explorer_refreshed = 0

    def _maybe_save_dirty_fdd(self, _reason, _drive_id) -> bool:
        return True

    def _update_fdd_btn_labels(self) -> None:
        self.fdd_labels_updated += 1

    def _update_hdd_btn_labels(self) -> None:
        self.hdd_labels_updated += 1

    def _refresh_disk_explorer(self) -> None:
        self.explorer_refreshed += 1


class DirectoryMountTests(unittest.TestCase):
    def test_resolve_directory_packs_hdd_and_fdd(self) -> None:
        win = _DummyWindow()
        try:
            with tempfile.TemporaryDirectory() as src:
                (Path(src) / "HELLO.TXT").write_bytes(b"hello pc98\r\n")
                fdd_path = win._resolve_media_path(1, src, "FDD1")
                self.assertIsNotNone(fdd_path)
                self.assertTrue(fdd_path.endswith("__dir__.hdm"))
                self.assertEqual(os.path.getsize(fdd_path), 77 * 2 * 8 * 1024)

                hdd_path = win._resolve_media_path(4, src, "HDD2")
                self.assertIsNotNone(hdd_path)
                self.assertTrue(hdd_path.endswith("__dir__.hdi"))
                self.assertGreater(os.path.getsize(hdd_path), 4096)
        finally:
            win._archive_session.cleanup_all()

    def test_mount_directory_dialog_mounts_hdd2(self) -> None:
        win = _DummyWindow()
        try:
            with tempfile.TemporaryDirectory() as src:
                (Path(src) / "TEST.COM").write_bytes(b"\xC3")
                with mock.patch.object(
                    back_console.QtWidgets.QFileDialog,
                    "getExistingDirectory",
                    return_value=src,
                ):
                    win._mount_directory_dialog(4, None, "HDD2")
                self.assertIsNotNone(win._hdd2_path)
                self.assertTrue(win._hdd2_path.endswith("__dir__.hdi"))
                self.assertEqual(len(win.lib.swaps), 1)
                self.assertEqual(win.lib.swaps[0][0], 4)
                self.assertEqual(win.hdd_labels_updated, 1)
                self.assertEqual(win.explorer_refreshed, 1)
        finally:
            win._archive_session.cleanup_all()


if __name__ == "__main__":
    unittest.main()
