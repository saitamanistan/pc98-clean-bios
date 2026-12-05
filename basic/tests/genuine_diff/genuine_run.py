#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Genuine-leg runner for the BASIC differential rig.

Runs one plain-text BASIC listing under the genuine N88-BASIC(86)
(the full 96 KiB genuine image, E8000h frame) on the project's
Unicorn stub machine and prints the program's PRINT output to
stdout, one line per line.

The stub machine and the emulation drive -- the emu slices,
IRQ/keyboard delivery, screen waits and the RUN capture loop --
are in C (genuine_run_c.c, libunicorn's C API, loaded through
ctypes and built on demand; see the Makefile in this directory).
The C code is a semantic mirror of the bench machine
(tests/harness/bios_harness.py) and of this leg's original
pure-Python drive, whose budgets, pacing and published state it
copies exactly.  Profiling (2026-12-05) showed ~99% of the
Python drive's wall time inside emu_start, throttled by a
per-instruction Python code hook; the C loop reproduced the
Python drive's output byte for byte (verified on the boot check,
six corpus programs and the full-corpus differ), and the Python
drive was then removed.  Python keeps the orchestration: boot
sequencing, the published post-POST state construction below,
LIST verification and output trimming.

The genuine ROM images are LOCAL ONLY (see ../genuine-roms/README.md);
they are never committed.  If they are not placed, this runner exits
with status 3 and a clear message.

Boot route (established by the rig investigation, 2026-12-05):
the full POST from the reset vector stalls in the ITF on the
battery-backed software-DIP store, which the stub does not emulate.
Instead the runner publishes the post-POST state measured from the
genuine set running under the project's QEMU fork (interrupt vector
table, work-area cells) and enters the genuine cold start directly
at E800:0000.  The cold start completes: it prints the files prompt,
and after the answer the banner and the Ok prompt.

Substituted elements (stub fidelity notes, see the rig README):
- the text-GDC status ports (60h/A0h) toggle the VSYNC bit, which
  the ITF/POST code polls;
- the timer (IRQ0, vector 08h) and VSYNC (IRQ2, vector 0Ah)
  handlers are invoked periodically from the drive loop, only
  while the guest has interrupts enabled -- the genuine cold start
  waits for a VSYNC interrupt during its display setup;
- keys are delivered one make code at a time through the genuine
  keyboard ISR (vector 09h), with guest instructions run between
  keys: burst delivery loses keys in this stub environment;
- the interpreter's console cell [0060:0474] bit 1 (text-RAM cell
  stride select) stays clear in this environment, so the screen is
  written with 4-byte cells; the screen decoder reads the same bit
  and applies the matching stride.  The interpreter's console also
  lays logical lines out in 40-column cells, so one 80-column
  screen row carries two logical lines; the extractor splits them.

The files prompt is answered with "0"; in this stub environment the
cold-start-phase key translation renders the digit differently and
the interpreter allocates a different file count than 0.  The count
only changes the banner's "Bytes free" figure, which is not part of
the extracted program output.

