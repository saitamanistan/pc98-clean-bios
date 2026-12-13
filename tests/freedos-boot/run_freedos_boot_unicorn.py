#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
#
# This file is part of the pc98-clean-bios project and is released
# under the terms of the GNU General Public License, version 2 or
# (at your option) any later version.  See the LICENSE file in the
# repository root.

"""FreeDOS(98) boot test on the Unicorn BIOS harness.

This is the CPU-only counterpart of run_freedos_boot.py (which boots
the same fixture on qemu-pc98).  It runs the project ROM banks at
reset, lets POST hand over to the floppy IPL, boots KERNEL.SYS to the
FreeCom prompt, types DIR, and requires the directory listing and a
fresh prompt.  It exercises the BIOS INT 1Bh/FDC/DMA path, the
keyboard ISR, and the text screen behind a real DOS, without QEMU.

The floppy image is a raw 2HD image (1024-byte sectors, 77 cyl x 2
heads x 8 sectors) built from the public FreeDOS(98) distribution by
make_image.py.  The image itself is not kept in git (same policy as
the qemu-pc98 boot test): when it is missing, the test builds it from
--fd98-source / FD98_SOURCE_IMAGE.

The harness's GDC status stub is static 04h by default.  FreeDOS's
display delay also polls status bit 5 (VSYNC), so this test enables
the harness's gdc_vsync model (a square wave in status reads; see
Machine in unicorn-harness/bios/bios_harness.py).  No timer IRQ is
delivered: the boot and DIR path in this image do not need one.

Usage: run_freedos_boot_unicorn.py [--banks DIR] [--image IMG]
                                   [--fd98-source IMG]
                                   [--max-instructions N]
"""

import argparse
import hashlib
import os
from pathlib import Path
import re
import struct
import tempfile
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "unicorn-harness", "bios"))
import bios_harness  # noqa: E402

PROMPT = "A:\\>"
FIXTURE = os.path.join(HERE, "freedos98-min.img")
DEFAULT_FD98_SOURCE = "/mnt/hgfs/share/fd98_2hd144_20220123/fd98_2hd.img"
FD98_DISTRIBUTION = ("the FreeDOS(98) 20220123 distribution "
                     "(fd98_2hd.img), available at "
                     "http://bauxite.sakura.ne.jp/software/dos/freedos.htm")


def ensure_fixture(image, source):
    """Make sure the boot floppy exists, building it when possible."""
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
              "Get %s, then point the test at it with --fd98-source "
              "PATH or the FD98_SOURCE_IMAGE environment variable."
              % (image, source, FD98_DISTRIBUTION))
        return False
    print("building the boot fixture from %s ..." % source)
    proc = subprocess.run([sys.executable,
                           os.path.join(HERE, "make_image.py"),
                           source, image])
    if proc.returncode != 0 or not os.path.exists(image):
        print("FAIL: make_image.py could not build %s" % image)
        return False
    return True


def screen_text(machine):
    if hasattr(machine, "screen_text"):
        return machine.screen_text()
    raw = machine.uc.mem_read(0xA0000, 0x4000)
    return "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F else " "
                   for i in range(2000))


def run_slice(machine, budget):
    """Run one slice, stepping over a HLT the way an interrupt would."""
    cs = machine.uc.reg_read(bios_harness.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bios_harness.UC_X86_REG_IP)
    if machine.uc.mem_read(cs * 16 + ip, 1) == b"\xf4":
        ip += 1
    machine.run(cs, ip, budget=budget)


def run_until(machine, done, limit, slice_budget=1_000_000):
    """Run slices until done(text) holds; return the final screen text."""
    total = 0
    while total < limit:
        text = screen_text(machine)
        if done(text):
            return text, total
        run_slice(machine, slice_budget)
        total += slice_budget
    return screen_text(machine), total


def xms_ok(text):
    result = re.search(r"\bXMS=([0-9A-F]{4})\b", text)
    return bool(result and int(result[1], 16) == 15 * 1024 - 64
                and PROMPT in text[result.end():])


