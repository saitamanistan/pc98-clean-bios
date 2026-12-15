import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gui"))

import create_cli


class TestCreateCli(unittest.TestCase):
    def test_missing_source_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "nonexistent.img")
            out = os.path.join(tmp, "out.img")
            rc = create_cli.main(["bootdisk", "freedos", "--source", missing, "--output", out])
            self.assertEqual(rc, 1)
            self.assertFalse(os.path.exists(out))

    def test_build_from_synthetic_source(self):
        make_image = create_cli._load_make_image()
        boot_sector = bytearray(make_image.BPS)
        boot_sector[11:13] = (make_image.BPS).to_bytes(2, "little")
        boot_sector[13] = make_image.SPC
        boot_sector[14:16] = (make_image.RSVD).to_bytes(2, "little")
        boot_sector[16] = make_image.NFATS
        boot_sector[17:19] = (make_image.ROOTN).to_bytes(2, "little")
        boot_sector[22:24] = (make_image.SPF).to_bytes(2, "little")

        src_img = make_image.build(
            bytes(boot_sector),
            [
                ("KERNEL.SYS", b"KERNEL"),
                ("COMMAND.COM", b"COMMAND"),
                ("COPYING", b"GPLv2"),
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            out_path = os.path.join(tmp, "sub", "freedos98-boot.img")
            Path(src_path).write_bytes(src_img)

            rc = create_cli.main(
                ["bootdisk", "freedos", "--source", src_path, "--output", out_path]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.exists(out_path))
            out_bytes = Path(out_path).read_bytes()
            self.assertEqual(len(out_bytes), make_image.TOTSEC * make_image.BPS)
            self.assertEqual(make_image.extract(out_bytes, "KERNEL.SYS"), b"KERNEL")
            self.assertEqual(make_image.extract(out_bytes, "COMMAND.COM"), b"COMMAND")
            self.assertEqual(make_image.extract(out_bytes, "COPYING"), b"GPLv2")

    def _make_synthetic_source(self, extra_files=()):
        make_image = create_cli._load_make_image()
        boot_sector = bytearray(make_image.BPS)
        boot_sector[11:13] = (make_image.BPS).to_bytes(2, "little")
        boot_sector[13] = make_image.SPC
        boot_sector[14:16] = (make_image.RSVD).to_bytes(2, "little")
        boot_sector[16] = make_image.NFATS
        boot_sector[17:19] = (make_image.ROOTN).to_bytes(2, "little")
        boot_sector[22:24] = (make_image.SPF).to_bytes(2, "little")
        files = [
            ("KERNEL.SYS", b"KERNEL"),
            ("COMMAND.COM", b"COMMAND"),
            ("COPYING", b"GPLv2"),
            *extra_files,
        ]
        return make_image, make_image.build(bytes(boot_sector), files)

    def test_himem_and_emm_options(self):
        make_image, src_img = self._make_synthetic_source(
            [("HIMEMX.EXE", b"HIMEMX"), ("JEMM386.EXE", b"JEMM386")]
        )
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            out_path = os.path.join(tmp, "boot.img")
            extra_path = os.path.join(tmp, "hello.txt")
            Path(src_path).write_bytes(src_img)
            Path(extra_path).write_bytes(b"HELLO")

            rc = create_cli.main(
                [
                    "bootdisk",
                    "freedos",
                    "--source",
                    src_path,
                    "--output",
                    out_path,
                    "--emm",
                    "--emm-args",
                    "NOEMS",
                    "--files",
                    "40",
                    "--buffers",
                    "20",
                    "--lastdrive",
                    "z",
                    "--prompt",
                    "$P$G",
                    "--path",
                    "A:\\",
                    "--extra-file",
                    extra_path,
                ]
            )
            self.assertEqual(rc, 0)
            out_bytes = Path(out_path).read_bytes()
            self.assertEqual(make_image.extract(out_bytes, "HIMEMX.EXE"), b"HIMEMX")
            self.assertEqual(make_image.extract(out_bytes, "JEMM386.EXE"), b"JEMM386")
            self.assertEqual(make_image.extract(out_bytes, "HELLO.TXT"), b"HELLO")

            fdconfig = make_image.extract(out_bytes, "FDCONFIG.SYS").decode("ascii")
            self.assertIn("DEVICE=HIMEMX.EXE\r\n", fdconfig)
            self.assertIn("DEVICE=JEMM386.EXE NOEMS\r\n", fdconfig)
            self.assertIn("DOS=HIGH,UMB\r\n", fdconfig)
            self.assertIn("FILES=40\r\n", fdconfig)
            self.assertIn("BUFFERS=20\r\n", fdconfig)
            self.assertIn("LASTDRIVE=Z\r\n", fdconfig)

            autoexec = make_image.extract(out_bytes, "AUTOEXEC.BAT").decode("ascii")
            self.assertIn("PROMPT $P$G\r\n", autoexec)
            self.assertIn("SET PATH=A:\\\r\n", autoexec)

    def test_missing_himem_returns_error(self):
        _, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            out_path = os.path.join(tmp, "boot.img")
            Path(src_path).write_bytes(src_img)
            rc = create_cli.main(
                ["bootdisk", "freedos", "--source", src_path, "--output", out_path, "--himem"]
            )
            self.assertEqual(rc, 1)
            self.assertFalse(os.path.exists(out_path))

    def test_optional_tool_packages(self):
        make_image, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            out_path = os.path.join(tmp, "boot.img")
            Path(src_path).write_bytes(src_img)

            filmtn_file = os.path.join(tmp, "filmtn.exe")
            vz_dir = os.path.join(tmp, "vz_dir")
            os.makedirs(vz_dir)
            fd_file = os.path.join(tmp, "fd.exe")
            lha_file = os.path.join(tmp, "lha.exe")
            Path(filmtn_file).write_bytes(b"FILMTN")
            Path(os.path.join(vz_dir, "vz.com")).write_bytes(b"VZCOM")
            Path(os.path.join(vz_dir, "vz.def")).write_bytes(b"VZDEF")
            Path(fd_file).write_bytes(b"FDEXE")
            Path(lha_file).write_bytes(b"LHAEXE")

            rc = create_cli.main(
                [
                    "bootdisk",
                    "freedos",
                    "--source",
                    src_path,
                    "--output",
                    out_path,
                    "--filmtn",
                    filmtn_file,
                    "--vz",
                    vz_dir,
                    "--fd",
                    fd_file,
                    "--lha",
                    lha_file,
                ]
            )
            self.assertEqual(rc, 0)
            out_bytes = Path(out_path).read_bytes()
            self.assertEqual(make_image.extract(out_bytes, "FILMTN.EXE"), b"FILMTN")
            self.assertEqual(make_image.extract(out_bytes, "VZ.COM"), b"VZCOM")
            self.assertEqual(make_image.extract(out_bytes, "VZ.DEF"), b"VZDEF")
            self.assertEqual(make_image.extract(out_bytes, "FD.EXE"), b"FDEXE")
            self.assertEqual(make_image.extract(out_bytes, "LHA.EXE"), b"LHAEXE")

    def test_show_packages(self):
        import contextlib
        import io

        _, src_img = self._make_synthetic_source([("HIMEMX.EXE", b"HIMEMX")])
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            Path(src_path).write_bytes(src_img)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = create_cli.main(
                    ["bootdisk", "freedos", "--source", src_path, "--show-packages"]
                )
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("HIMEMX.EXE", out)
            self.assertIn("filmtn", out)
            self.assertIn("vz", out)
            self.assertIn("fd", out)
            self.assertIn("lha", out)

    def test_install_zip_package_on_the_fly(self):
        import zipfile

        make_image, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            out_path = os.path.join(tmp, "boot.img")
            zip_path = os.path.join(tmp, "filmtn.zip")
            Path(src_path).write_bytes(src_img)
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("FILMTN.EXE", b"FILMTN_ZIP")
                zf.writestr("FILMTN.DOC", b"DOC")

            rc = create_cli.main(
                [
                    "bootdisk",
                    "freedos",
                    "--source",
                    src_path,
                    "--output",
                    out_path,
                    "--install",
                    f"filmtn={zip_path}",
                ]
            )
            self.assertEqual(rc, 0)
            out_bytes = Path(out_path).read_bytes()
            self.assertEqual(make_image.extract(out_bytes, "FILMTN.EXE"), b"FILMTN_ZIP")
            self.assertEqual(make_image.extract(out_bytes, "FILMTN.DOC"), b"DOC")

    def test_source_url_download_and_extract(self):
        import urllib.request
        import zipfile
        from unittest import mock

        make_image, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = os.path.join(tmp, "cache")
            out_path = os.path.join(tmp, "boot.img")

            def fake_urlretrieve(url, filename):
                with zipfile.ZipFile(filename, "w") as zf:
                    zf.writestr("fd98_2hd.img", src_img)
                return (filename, None)

            with mock.patch.object(urllib.request, "urlretrieve", side_effect=fake_urlretrieve):
                rc = create_cli.main(
                    [
                        "bootdisk",
                        "freedos",
                        "--source",
                        "https://example.com/fd98_2hd.zip",
                        "--cache-dir",
                        cache_dir,
                        "--output",
                        out_path,
                    ]
                )
            self.assertEqual(rc, 0)
            out_bytes = Path(out_path).read_bytes()
            self.assertEqual(make_image.extract(out_bytes, "KERNEL.SYS"), b"KERNEL")

    def test_omitted_source_auto_downloads_latest(self):
        import urllib.request
        import zipfile
        from unittest import mock

        make_image, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = os.path.join(tmp, "cache")
            out_path = os.path.join(tmp, "boot.img")

            def fake_urlretrieve(url, filename):
                with zipfile.ZipFile(filename, "w") as zf:
                    zf.writestr("fd98_2hd.img", src_img)
                return (filename, None)

            with (
                mock.patch.object(create_cli, "DEFAULT_FD98_SOURCE", os.path.join(tmp, "none.img")),
                mock.patch.object(
                    create_cli,
                    "_fetch_latest_fd98_url",
                    return_value="https://github.com/lpproj/fdkernel/releases/download/v1/fd98.zip",
                ),
                mock.patch.object(urllib.request, "urlretrieve", side_effect=fake_urlretrieve),
            ):
                rc = create_cli.main(
                    [
                        "bootdisk",
                        "freedos",
                        "--cache-dir",
                        cache_dir,
                        "--output",
                        out_path,
                    ]
                )
            self.assertEqual(rc, 0)
            out_bytes = Path(out_path).read_bytes()
            self.assertEqual(make_image.extract(out_bytes, "KERNEL.SYS"), b"KERNEL")

    def test_boothd_pc98_signatures_and_relocated_pbr(self):
        _, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            out_path = os.path.join(tmp, "freedos98.hdi")
            Path(src_path).write_bytes(src_img)

            rc = create_cli.main(
                ["boothd", "freedos", "--source", src_path, "--output", out_path]
            )
            self.assertEqual(rc, 0)
            hdi = Path(out_path).read_bytes()
            # LBA 0: IPL1 + 0x55AA at both 0x0FE (PC-98) and 0x1FE (512B sector)
            lba0 = hdi[4096 : 4096 + 512]
            self.assertEqual(lba0[4:8], b"IPL1")
            self.assertEqual(lba0[0x0FE:0x100], b"\x55\xaa")
            self.assertEqual(lba0[0x1FE:0x200], b"\x55\xaa")
            # LBA 1: PC-98 partition entry 0 (mid=0xA1, sid=0x81)
            lba1 = hdi[4096 + 512 : 4096 + 1024]
            self.assertEqual(lba1[0], 0xA1)
            self.assertEqual(lba1[1], 0x81)
            # PBR at cyl 1 (LBA 256): 0x55AA + 9000h relocation (b8 00 90)
            pbr = hdi[4096 + 256 * 512 : 4096 + 257 * 512]
            self.assertEqual(pbr[0x1FE:0x200], b"\x55\xaa")
            self.assertIn(b"\xb8\x00\x90\x8e\xc0", pbr)

    def test_boothd_places_tools_in_bin_with_valid_dos_date(self):
        import struct

        _, src_img = self._make_synthetic_source()
        with tempfile.TemporaryDirectory() as tmp:
            src_path = os.path.join(tmp, "fd98_2hd.img")
            extra_path = os.path.join(tmp, "TOOL.COM")
            out_path = os.path.join(tmp, "freedos98-bin.hdi")
            Path(src_path).write_bytes(src_img)
            Path(extra_path).write_bytes(b"TOOLBIN")

            rc = create_cli.main(
                [
                    "boothd",
                    "freedos",
                    "--source",
                    src_path,
                    "--extra-file",
                    extra_path,
                    "--output",
                    out_path,
                ]
            )
            self.assertEqual(rc, 0)
            hdi = Path(out_path).read_bytes()
            part_off = 4096 + 256 * 512
            spf = struct.unpack_from("<H", hdi, part_off + 22)[0]
            root_off = part_off + (1 + 2 * spf) * 512
            # Verify KERNEL.SYS has non-zero DOS date and BIN directory exists
            entries = {
                hdi[root_off + i * 32 : root_off + i * 32 + 11]: root_off + i * 32
                for i in range(16)
                if hdi[root_off + i * 32] not in (0x00, 0xE5)
            }
            self.assertIn(b"KERNEL  SYS", entries)
            self.assertIn(b"BIN        ", entries)
            self.assertNotIn(b"TOOL    COM", entries)
            k_date = struct.unpack_from("<H", hdi, entries[b"KERNEL  SYS"] + 24)[0]
            self.assertGreater(k_date, 0)
            bin_off = entries[b"BIN        "]
            self.assertEqual(hdi[bin_off + 11], 0x10)
            bin_cl = struct.unpack_from("<H", hdi, bin_off + 26)[0]
            data_off = root_off + 512 * 32
            bin_dir_off = data_off + (bin_cl - 2) * 4 * 512
            self.assertEqual(hdi[bin_dir_off : bin_dir_off + 11], b".          ")
            self.assertEqual(hdi[bin_dir_off + 32 : bin_dir_off + 43], b"..         ")
            self.assertEqual(hdi[bin_dir_off + 64 : bin_dir_off + 75], b"TOOL    COM")
            t_date = struct.unpack_from("<H", hdi, bin_dir_off + 64 + 24)[0]
            self.assertGreater(t_date, 0)


if __name__ == "__main__":
    unittest.main()