Program entry is by typing the listing at the editor (verified with
LIST before RUN; a mistyped line is re-entered by number).  Output
extraction takes the logical lines between the RUN echo and the
returning Ok.  Programs must keep their printed lines short
(<= 38 characters) and few (<= ~30 lines) so nothing scrolls off
the 25-line screen; see the corpus README.
"""

import ctypes
import os
import re
import struct
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.join(_REPO, "tests", "harness"))

import bios_harness as bh  # noqa: E402  (only _key_bytes is used)

ROM_DIR = os.path.join(_REPO, "basic", "tests", "genuine-roms")
BIOS_ROM = os.path.join(ROM_DIR, "bios.rom")
ITF_ROM = os.path.join(ROM_DIR, "itf.rom")

# Post-POST interrupt vectors measured from the genuine ROM set
# (segment:offset), at the "How many files(0-15)?" prompt.
IVT = {
    0x00: (0xFD80, 0x0936), 0x01: (0xFD80, 0x0936),
    0x02: (0xFD80, 0x08F0), 0x03: (0xFD80, 0x0936),
    0x04: (0xFD80, 0x0936), 0x07: (0xFD80, 0x0936),
    0x08: (0xFD80, 0x060D), 0x09: (0xFD80, 0x0E47),
    0x0A: (0xFD80, 0x0937), 0x0B: (0xFD80, 0x0937),
    0x0C: (0xFD80, 0x1833), 0x0D: (0xFD80, 0x0937),
    0x0E: (0xFD80, 0x0937), 0x0F: (0xFD80, 0x0937),
    0x10: (0xFD80, 0x0936), 0x11: (0xFD80, 0x0937),
    0x12: (0xFD80, 0x0937), 0x13: (0xFD80, 0x0937),
    0x14: (0xFD80, 0x22F7), 0x15: (0xFD80, 0x0937),
    0x16: (0xFD80, 0x0937), 0x17: (0xFD80, 0x0937),
    0x18: (0xFD80, 0x0ABD), 0x19: (0xFD80, 0x1596),
    0x1A: (0xFD80, 0x0680), 0x1B: (0xFD80, 0x1A82),
    0x1C: (0xFD80, 0x0500), 0x1D: (0xFD80, 0x0936),
    0x1E: (0xE800, 0x000A), 0x1F: (0xFD80, 0x0200),
}


class RigError(Exception):
    pass


# -- the C drive library ------------------------------------------
#
# libgenuine_run_c.so is a build artifact (see the Makefile in
# this directory); it is built on demand if missing or stale.
# It does not link libunicorn: the loader below loads the
# libunicorn bundled with the installed unicorn package with
# RTLD_GLOBAL first, and the .so's uc_* symbols resolve from it.

def _load_lib():
    import unicorn
    pkg = os.path.dirname(unicorn.__file__)
    for name in ("libunicorn.so.2", "libunicorn.so"):
        path = os.path.join(pkg, "lib", name)
        if os.path.exists(path):
            ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
            break
    so = os.path.join(_HERE, "libgenuine_run_c.so")
    src = os.path.join(_HERE, "genuine_run_c.c")
    if (not os.path.exists(so)
            or os.path.getmtime(so) < os.path.getmtime(src)):
        subprocess.run(
            ["make", "-C", _HERE,
             "PYTHON=" + sys.executable, "libgenuine_run_c.so"],
            check=True)
    lib = ctypes.CDLL(so)
    lib.gr_create.restype = ctypes.c_void_p
    lib.gr_create.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                              ctypes.c_uint32]
    lib.gr_destroy.restype = None
    lib.gr_destroy.argtypes = [ctypes.c_void_p]
    lib.gr_boot_regs.restype = None
    lib.gr_boot_regs.argtypes = [ctypes.c_void_p]
    lib.gr_run_at.restype = None
    lib.gr_run_at.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                              ctypes.c_uint32, ctypes.c_uint32]
    lib.gr_slice.restype = None
    lib.gr_slice.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_idle.restype = None
    lib.gr_idle.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_wait_screen.restype = ctypes.c_int
    lib.gr_wait_screen.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32]
    lib.gr_wait_stable.restype = ctypes.c_int
    lib.gr_wait_stable.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    lib.gr_screen_text.restype = ctypes.c_uint32
    lib.gr_screen_text.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32]
    lib.gr_type_makes.restype = None
    lib.gr_type_makes.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                  ctypes.c_uint32, ctypes.c_uint32]
    lib.gr_run_capture.restype = ctypes.c_uint32
    lib.gr_run_capture.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                   ctypes.c_uint32, ctypes.c_uint8]
    lib.gr_plot_copy.restype = None
    lib.gr_plot_copy.argtypes = [ctypes.c_void_p,
                                 ctypes.POINTER(ctypes.c_uint32),
                                 ctypes.c_uint32]
    lib.gr_err_count.restype = ctypes.c_uint64
    lib.gr_err_count.argtypes = [ctypes.c_void_p]
    return lib


_LIB = None


def lib():
    global _LIB
    if _LIB is None:
        _LIB = _load_lib()
    return _LIB


def _writes_blob():
    """The published post-POST state, as (addr, bytes) records:
    the IVT image built from IVT above and the work-area cells
    measured from the genuine set (see the module docstring),
    byte for byte."""
    ivt = bytearray(1024)
    for vec, (seg, off) in IVT.items():
        struct.pack_into("<HH", ivt, vec * 4, off, seg)
    recs = [
        (0x000, bytes(ivt)),
        (0x401, struct.pack("<H", 120)),        # memory size
        (0x500, bytes([0x23, 0x24])),           # machine, [0501]
        (0x524, struct.pack("<HH", 0x0502, 0x0502)),
        (0x53C, bytes([0x84])),                 # CRT_MODE
        (0x597, bytes([0x84])),
        (0x5C0, bytes([0x80])),                 # DIP result
    ]
    return b"".join(struct.pack("<II", addr, len(data)) + data
                    for addr, data in recs)


class GenuineRun:
    """One genuine-leg session.  The drive primitives delegate
    to the C library; the session logic (boot sequence, program
    entry with LIST verification, output trimming) is here."""

    def __init__(self):
        img = open(BIOS_ROM, "rb").read()
        itf = open(ITF_ROM, "rb").read()
        if len(img) != 98304:
            raise RigError("bios.rom: expected 98304 bytes, got %d"
                           % len(img))
        if len(itf) != 32768:
            raise RigError("itf.rom: expected 32768 bytes, got %d"
                           % len(itf))
        # Bank packaging mirrors the fork's: bank 2 is the BASIC
        # body (== the first 32 KiB of the combined image), banks
        # 5..7 are the combined image itself in the E8000h frame,
        # bank 4 is the ITF.
        zero = bytes(32768)
        banks = b"".join([zero, zero, img[0:32768], zero, itf,
                          img[0:32768], img[32768:65536],
                          img[65536:98304]])
        writes = _writes_blob()
        self._sess = lib().gr_create(banks, writes, len(writes))
        if not self._sess:
            raise RigError("genuine_run_c: gr_create failed")
        self.errs = []
        self.plot = []          # (dx, cx, char) from the plot hook

    def close(self):
        if getattr(self, "_sess", None):
            lib().gr_destroy(self._sess)
            self._sess = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    # -- screen ----------------------------------------------------

    def screen_text(self):
        buf = ctypes.create_string_buffer(4096)
        n = lib().gr_screen_text(self._sess, buf, 4096)
        return buf.raw[:n].decode("ascii")

    def logical_lines(self):
        """The C screen decoder already applies the cell-stride
        rule and splits the 40-column logical lines (see the
        module docstring); screen_text returns them joined."""
        return self.screen_text().split("\n")

    # -- drive -----------------------------------------------------

    def _run(self, cs, ip, budget=200000):
        lib().gr_run_at(self._sess, cs, ip, budget)

    def _slice(self, budget=60000):
        lib().gr_slice(self._sess, budget)

    def idle(self, slices):
        lib().gr_idle(self._sess, slices)

    def wait_screen(self, needle, cap=600):
        return bool(lib().gr_wait_screen(
            self._sess, needle.encode("ascii"), cap))

    def wait_stable(self, cap=500):
        return bool(lib().gr_wait_stable(self._sess, cap))

    def type_text(self, text, gap=4):
        """One make code at a time; burst delivery loses keys in
        this stub environment."""
        makes = bytes(bh._key_bytes(text))
        lib().gr_type_makes(self._sess, makes, len(makes), gap)

    # -- session ---------------------------------------------------

    def boot(self):
        lib().gr_boot_regs(self._sess)
        self._run(0xE800, 0x0000, budget=100000)
        if not self.wait_screen("How many files", cap=300):
            raise RigError("files prompt never appeared\n"
                           + self.screen_text())
        self.type_text("0\r")
        # The banner print is lazy in this environment (it is
        # flushed by later key activity); readiness is proven by
        # the LIST verification in enter_program, not by the
        # banner.  Just let the transition settle.
        self.idle(60)
        self.wait_stable(400)
        # Editor synchronisation: one full shifted key (make, key,
        # release) and a CR, absorbed by the editor's first cycle.
        self.type_text("A\r")
        self.idle(20)

    def _listing(self):
        """Parse the current screen's LIST output into
        {line number: text} (whitespace-collapsed)."""
        found = {}
        for line in self.logical_lines():
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[0].isdigit():
                found[int(parts[0])] = " ".join(parts[1].split())
            elif len(parts) == 1 and parts[0].isdigit():
                found[int(parts[0])] = ""
        return found

    @staticmethod
    def _canon(text):
        """Canonical form for LIST comparison: whitespace removed,
        numeric literal respellings normalised (the genuine LIST
        prints double constants with a '#' suffix and exponents
        with a sign and leading zeros)."""
        t = "".join(text.split())
        t = re.sub(r"([0-9.])#", r"\1", t)
        t = re.sub(r"(\d)E\+0*(\d)", r"\1E\2", t)
        t = re.sub(r"(\d)E-0*(\d)", r"\1E-\2", t)
        return t

    @classmethod
    def _line_match(cls, want_text, have_text):
        """A stored line matches when the canonical forms agree,
        or when the letter skeletons and the numeric literal
        VALUES agree (literal respelling by the lister)."""
        if have_text is None:
            return False
        if cls._canon(want_text) == cls._canon(have_text):
            return True
        num_re = r"\d+\.?\d*(?:E[+-]?\d+)?"
        w_nums = [float(x) for x in re.findall(num_re, want_text)]
        h_nums = [float(x) for x in re.findall(num_re, have_text)]
        if w_nums != h_nums:
            return False
        w_skel = re.sub(num_re, "#", cls._canon(want_text))
        h_skel = re.sub(num_re, "#", cls._canon(have_text))
        return w_skel == h_skel

    _NUM_RE = None  # compiled in _skeleton

    @classmethod
    def _skeleton(cls, line):
        """The line with every numeric literal (outside string
        literals) replaced by a single placeholder.  The genuine
        LIST reprints literals from their stored MBF values, so a
        literal may come back in another spelling of a different
        precision class -- or flushed to 0 (3E-39 lists as 0!).
        The skeleton is the last-resort comparison for such
        lines: structure and literal POSITIONS must agree, the
        literal values themselves are not checked on this path.
        """
        import re
        if cls._NUM_RE is None:
            cls._NUM_RE = re.compile(
                r"(\d+\.?\d*|\.\d+)([Ee][+-]?\d+)?[%!#]?")
        out = []
        in_str = False
        i = 0
        buf = ""
        while i < len(line):
            ch = line[i]
            if ch == '"':
                if not in_str:
                    out.append(cls._NUM_RE.sub("<N>", buf))
                    buf = ""
                in_str = not in_str
                out.append(ch)
                i += 1
                continue
            if in_str:
                out.append(ch)
            else:
                buf += ch
            i += 1
        if buf:
            out.append(cls._NUM_RE.sub("<N>", buf))
        return cls._canon("".join(out))

    def _verify_chunk(self, chunk):
        """LIST one chunk of line numbers and return the list of
        its lines that do not verify.  The screen is cleared
        first so the chunk's LIST output cannot scroll its head
        out of the stub window before capture.  Lines longer
        than the 40-cell console wrap onto the next screen line,
        so a line that fails the direct comparison falls back to
        an ordered substring scan over the whole captured LIST
        text (canonicalised the same way)."""
        first = int(chunk[0].split(None, 1)[0])
        last = int(chunk[-1].split(None, 1)[0])
        self.type_text("CLS\r")
        self.idle(10)
        self.type_text("LIST %d-%d\r" % (first, last))
        self.wait_stable(300)
        captured = self.logical_lines()
        have = self._listing()
        bad = []
        for line in chunk:
            num, _, rest = line.partition(" ")
            if not self._line_match(" ".join(rest.split()),
                                    have.get(int(num))):
                bad.append(line)
        if bad:
            text = self._canon("".join(captured))
            pos = 0
            still = []
            for line in bad:
                needle = self._canon(line)
                idx = text.find(needle, pos)
                if idx < 0:
                    still.append(line)
                else:
                    pos = idx + len(needle)
            bad = still
        if bad:
            # Last resort: skeleton comparison (see _skeleton).
            text = self._skeleton("".join(captured))
            pos = 0
            still = []
            for line in bad:
                needle = self._skeleton(line)
                idx = text.find(needle, pos)
                if idx < 0:
                    still.append(line)
                else:
                    pos = idx + len(needle)
            bad = still
        return bad

    def enter_program(self, source_lines):
        chunks = [source_lines[i:i + 8]
                  for i in range(0, len(source_lines), 8)]
        todo = list(source_lines)
        for _round in range(3):
            if not todo:
                return
            for line in todo:
                self.type_text(line + "\r")
            self.idle(10)
            todo = []
            for chunk in chunks:
                todo.extend(self._verify_chunk(chunk))
        if todo:
            raise RigError(
                "LIST verification failed for lines %s\n%s"
                % ([ln.split(None, 1)[0] for ln in todo],
                   self.screen_text()))

    # The interpreter's character plot store: F320:171C
    # (mov %ax,%es:(%di)).  At that point AX holds the character
    # word (AL = the character), CX the column within the line
    # and DX the line slot.  Recording the stores gives the exact
    # console character stream in order -- immune to the screen
    # window's scrolling, cell pairing and in-place line growth
    # that make snapshot decoding unreliable.  The recording
    # hook itself is in the C drive (a ranged hook on the store).

    def _plot_lines(self):
        """Group the recorded plot stores into logical lines: a
        store at column 0, or on a different line slot (DX) than
        the current group, starts a new line; characters land by
        column within the line.  The function-key guide row has
        its own slot and forms its own groups."""
        lines = []
        cur = None
        for _dx, cx, al in self.plot:
            if cx == 0 or cur is None:
                cur = []
                lines.append(cur)
            while len(cur) <= cx:
                cur.append(" ")
            cur[cx] = chr(al) if 32 <= al < 127 else " "
        return ["".join(chars).rstrip() for chars in lines]

    def run_program(self):
        """RUN and capture the output from the plot-store stream
        (see the PLOT_ADDR note above): polling the text screen
        is not reliable here because the stub screen's scrolling
        window is short and a PRINT line's number is completed
        in place after its label, so snapshots tear.  The C
        capture loop types RUN, resets the store list right
        after the CR is delivered (the echo is plotted during
        typing, and no guest execution happens between the CR
        delivery and the reset, so the stream then holds the
        program output proper), and runs until the screen is
        stable."""
        run_makes = bytes(bh._key_bytes("RUN"))
        cr_make = bh._key_bytes("\r")[0]
        n = lib().gr_run_capture(self._sess, run_makes,
                                 len(run_makes), cr_make)
        buf = (ctypes.c_uint32 * (n * 3))()
        lib().gr_plot_copy(self._sess, buf, n)
        self.plot = [(buf[i * 3], buf[i * 3 + 1], buf[i * 3 + 2])
                     for i in range(n)]
        lines = [ln for ln in self._plot_lines()
                 if 'load "' not in ln and 'save "' not in ln]
        # The output ends at the returning "Ok" (exclusive).
        out = []
        for line in lines:
            if line.strip() == "Ok":
                break
            out.append(line)
        while out and not out[0]:
            out.pop(0)
        while out and not out[-1]:
            out.pop()
        return out

    def run_listing(self, source):
        self.boot()
        lines = [ln for ln in source.splitlines() if ln.strip()]
        self.enter_program(lines)
        # Clear the screen so the RUN echo and the program output
        # cannot scroll off before extraction.
        self.type_text("CLS\r")
        self.idle(15)
        return self.run_program()


BOOT_CHECK_LISTING = "10 PRINT 6*7\n"


def main(argv):
    if not (os.path.exists(BIOS_ROM) and os.path.exists(ITF_ROM)):
        print("genuine_run: no genuine ROM placed in %s -- skipped"
              % ROM_DIR, file=sys.stderr)
        return 3
    boot_check = "--boot-check" in argv
    args = [a for a in argv if not a.startswith("--")]
    try:
        run = GenuineRun()
        if boot_check:
            out = run.run_listing(BOOT_CHECK_LISTING)
            if out == [" 42"]:
                print("BOOT OK: genuine N88-BASIC(86) cold start "
                      "completed; 10 PRINT 6*7 -> ' 42'")
                return 0
            print("BOOT CHECK FAILED: expected [' 42'], got %r"
                  % (out,))
            print(run.screen_text())
            return 1
        if len(args) != 1:
            print("usage: genuine_run.py [--boot-check] LISTING.bas",
                  file=sys.stderr)
            return 2
        source = open(args[0]).read()
        for line in run.run_listing(source):
            print(line)
        return 0
    except RigError as exc:
        print("genuine_run: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