def probe_media(image):
    """Reuse DEBUG.COM's first cluster in a private copy of the 20220123 FD."""
    data = bytearray(Path(image).read_bytes())
    if hashlib.sha256(data).hexdigest() != (
            "4798d73fc51071e651b853ab30d5b9690db99c7964f546af4907d5f78af3ee38"):
        raise ValueError("XMS probe requires the original 20220123 fd98_2hd.img")
    # Run before FreeCom swaps out for external commands.
    data = data.replace(b"rem DEVICE=386\\HIMEMX.EXE", b"INSTALL=XMS.COM".ljust(25), 1)
    root = 5 * 1024
    slot = next((i for i in range(root, 11 * 1024, 32)
                 if data[i:i+11] == b"DEBUG   COM"), None)
    if slot is None:
        raise ValueError("expected the full FD98 20220123 image with DEBUG.COM")
    cluster = struct.unpack_from("<H", data, slot + 26)[0]
    start = (11 + cluster - 2) * 1024
    with tempfile.TemporaryDirectory() as tmp:
        obj = Path(tmp) / "xms.o"
        com = Path(tmp) / "xms.com"
        subprocess.run(["as", "--32", Path(__file__).with_name("xms.s"),
                        "-o", obj], check=True)
        subprocess.run(["ld", "-m", "elf_i386", "--oformat", "binary",
                        "-Ttext", "0x100", obj, "-o", com], check=True)
        probe = com.read_bytes()
        if len(probe) > 1024 or not 11*1024 <= start < len(data):
            raise ValueError("invalid probe or cluster")
        data[start:start+len(probe)] = probe
        data[slot:slot+11] = b"XMS     COM"
        struct.pack_into("<I", data, slot+28, len(probe))
        disk = Path(tmp) / "probe.img"
        disk.write_bytes(data)
        return bios_harness.load_raw_fd(str(disk))


def mem_ok(text):
    row = re.search(r"Extended \(XMS\)\s+([\d,]+)K\s+[\d,]+K\s+[\d,]+K", text)
    return bool(row and 14 * 1024 < int(row[1].replace(",", "")) <= 15296
                and PROMPT in text[row.end():])


