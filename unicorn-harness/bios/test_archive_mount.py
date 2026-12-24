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
import fat_pack  # noqa: E402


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

    def test_pack_dir_to_fdd_and_hdd(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src")
            os.makedirs(os.path.join(src, "SUB"))
            with open(os.path.join(src, "README.TXT"), "wb") as f:
                f.write(b"hello pc98")
            with open(os.path.join(src, "SUB", "TEST.BIN"), "wb") as f:
                f.write(b"\x01\x02\x03\x04")

            hdm = os.path.join(tmp, "out.hdm")
            fat_pack.pack_dir_to_fdd(src, hdm)
            self.assertEqual(os.path.getsize(hdm), 1261568)
            hdm_data = open(hdm, "rb").read()
            self.assertIn(b"README  TXT", hdm_data)
            self.assertIn(b"hello pc98", hdm_data)
            self.assertIn(b"TEST    BIN", hdm_data)

            hdi = os.path.join(tmp, "out.hdi")
            fat_pack.pack_dir_to_hdd(src, hdi)
            self.assertGreater(os.path.getsize(hdi), 4096 + 17 * 512)
            hdi_data = open(hdi, "rb").read()
            self.assertIn(b"README  TXT", hdi_data)
            self.assertIn(b"hello pc98", hdi_data)
            # Verify PC-98 partition table entry at LBA 1 (offset 4096 + 512)
            p_off = 4096 + 512
            self.assertEqual(hdi_data[p_off], 0xA1)
            self.assertEqual(hdi_data[p_off + 1], 0x81)
            self.assertEqual(hdi_data[p_off + 16 : p_off + 32], b"ARCHIVE         ")
            # Verify FAT16 extended BPB at cylinder 1 (4096 + 17*8*512)
            bpb_off = 4096 + 17 * 8 * 512
            self.assertEqual(hdi_data[bpb_off + 0x26], 0x29)
            self.assertEqual(hdi_data[bpb_off + 0x36 : bpb_off + 0x3E], b"FAT16   ")
            self.assertEqual(hdi_data[bpb_off + 0x1FE : bpb_off + 0x200], b"\x55\xAA")


if __name__ == "__main__":
    unittest.main()
