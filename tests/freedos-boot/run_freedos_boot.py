#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
#
# This file is part of the pc98-clean-bios project and is released
# under the terms of the GNU General Public License, version 2 or
# (at your option) any later version.  See the LICENSE file in the
# repository root.

"""FreeDOS boot regression test for the built ROM set.

This is the project's end-to-end boot test on qemu-pc98; the
CPU-only Unicorn counterpart is run_freedos_boot_unicorn.py.  The
in-house matrix suites are Unicorn-only; this directory holds the
FreeDOS fixtures because FreeDOS is free software, so a real DOS boot
image may be built and used locally by the tests (see README.md in
this directory for the image's provenance).  The boot image itself
is NOT kept in git (decision, 2026-12-10): when
it is missing, this script builds it with make_image.py from the
public FreeDOS(98) distribution image, located via --fd98-source
or the FD98_SOURCE_IMAGE environment variable (default: the bench
VM's copy of the FreeDOS(98) 20220123 set).  It guards the class of
regression where the BIOS still passes its unit harness but a real
DOS no longer boots or no longer takes keyboard input -- concretely,
the INT 1Bh stack fix: FreeDOS's FreeCom prompt only works if INT 1Bh
stays off the interrupt vector page.

What it does, in its own QEMU session (never the operator's):

  1. boots the ROMs in --roms on the qemu-pc98 fork with the standard
     bench configuration (pc9821, kaz's dipsw/memsw values, icount
     shift=7, OPNA on irq=12) and the minimal FreeDOS(98) floppy
     image beside this script,
  2. waits for the FreeCom A-drive prompt on the text screen,
  3. types DIR and waits for the directory listing and a fresh
     prompt below it.

Exit status 0 = PASS, 1 = FAIL.  On failure the final screendump and
the final text screen are saved under failures/ in this directory.
The default boot bound is generous (600 s): under icount the guest
advances at host speed, and a contended bench can stretch the
wall-clock boot to several minutes.
Screen text is read from text VRAM (A0000h) through the monitor, the
same approach as the bench probes; the screendump is the record.

Usage: run_freedos_boot.py [--roms DIR] [--qemu PATH] [--image IMG]
                           [--fd98-source IMG] [--boot-timeout S]
                           [--dir-timeout S]
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools", "qmp"))
from qmp import QMPClient  # noqa: E402

PROMPT = "A:\\>"

FIXTURE = os.path.join(HERE, "freedos98-min.img")

# The FreeDOS(98) distribution image the fixture is built from
# (fd98_2hd.img of the FreeDOS(98) 20220123 set).  The default is the
# bench VM's copy; override with --fd98-source or FD98_SOURCE_IMAGE.
DEFAULT_FD98_SOURCE = "/mnt/hgfs/share/fd98_2hd144_20220123/fd98_2hd.img"
FD98_DISTRIBUTION = ("the FreeDOS(98) 20220123 distribution "
                     "(fd98_2hd.img), available at "
                     "http://bauxite.sakura.ne.jp/software/dos/freedos.htm")


def ensure_fixture(image, source):
    """Make sure the boot floppy image exists, building it if needed.

    Only the default fixture (freedos98-min.img beside this script)
    is auto-built, from the FreeDOS(98) distribution image via
    make_image.py; the build is deterministic.  An explicitly given
    --image is used as-is.  Returns True when the image is ready.
    """
    if os.path.exists(image):
        return True
    if os.path.abspath(image) != os.path.abspath(FIXTURE):
        print("FAIL: boot image not found: %s" % image)
        return False
    if not os.path.exists(source):
        print("FAIL: the boot fixture has not been built yet, and "
              "the FreeDOS(98) distribution image was not found.\n"
              "  fixture: %s\n"
              "  looked for the distribution image at: %s\n"
              "Get %s, then point the test at it with "
              "--fd98-source PATH or the FD98_SOURCE_IMAGE "
              "environment variable." % (image, source,
                                         FD98_DISTRIBUTION))
        return False
    print("building the boot fixture from %s ..." % source)
    r = subprocess.run([sys.executable,
                        os.path.join(HERE, "make_image.py"),
                        source, image])
    if r.returncode != 0 or not os.path.exists(image):
        print("FAIL: make_image.py could not build %s" % image)
        return False
    return True


def screen_text(hmp):
    """Current 80x25 text screen, read from text VRAM via the monitor."""
    out = hmp("xp /4000bx 0xa0000")
    bs = [int(t, 16) for t in re.findall(r"0x([0-9a-fA-F]{2})\b", out)]
    if len(bs) < 4000:
        return ""
    return "".join(chr(bs[i * 2]) if 0x20 <= bs[i * 2] < 0x7F else " "
                   for i in range(2000))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--roms", default=os.path.join(REPO, "dist", "roms"),
                    help="directory with the built ROM set (default: "
                         "dist/roms of this checkout)")
    ap.add_argument("--qemu", default=os.environ.get(
        "QEMU_PC98_BIN",
        os.path.expanduser("~/qemu-pc98/build/qemu-system-i386")),
        help="qemu-system-i386 of the qemu-pc98 fork")
    ap.add_argument("--image", default=FIXTURE,
                    help="FreeDOS boot floppy image (default: the "
                         "fixture beside this script, auto-built "
                         "from the FreeDOS(98) distribution image "
                         "when missing)")
    ap.add_argument("--fd98-source",
                    default=os.environ.get("FD98_SOURCE_IMAGE",
                                           DEFAULT_FD98_SOURCE),
                    help="FreeDOS(98) distribution image "
                         "(fd98_2hd.img) the fixture is built from "
                         "when missing (default: $FD98_SOURCE_IMAGE "
                         "or the bench VM's copy of the set)")
    ap.add_argument("--boot-timeout", type=float, default=600.0)
    ap.add_argument("--dir-timeout", type=float, default=60.0)
    args = ap.parse_args()

    for f in ("pc98bios.bin", "pc98itf.bin"):
        if not os.path.exists(os.path.join(args.roms, f)):
            print("FAIL: %s not found in --roms %s" % (f, args.roms))
            return 1
    if not ensure_fixture(args.image, args.fd98_source):
        return 1

    tmp = tempfile.mkdtemp(prefix="freedos-boot-")
    img = os.path.join(tmp, "boot.img")
    shutil.copyfile(args.image, img)  # never boot the fixture itself
    sock = os.path.join(tmp, "qmp.sock")
    argv = [args.qemu, "-L", args.roms,
            "-machine", "pc9821,dipsw=0xcece7c,memsw=0x6e00000100040548",
            "-display", "none",
            "-qmp", "unix:%s,server,nowait" % sock,
            "-audiodev", "none,id=snd",
            "-device", "pc98-opna,audiodev=snd,irq=12",
            "-drive", "file=%s,if=floppy,unit=0,format=raw,readonly=on" % img,
            "-drive", "if=floppy,unit=1,readonly=on",
            "-icount", "shift=7,align=on,sleep=on"]
    env = dict(os.environ)
    deps = os.path.expanduser("~/qemu-deps/usr/lib/x86_64-linux-gnu")
    if os.path.isdir(deps):
        env["LD_LIBRARY_PATH"] = deps + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    proc = subprocess.Popen(argv, env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    stage = "boot"
    try:
        time.sleep(1.0)
        cl = QMPClient(sock, timeout=30)

        def hmp(cmd):
            r = cl.execute("human-monitor-command", {"command-line": cmd})
            return r if isinstance(r, str) else str(r)

        def sendkey(qcode):
            cl.execute("send-key", {"keys": [{"type": "qcode", "data": qcode}]})

        def fail(msg):
            print("FAIL (%s): %s" % (stage, msg))
            fdir = os.path.join(HERE, "failures")
            os.makedirs(fdir, exist_ok=True)
            try:
                hmp("screendump %s" % os.path.join(fdir, "freedos-boot-failure.ppm"))
            except Exception as e:
                print("  (screendump failed: %s)" % e)
            with open(os.path.join(fdir, "freedos-boot-failure.txt"), "w") as fh:
                fh.write(screen_text(hmp))
            print("  final screen + screendump saved under %s" % fdir)
            return 1

        # Stage 1: boot to the FreeCom prompt.  A bare FreeDOS boot may
        # stop at Date/Time prompts; answer them with Enter.
        t0 = time.time()
        last_enter = 0.0
        while True:
            txt = screen_text(hmp)
            if PROMPT in txt:
                break
            if time.time() - t0 > args.boot_timeout:
                return fail("no FreeCom prompt within %.0f s" % args.boot_timeout)
            if ("Date" in txt or "Time" in txt) and time.time() - last_enter > 2.0:
                sendkey("ret")
                last_enter = time.time()
            time.sleep(0.5)
        boot_s = time.time() - t0
        time.sleep(2.0)  # let the prompt settle

        # Stage 2: DIR must list the disk and return to a fresh prompt.
        stage = "dir"
        for qc in ("d", "i", "r"):
            sendkey(qc)
            time.sleep(0.15)
        t0 = time.time()
        sendkey("ret")
        while True:
            txt = screen_text(hmp)
            # The listing header line is partly DBCS text and does
            # not survive the ASCII screen read; assert on the file
            # entries (plain ASCII) and a fresh prompt below them.
            kpos = txt.find("KERNEL")
            if kpos >= 0 and "COMMAND" in txt and txt.rfind(PROMPT) > kpos:
                break
            if time.time() - t0 > args.dir_timeout:
                return fail("DIR listing + fresh prompt not seen within "
                            "%.0f s" % args.dir_timeout)
            time.sleep(0.5)
        dir_s = time.time() - t0

        print("PASS: FreeCom prompt in %.1f s; DIR listed and returned "
              "to the prompt in %.1f s" % (boot_s, dir_s))
        return 0
    finally:
        try:
            cl.execute("quit")
        except Exception:
            pass
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