def type_command(machine, command):
    for ch in command + "\r":
        for make in bios_harness._key_bytes(ch):
            # invoke() uses a scratch stack at 0900:8000, inside FreeCom.
            # Dispatch INT 09h on the live stack and let IRET resume DOS.
            machine.kbd_rx += bytes([make])
            machine._intr_hook(machine.uc, 0x09, None)
            run_slice(machine, 100_000)
        run_slice(machine, 300_000)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--banks", default=os.path.join(REPO, "dist", "banks"),
                    help="directory with pc98bank0-7.bin (default: "
                         "dist/banks of this checkout)")
    ap.add_argument("--image", default=FIXTURE,
                    help="FreeDOS boot floppy image (default: the "
                         "fixture beside this script, auto-built)")
    ap.add_argument("--fd98-source",
                    default=os.environ.get("FD98_SOURCE_IMAGE",
                                           DEFAULT_FD98_SOURCE),
                    help="FreeDOS(98) distribution image (fd98_2hd.img) "
                         "used when the fixture is missing")
    ap.add_argument("--max-instructions", type=int, default=200_000_000,
                    help="instruction budget for the whole boot (default: "
                         "200M)")
    ap.add_argument("--vsync-period", type=int, default=200,
                    help="GDC status reads per VSYNC half-period (default: "
                         "200)")
    ap.add_argument("--ext-mib", type=int, default=0,
                    help="extended RAM above 1 MiB, in MiB (default: 0; "
                         "15 makes the full FreeDOS image install its XMS "
                         "driver)")
    ap.add_argument("--timer-irq", action="store_true",
                    help="deliver the periodic IRQ0 timer interrupt "
                         "(default: off; the boot/DIR path does not need it)")
    ap.add_argument("--probe-xms", action="store_true",
                    help="also INSTALL the function 08h probe before FreeCom")
    args = ap.parse_args()
    if args.probe_xms and args.ext_mib != 15:
        ap.error("--probe-xms requires --ext-mib 15")

    banks = bios_harness.load_banks(args.banks)
    if banks is None:
        print("FAIL: no complete bank set in %s" % args.banks)
        return 1
    if not ensure_fixture(args.image, args.fd98_source):
        return 1

    try:
        if args.probe_xms:
            media = probe_media(args.image)
            machine = bios_harness.Machine(
                banks, media=media, ext_mib=args.ext_mib,
                timer_irq=args.timer_irq,
                gdc_vsync=True, gdc_vsync_period=args.vsync_period)
        elif hasattr(bios_harness.Machine, "load_fd_file"):
            machine = bios_harness.Machine(
                banks, media=None, ext_mib=args.ext_mib,
                timer_irq=args.timer_irq,
                gdc_vsync=True, gdc_vsync_period=args.vsync_period)
            machine.load_fd_file(args.image)
        else:
            media = bios_harness.load_raw_fd(args.image)
            machine = bios_harness.Machine(
                banks, media=media, ext_mib=args.ext_mib,
                timer_irq=args.timer_irq,
                gdc_vsync=True, gdc_vsync_period=args.vsync_period)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print("FAIL:", exc)
        return 1

    budget = 2_000_000
    machine.run(0xF800, 0x7FF0, budget=budget)
    text, used = run_until(machine, lambda t: PROMPT in t,
                           args.max_instructions - budget)
    if PROMPT not in text:
        print("FAIL: no FreeCom prompt within %d instructions"
              % args.max_instructions)
        print(text[-2000:])
        return 1
    boot_used = budget + used
    print("prompt after %d instructions" % boot_used)
    if args.ext_mib:
        if "Unable to switch off A20" in text:
            print("FAIL: the XMS driver could not mask the A20 gate")
            print(text[-2000:])
            return 1
        if "bytes extended memory detected" not in text:
            print("FAIL: the XMS driver did not detect extended memory")
            print(text[-2000:])
            return 1
        print("XMS driver installed and detected extended memory")

    if args.probe_xms:
        if not xms_ok(text):
            print("FAIL: expected XMS=3BC0 before FreeCom", text[-2000:])
            return 1
        print("XMS function 08h: 15296 KiB free (15 MiB minus HMA)")
    if args.ext_mib == 15:
        type_command(machine, "MEM")
        text, consumed = run_until(machine, mem_ok,
                                   max(0, args.max_instructions - boot_used))
        if not mem_ok(text):
            print("FAIL: MEM XMS listing + fresh prompt not seen")
            print(" ".join(text.split())[-500:])
            return 1
        print("MEM:", " ".join(text[text.index("Extended (XMS)"):].split())[:48])
        boot_used += consumed
    # Type DIR through the BIOS keyboard ISR.
    type_command(machine, "DIR")

    def listing_ok(text):
        # The minimal fixture lists KERNEL/COMMAND; the full FreeDOS(98)
        # distribution image marks those hidden and lists FDXMS instead.
        marker = "FDXMS" if "FDXMS" in text else "KERNEL"
        kpos = text.find(marker)
        return kpos >= 0 and text.rfind(PROMPT) > kpos

    text, used = run_until(machine, listing_ok,
                           max(0, args.max_instructions - boot_used))
    if not listing_ok(text):
        print("FAIL: DIR listing + fresh prompt not seen within the "
              "instruction budget")
        print(text[-2000:])
        return 1
    if args.timer_irq:
        # Whether ticks are delivered depends on the guest
        # unmasking IRQ0; the boot/DIR path itself does not.
        print("timer: %d IRQ0 ticks" % machine.timer_ticks)
    print("PASS: FreeDOS booted to %s and DIR listed the disk "
          "(%d instructions total)" % (PROMPT, boot_used + used))
    return 0


if __name__ == "__main__":
    sys.exit(main())
