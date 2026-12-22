import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

GUI_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "gui"))
if GUI_DIR not in sys.path:
    sys.path.insert(0, GUI_DIR)

import archive_mount  # noqa: E402


class TestArchiveMount(unittest.TestCase):
    def test_is_archive(self):
        self.assertTrue(archive_mount.is_archive("disk.zip"))
        self.assertTrue(archive_mount.is_archive("DISK.RAR"))
        self.assertTrue(archive_mount.is_archive("game.Lzh"))
        self.assertFalse(archive_mount.is_archive("disk.fdi"))
        self.assertFalse(archive_mount.is_archive("hdd.hdi"))

    def test_extract_zip_filters_and_sorts(self):
        with tempfile.TemporaryDirectory() as tmp:
            zpath = os.path.join(tmp, "disks.zip")
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("readme.txt", "hello")
                zf.writestr("sub/disk_b.hdm", b"B" * 16)
                zf.writestr("disk_a.fdi", b"A" * 16)
                zf.writestr("hdd.hdi", b"H" * 16)

            out_dir = os.path.join(tmp, "out")
            os.makedirs(out_dir)
            fdd = archive_mount.extract_archive_candidates(
                zpath, out_dir, archive_mount.FDD_IMAGE_EXTS
            )
            rels = [os.path.relpath(p, out_dir).replace("\\", "/") for p in fdd]
            self.assertEqual(rels, ["disk_a.fdi", "sub/disk_b.hdm"])

    def test_zip_slip_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            zpath = os.path.join(tmp, "evil.zip")
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../evil.fdi", b"BAD")

            out_dir = os.path.join(tmp, "out")
            os.makedirs(out_dir)
            with self.assertRaises(archive_mount.ArchiveError):
                archive_mount.extract_archive_candidates(
                    zpath, out_dir, archive_mount.FDD_IMAGE_EXTS
                )

    def test_missing_external_tool_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            rpath = os.path.join(tmp, "test.rar")
            with open(rpath, "wb") as f:
                f.write(b"Rar!")
            lpath = os.path.join(tmp, "test.lzh")
            with open(lpath, "wb") as f:
                f.write(b"-lh5-")

            out_dir = os.path.join(tmp, "out")
            os.makedirs(out_dir)
            with mock.patch("archive_mount.shutil.which", return_value=None):
                with self.assertRaises(archive_mount.ArchiveToolError):
                    archive_mount.extract_archive_candidates(
                        rpath, out_dir, archive_mount.FDD_IMAGE_EXTS
                    )
                with self.assertRaises(archive_mount.ArchiveToolError):
                    archive_mount.extract_archive_candidates(
                        lpath, out_dir, archive_mount.FDD_IMAGE_EXTS
                    )

    def test_archive_session_cleanup(self):
        sess = archive_mount.ArchiveSession()
        d1 = sess.make_drive_dir(1)
        d2 = sess.make_drive_dir(3)
        self.assertTrue(os.path.isdir(d1))
        self.assertTrue(os.path.isdir(d2))

        d1_new = sess.make_drive_dir(1)
        self.assertFalse(os.path.isdir(d1))
        self.assertTrue(os.path.isdir(d1_new))

        sess.cleanup_all()
        self.assertFalse(os.path.isdir(d1_new))
        self.assertFalse(os.path.isdir(d2))


if __name__ == "__main__":
    unittest.main()
