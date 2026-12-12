#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""MB suite runner: tests/minimal-boot.md cases MB-1..MB-6.

Boots the qemu-pc98 fork (TCG) with a firmware set selected by
--env and drives it over QMP (pmemsave for memory/VRAM reads,
send-key for keystrokes):

  e2      a genuine ROM set (split files in a directory) -
          calibration only; never a pass/fail target.
  e3      the bundled free BIOS of the fork (its build bundle
          directory) with bank 2 replaced by the in-tree BASIC
          build.  The MB-1 reference environment.
  e4zero  bank files: bank 2 = in-tree BASIC build, banks 4-7
          zero-filled, banks 0/1/3 = 0xFF.  The red baseline: no
          BIOS code exists, so every case must fail.
  e4      the bank set built from this repo src/ (build/banks/).

Cases MB-1, MB-2 and MB-6 share one boot session per environment
(MB-2 continues at the MB-1 Ok prompt; MB-6 reads back the VRAM
the MB-1 flow produced).  MB-3, MB-4a, MB-4b and MB-5 boot
separately with their probe floppies.

External requirements come from the environment, so the suite
runs on any machine that provides them (see the repo AGENTS.md
rule against environment-specific dependencies):

  PC98_QEMU         path of the fork qemu-system-i386 binary
  PC98_FORK_BUNDLE  the fork build bundle directory holding the
                    bundled pc98*.bin firmware files (env e3)
  PC98_GENUINE_DIR  directory with a genuine split ROM set
                    (env e2; local verification material only)
  IA16_BIN          gcc-ia16 toolchain bin directory (probe
                    builds; not needed if it is on PATH)
  IA16_LIB          gcc-ia16 shared-library directory, when the
                    toolchain needs LD_LIBRARY_PATH
  MB_SCRATCH        scratch directory (default: a fresh
                    temporary directory)

Usage:
  run_mb.py --env e4 [--cases MB-1,MB-2,...] [--ref e3]
  run_mb.py --env e2 --dump ipl|kbd     (calibration dump)
"""
import argparse
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time


def _require_env(name):
    val = os.environ.get(name)
    if not val:
        raise SystemExit("environment variable %s is not set "
                         "(see this script's header)" % name)
    return val


QEMU = os.environ.get("PC98_QEMU")
BUNDLE = os.environ.get("PC98_FORK_BUNDLE")
GENUINE = os.environ.get("PC98_GENUINE_DIR")
IA16_BIN = os.environ.get("IA16_BIN", "")
IA16_LIB = os.environ.get("IA16_LIB", "")
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MB_DIR = os.path.dirname(os.path.abspath(__file__))
BASIC_BIN = os.path.join(REPO, "bios", "basic", "basic.bin")
BANKS_DIR = os.path.join(REPO, "dist", "banks")
SCRATCH = os.environ.get("MB_SCRATCH") or tempfile.mkdtemp(prefix="mb-suite-")

RESULT_PHYS = 0x70000
FILES_PROMPT = "How many files(0-15)?"
BANNER = "N-88 BASIC(86) compatible interpreter"


class QMP:
    def __init__(self, endpoint):
        if isinstance(endpoint, tuple):
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        else:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.buf = b""
        deadline = time.time() + 30
        while True:
            try:
                self.sock.connect(endpoint)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.2)
        self._read_msg()  # greeting
        self.execute("qmp_capabilities")

    def _read_msg(self):
        while b"\n" not in self.buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("QMP socket closed")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line)

    def execute(self, cmd, args=None):
        msg = {"execute": cmd}
        if args:
            msg["arguments"] = args
        self.sock.sendall((json.dumps(msg) + "\n").encode())
        while True:
            resp = self._read_msg()
            if "return" in resp or "error" in resp:
                if "error" in resp:
                    raise RuntimeError("%s: %s" % (cmd, resp["error"]))
                return resp["return"]

    def pmemsave(self, addr, size):
        path = os.path.join(SCRATCH, "dump-%d.bin" % os.getpid())
        self.execute("pmemsave", {"val": addr, "size": size, "filename": path})
        data = open(path, "rb").read()
        os.unlink(path)
        return data

    def sendkey(self, qcode):
        self.execute("send-key", {"keys": [{"type": "qcode", "data": qcode}]})

    def sendkeys(self, qcodes, interval=0.25):
        for qc in qcodes:
            self.sendkey(qc)
            time.sleep(interval)

    def quit(self):
        try:
            self.execute("quit")
        except Exception:
            pass


_QEMU_LOCAL = None


def qemu_local():
    """Copy the fork binary once per suite run: the main build
    tree is shared with other work and the binary can be
    relinked mid-run, which makes exec fail transiently."""
    global _QEMU_LOCAL
    if _QEMU_LOCAL is None:
        # unique per process: a copy left executing by an
        # earlier, killed run must not block this one (ETXTBSY)
        suffix = ".exe" if os.name == "nt" else ""
        dst = os.path.join(SCRATCH,
                           "qemu-system-i386-%d%s" % (os.getpid(), suffix))
        source = _require_env("PC98_QEMU")
        shutil.copy(source, dst)
        if os.name == "nt":
            # Windows resolves QEMU's runtime DLLs beside the executable.
            # Keep the private copy runnable without depending on PATH.
            source_dir = os.path.dirname(os.path.abspath(source))
            for name in os.listdir(source_dir):
                if name.lower().endswith(".dll"):
                    shutil.copy2(os.path.join(source_dir, name),
                                 os.path.join(SCRATCH, name))
        os.chmod(dst, 0o755)
        _QEMU_LOCAL = dst
    return _QEMU_LOCAL


class VM:
    _seq = 0

    def __init__(self, env, floppy=None, ide=None):
        self.env = env
        # Unique per instance, not just per process: the
        # shared MB-1 session VM and a probe VM of the same
        # env coexist in one run, and a shared directory
        # means a shared QMP socket - the second VM's
        # monitor traffic would land on the first VM and
        # its polls would never see the probe.
        VM._seq += 1
        self.dir = os.path.join(SCRATCH, "%s-%d-%d"
                                % (env, os.getpid(), VM._seq))
        os.makedirs(self.dir, exist_ok=True)
        ldir = os.path.join(self.dir, "L")
        os.makedirs(ldir, exist_ok=True)
        prepare_firmware(env, ldir)
        if os.name != "nt" and hasattr(socket, "AF_UNIX"):
            qmp_endpoint = os.path.join(self.dir, "qmp.sock")
            qmp_server = "unix:%s,server,nowait" % qmp_endpoint
        else:
            # Windows Python builds without AF_UNIX use a private loopback
            # port. The guest remains isolated; QMP is bound to localhost.
            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            probe.bind(("127.0.0.1", 0))
            qmp_endpoint = ("127.0.0.1", probe.getsockname()[1])
            probe.close()
            qmp_server = "tcp:%s:%d,server=on,wait=off" % qmp_endpoint
        cmd = [qemu_local(), "-machine", "pc9821", "-accel", "tcg",
               "-display", "none", "-L", ldir,
               "-qmp", qmp_server]
        if floppy:
            cmd += ["-drive", "if=floppy,format=raw,file=%s" % floppy]
        if ide:
            cmd += ["-drive", "if=ide,bus=0,unit=0,format=raw,file=%s" % ide]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        try:
            self.qmp = QMP(qmp_endpoint)
        except Exception:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
            shutil.rmtree(self.dir, ignore_errors=True)
            raise

    def stop(self):
        try:
            self.qmp.quit()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=10)
        shutil.rmtree(self.dir, ignore_errors=True)

    def mem(self, addr, size):
        return self.qmp.pmemsave(addr, size)

    def screen(self):
        raw = self.mem(0xA0000, 0x4000)
        lines = []
        for row in range(25):
            chars = []
            for col in range(80):
                c = raw[(row * 80 + col) * 2]
                chars.append(chr(c) if 32 <= c < 127 else " ")
            lines.append("".join(chars))
        return lines, raw

    def wait_screen(self, needle, timeout):
        deadline = time.time() + timeout
        while time.time() < deadline:
            lines, _ = self.screen()
            if any(needle in line for line in lines):
                return lines
            time.sleep(0.5)
        return None

    def wait_result(self, timeout, pred):
        deadline = time.time() + timeout
        while time.time() < deadline:
            blk = self.mem(RESULT_PHYS, 64)
            if pred(blk):
                return blk
            time.sleep(0.3)
        return None


def prepare_firmware(env, ldir):
    if env == "e2":
        genuine = _require_env("PC98_GENUINE_DIR")
        for name in os.listdir(genuine):
            shutil.copy(os.path.join(genuine, name), ldir)
    elif env == "e3":
        bundle = _require_env("PC98_FORK_BUNDLE")
        for name in os.listdir(bundle):
            src = os.path.join(bundle, name)
            if name.startswith("pc98") and os.path.isfile(os.path.realpath(src)):
                shutil.copy(os.path.realpath(src), os.path.join(ldir, name))
        shutil.copy(BASIC_BIN, os.path.join(ldir, "pc98basic.bin"))
    elif env in ("e4zero", "e4"):
        for bank in range(8):
            path = os.path.join(ldir, "pc98bank%d.bin" % bank)
            if bank == 2:
                shutil.copy(BASIC_BIN, path)
            elif env == "e4":
                shutil.copy(os.path.join(BANKS_DIR, "pc98bank%d.bin" % bank),
                            path)
            elif bank in (4, 5, 6, 7):
                open(path, "wb").write(bytes(32768))
            else:
                open(path, "wb").write(b"\xff" * 32768)
    else:
        raise SystemExit("unknown env: " + env)


def build_probe(name):
    src = os.path.join(MB_DIR, "probe-%s.S" % name)
    obj = os.path.join(SCRATCH, "probe-%s.o" % name)
    elf = os.path.join(SCRATCH, "probe-%s.elf" % name)
    binp = os.path.join(SCRATCH, "probe-%s.bin" % name)
    env = dict(os.environ)
    if IA16_BIN:
        env["PATH"] = IA16_BIN + ":" + env["PATH"]
    if IA16_LIB:
        env["LD_LIBRARY_PATH"] = IA16_LIB
    subprocess.run(["ia16-elf-gcc", "-march=i8086", "-c", src, "-o", obj],
                   check=True, env=env)
    subprocess.run(["ia16-elf-ld", "-Ttext", "0x0", "-o", elf, obj],
                   check=True, env=env)
    subprocess.run(["ia16-elf-objcopy", "-O", "binary", elf, binp],
                   check=True, env=env)
    return binp


def probe_image(name, sentinels=False, fmt="raw"):
    binp = build_probe(name)
    out = os.path.join(SCRATCH, "probe-%s-%s.img" % (name, fmt))
    cmd = [sys.executable, os.path.join(MB_DIR, "mkprobe.py"),
           "raw" if fmt == "raw" else "d88-probe", binp, out]
    if sentinels:
        cmd.append("--sentinels")
    subprocess.run(cmd, check=True)
    return out


def empty_d88():
    out = os.path.join(SCRATCH, "empty.d88")
    subprocess.run([sys.executable, os.path.join(MB_DIR, "mkprobe.py"),
                    "d88-empty", out], check=True)
    return out


# ---------------------------------------------------------------- cases

class Ctx:
    """Shared session for MB-1 / MB-2 / MB-6 on one boot."""

    def __init__(self, env):
        self.env = env
        self.vm = None
        self.mb1_screen = None
        self.mb1_raw = None

    def ensure_mb1(self):
        """Run the MB-1 flow; return (ok, detail)."""
        if self.mb1_screen is not None:
            return True, "already at Ok prompt"
        self.vm = VM(self.env)
        vm = self.vm
        lines = vm.wait_screen(FILES_PROMPT, 60)
        if lines is None:
            return False, "files prompt not reached in 60 s"
        vm.qmp.sendkey("ret")
        lines = vm.wait_screen(BANNER, 30)
        if lines is None:
            return False, "banner not reached in 30 s after Enter"
        lines = vm.wait_screen("Ok", 10)
        if lines is None:
            return False, "Ok prompt not reached"
        self.mb1_screen, self.mb1_raw = stable_screen(vm)
        return True, "files prompt -> Enter -> banner -> Ok"

    def close(self):
        if self.vm:
            self.vm.stop()
            self.vm = None


def strip_post_furniture(lines):
    """Blank the reference POST's screen furniture tails
    (tests/minimal-boot.md MB-1, revision 2026-12-04): on
    lines 1-2 everything past the BASIC's own text
    ("Disk version", the files prompt) is the E3 POST's
    memory/diagnostics display, not consumer state."""
    out = list(lines)
    for row, keep in ((0, len("Disk version")),
                      (1, len("How many files(0-15)? "))):
        out[row] = out[row][:keep] + " " * (80 - keep)
    return out


def case_mb1(ctx, ref):
    ok, detail = ctx.ensure_mb1()
    if not ok:
        return False, detail
    if ref is None:
        return True, detail + " (no reference comparison)"
    mine = strip_post_furniture(ctx.mb1_screen)
    ref = strip_post_furniture(ref)
    diffs = []
    for row in range(25):
        if mine[row] != ref[row]:
            diffs.append("line %d: got %r want %r"
                         % (row + 1, mine[row].rstrip(), ref[row].rstrip()))
    if diffs:
        return False, "screen differs from reference: " + "; ".join(diffs[:4])
    return True, detail + "; screen matches reference cell-for-cell"


def stable_screen(vm, tries=12):
    """Poll until two consecutive screen reads agree (the
    guest has settled), instead of a fixed sleep."""
    prev = None
    for _ in range(tries):
        cur, raw = vm.screen()
        if prev is not None and cur == prev[0]:
            return cur, raw
        prev = (cur, raw)
        time.sleep(0.3)
    return vm.screen()


def case_mb2(ctx):
    ok, detail = ctx.ensure_mb1()
    if not ok:
        return False, "MB-1 flow failed: " + detail
    vm = ctx.vm
    keys = ["p", "r", "i", "n", "t", "spc", "8", "slash", "2", "ret"]
    vm.qmp.sendkeys(keys)
    lines = vm.wait_screen("4", 20)
    if lines is None:
        return False, "no output after print 8/2"
    lines, _ = stable_screen(vm)
    stripped = [ln.strip() for ln in lines]
    try:
        echo = stripped.index("print 8/2")
    except ValueError:
        return False, "typed line not echoed; screen: %r" % (stripped[:8],)
    rest = stripped[echo + 1:]
    if "4" not in rest:
        return False, "no result line 4 after the echo; screen: %r" % (stripped[:8],)
    idx4 = rest.index("4")
    if "Ok" not in rest[idx4 + 1:]:
        return False, "no fresh Ok after the result"
    return True, "print 8/2 echoed, result 4 printed, back at Ok"


def case_mb6(ctx):
    ok, detail = ctx.ensure_mb1()
    if not ok:
        return False, "MB-1 flow failed: " + detail
    raw = ctx.mb1_raw
    lines = ctx.mb1_screen
    checks = 0
    for row, line in enumerate(lines):
        for col, ch in enumerate(line):
            if ch == " ":
                continue
            cell = row * 80 + col
            if raw[cell * 2] != ord(ch):
                return False, "char plane mismatch at line %d col %d" % (row + 1, col + 1)
            if raw[0x2000 + cell * 2] != 0xE1:
                return False, ("attribute at line %d col %d is 0x%02x, want 0xe1"
                                % (row + 1, col + 1, raw[0x2000 + cell * 2]))
            checks += 1
    if checks == 0:
        return False, "screen is empty"
    return True, "%d non-blank cells: char at A0000+2n, attribute 0xe1 at A2000+2n" % checks


def _sha256_file(path):
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.digest()


def case_ide_read(env):
    """Run the project IDE class against a QEMU primary-master disk."""
    if env != "e4":
        return False, "IDE runtime case is defined for the project bank set"
    floppy = probe_image("ide")
    first_sector = bytes((i * 73 + 19) & 0xFF for i in range(512))
    ide_path = os.path.join(SCRATCH, "ide-probe.raw")
    with open(ide_path, "wb") as disk:
        disk.write(first_sector)
        disk.truncate(100 * 1024 * 1024)
    before = _sha256_file(ide_path)
    vm = VM(env, floppy=floppy, ide=ide_path)
    result = None
    try:
        result = vm.wait_result(
            30, lambda block: struct.unpack_from("<H", block)[0] == 0xD00D)
        if result is not None:
            equip = struct.unpack("<H", vm.mem(0x055C, 2))[0]
            class0 = struct.unpack("<H", vm.mem(0x04B0, 2))[0]
            class8 = struct.unpack("<H", vm.mem(0x04C0, 2))[0]
            vector = vm.mem(0x006C, 4)
            int1b = (struct.unpack_from("<H", vector, 2)[0],
                     struct.unpack_from("<H", vector, 0)[0])
            ax84, bx84, cx84, dx84, flags84, ax06, flags06 = \
                struct.unpack_from("<7H", result, 2)
            sector = vm.mem(0x10000, 512)
    finally:
        vm.stop()
    after = _sha256_file(ide_path)
    problems = []
    if result is None:
        problems.append("IDE probe did not complete; result magic absent")
    else:
        if not (equip & 0x0100):
            problems.append("DISK_EQUIP=%04xh lacks IDE bit 8" % equip)
        if (class0, class8) != (0xF800, 0xF800):
            problems.append("IDE class entries=%04xh/%04xh" % (class0, class8))
        if int1b[0] != 0xF800 or not (0 <= int1b[1] < 0x4000):
            problems.append("INT 1Bh vector=%04x:%04x" % int1b)
        if ((ax84 >> 8) != 0x0F or bx84 != 512 or not cx84 or
            not (dx84 >> 8) or not (dx84 & 0xFF) or (flags84 & 1)):
            problems.append("extended SENSE=%04x/%04x/%04x/%04x CF=%d"
                        % (ax84, bx84, cx84, dx84, flags84 & 1))
        if (ax06 >> 8, flags06 & 1) != (0, 0):
            problems.append("READ result AX=%04x CF=%d" % (ax06, flags06 & 1))
        if sector != first_sector:
            problems.append("LBA 0 bytes differ from the attached disk")
    if before != after:
        problems.append("IDE probe changed the test disk image")
    try:
        os.unlink(ide_path)
    except OSError:
        pass
    if problems:
        return False, "; ".join(problems)
    return True, "project POST registered IDE; INT 1Bh read LBA 0 with no disk writes"


def parse_ipl_block(blk):
    words = struct.unpack_from("<13H", blk, 2)
    names = ["AX", "BX", "CX", "DX", "SI", "DI", "BP", "SP", "SS",
             "DS", "ES", "CS", "FLAGS"]
    out = dict(zip(names, words))
    out["boot_byte"] = blk[0x1C]
    out["flag0"] = blk[0x1D]
    out["loaded_1024"] = blk[0x1E]
    out["loaded_512"] = blk[0x1F]
    return out


def case_mb3(env, assert_mode):
    img = probe_image("ipl", sentinels=True)
    vm = VM(env, floppy=img)
    try:
        blk = vm.wait_result(30, lambda b: struct.unpack_from("<H", b, 0)[0] == 0xD00D)
        if blk is None:
            return False, "probe IPL never ran (no result magic in 30 s)"
        st = parse_ipl_block(blk)
        desc = ("CS=%04x DS=%04x ES=%04x SS=%04x SP=%04x AX=%04x BX=%04x "
                "CX=%04x DX=%04x SI=%04x DI=%04x BP=%04x FLAGS=%04x "
                "[0584]=%02x [0500]=%02x load1024=%d load512=%d"
                % (st["CS"], st["DS"], st["ES"], st["SS"], st["SP"],
                   st["AX"], st["BX"], st["CX"], st["DX"], st["SI"],
                   st["DI"], st["BP"], st["FLAGS"], st["boot_byte"],
                   st["flag0"], st["loaded_1024"], st["loaded_512"]))
        if not assert_mode:
            return True, "recorded: " + desc
        problems = []
        if st["CS"] != 0x1FE0:
            problems.append("CS=%04x want 1fe0 (FD load segment)" % st["CS"])
        if st["DS"] != 0:
            problems.append("DS=%04x want 0000" % st["DS"])
        if st["BP"] != 0:
            problems.append("BP=%04x want 0000" % st["BP"])
        if not (st["FLAGS"] & 0x200):
            problems.append("IF clear at entry")
        if st["boot_byte"] != 0x90:
            problems.append("[0584]=%02x want 90" % st["boot_byte"])
        if st["loaded_512"] != 1:
            problems.append("512-byte load sentinel (offset 510) missing")
        if st["loaded_1024"] != 0:
            problems.append("load reached offset 1022; the measured load is 512 bytes")
        if problems:
            return False, "; ".join(problems) + " | " + desc
        return True, desc
    finally:
        vm.stop()


def case_mb4a(env):
    vm = VM(env, floppy=empty_d88())
    try:
        lines = vm.wait_screen(FILES_PROMPT, 60)
        if lines is None:
            return False, "no fall-through to the files prompt in 60 s"
        vm.qmp.sendkey("ret")
        lines = vm.wait_screen(BANNER, 30)
        if lines is None:
            return False, "files prompt reached but banner did not follow Enter"
        return True, "unreadable FD fell through to BASIC"
    finally:
        vm.stop()


def case_mb4b(env):
    img = probe_image("ipl", sentinels=True)
    vm = VM(env, floppy=img)
    try:
        blk = vm.wait_result(30, lambda b: struct.unpack_from("<H", b, 0)[0] == 0xD00D)
        if blk is None:
            return False, "probe IPL never ran (no result magic in 30 s)"
        deadline = time.time() + 3.0
        while time.time() < deadline:
            lines, _ = vm.screen()
            if any("BASIC(86)" in ln for ln in lines):
                return False, "BASIC banner appeared despite a bootable FD"
            time.sleep(0.3)
        return True, "bootable FD entered; BASIC fallback suppressed"
    finally:
        vm.stop()


def case_mb5(env):
    img = probe_image("kbd")
    vm = VM(env, floppy=img)
    try:
        blk = vm.wait_result(30, lambda b: b[2] == 1)
        if blk is None:
            return False, "probe never reached the first read"
        for _ in range(4):
            time.sleep(0.4)
            blk = vm.mem(RESULT_PHYS, 8)
            if blk[2] != 1:
                return False, "first read returned without a key (stage=%d)" % blk[2]
        vm.qmp.sendkey("a")
        blk = vm.wait_result(15, lambda b: b[2] == 2)
        if blk is None:
            return False, "first read did not return after key a"
        if blk[3] != 0x61:
            return False, "first read AL=%02x want 61 (a)" % blk[3]
        vm.qmp.sendkey("b")
        blk = vm.wait_result(15, lambda b: struct.unpack_from("<H", b, 0)[0] == 0xD00D)
        if blk is None:
            return False, "second read did not return after key b"
        if blk[4] != 0x62:
            return False, "second read AL=%02x want 62 (b)" % blk[4]
        return True, "AH=00h blocked with an empty buffer, then returned 61/62 in FIFO order"
    finally:
        vm.stop()


CASES = ["MB-1", "MB-2", "MB-3a", "MB-3b", "MB-4a", "MB-4b", "MB-5", "MB-6", "MB-IDE-READ"]


def dump_probe(env, which, fmt="raw"):
    if which == "ipl":
        img = probe_image("ipl", sentinels=True, fmt=fmt)
        vm = VM(env, floppy=img)
        try:
            blk = vm.wait_result(40, lambda b: struct.unpack_from("<H", b, 0)[0] == 0xD00D)
            if blk is None:
                print("no result magic in 40 s")
                return 1
            st = parse_ipl_block(blk)
            for key in ["CS", "DS", "ES", "SS", "SP", "AX", "BX", "CX",
                        "DX", "SI", "DI", "BP", "FLAGS"]:
                print("%s=%04x" % (key, st[key]))
            print("[0584]=%02x [0500]=%02x load1024=%d load512=%d"
                  % (st["boot_byte"], st["flag0"], st["loaded_1024"],
                     st["loaded_512"]))
            return 0
        finally:
            vm.stop()
    else:
        img = probe_image("kbd")
        vm = VM(env, floppy=img)
        try:
            blk = vm.wait_result(40, lambda b: b[2] == 1)
            if blk is None:
                print("probe never reached the first read")
                return 1
            print("stage 1 (blocked on first read)")
            vm.qmp.sendkey("a")
            blk = vm.wait_result(15, lambda b: b[2] == 2)
            if blk is None:
                print("first read did not return")
                return 1
            print("first read AL=%02x" % blk[3])
            vm.qmp.sendkey("b")
            blk = vm.wait_result(15, lambda b: struct.unpack_from("<H", b, 0)[0] == 0xD00D)
            if blk is None:
                print("second read did not return")
                return 1
            print("second read AL=%02x" % blk[4])
            return 0
        finally:
            vm.stop()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", required=True)
    ap.add_argument("--cases", default=",".join(CASES))
    ap.add_argument("--ref", default="e3")
    ap.add_argument("--dump", choices=["ipl", "kbd"])
    ap.add_argument("--img", choices=["raw", "d88"], default="raw")
    ap.add_argument("--json", action="store_true",
                    help="print one JSON result object per case")
    args = ap.parse_args()
    os.makedirs(SCRATCH, exist_ok=True)
    if args.dump:
        return dump_probe(args.env, args.dump, fmt=args.img)

    wanted = [c.strip() for c in args.cases.split(",") if c.strip()]
    results = {}

    need_session = any(c in wanted for c in ("MB-1", "MB-2", "MB-6"))
    ref_screen = None
    if need_session and args.env != args.ref and "MB-1" in wanted:
        refctx = Ctx(args.ref)
        try:
            ok, detail = refctx.ensure_mb1()
            if ok:
                ref_screen = refctx.mb1_screen
            else:
                print("reference (%s) MB-1 flow failed: %s" % (args.ref, detail))
        finally:
            refctx.close()

    ctx = Ctx(args.env) if need_session else None
    allok = True
    try:
        for case in wanted:
            if case == "MB-1":
                res = case_mb1(ctx, ref_screen)
            elif case == "MB-2":
                res = case_mb2(ctx)
            elif case == "MB-6":
                res = case_mb6(ctx)
            elif case == "MB-IDE-READ":
                res = case_ide_read(args.env)
            elif case == "MB-3a":
                res = case_mb3(args.env, assert_mode=True)
            elif case == "MB-3b":
                res = case_mb3(args.env, assert_mode=False)
            elif case == "MB-4a":
                res = case_mb4a(args.env)
            elif case == "MB-4b":
                res = case_mb4b(args.env)
            elif case == "MB-5":
                res = case_mb5(args.env)
            else:
                res = (False, "unknown case")
            results[case] = res
            if args.json:
                status = "pass" if res[0] else "fail"
                if case == "MB-3b" and res[0]:
                    status = "record"
                print(json.dumps({"case": case, "status": status,
                                  "detail": res[1]}), flush=True)
            else:
                print("%s: %s - %s" % (case, "PASS" if res[0] else "FAIL",
                                       res[1]), flush=True)
            allok = allok and res[0]
    finally:
        if ctx:
            ctx.close()
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
