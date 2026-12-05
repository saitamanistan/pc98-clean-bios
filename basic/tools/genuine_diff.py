#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exploratory output comparison against the locally supplied reference ROM."""
import argparse
from collections import Counter, deque
from datetime import datetime
import importlib.util
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
BASIC_DIR = ROOT / "basic"
TOOLS_DIR = BASIC_DIR / "tools"
DEFAULT_ROM_DIR = BASIC_DIR / "tests" / "genuine-rom"
DEFAULT_CORPUS = BASIC_DIR / "tests" / "genuine_diff" / "corpus"
DEFAULT_FINDINGS = BASIC_DIR / "tests" / "genuine_diff" / "findings"
RUN_BASIC = TOOLS_DIR / "run_basic.py"
BIOS_SIZE = 0x18000
ITF_SIZE = 0x8000


class TextRamOutputCapture:
    """Capture character writes as an exact text stream from text RAM."""

    START = b"@@BEGIN@@"
    END = b"@@END@@"
    BASE = 0xA0000
    SIZE = 0x4000
    COLS = 80
    ROWS = 25

    def __init__(self):
        self.screen = bytearray(b" " * (self.COLS * self.ROWS))
        self.output = bytearray()
        self.started = False
        self.complete = False
        self.runtime_error = False
        self.error_row = None
        self.last_cell = None

    def write(self, address, size, value):
        """Consume one Unicorn memory-write callback."""
        for index in range(size):
            byte_address = address + index
            offset = byte_address - self.BASE
            if not 0 <= offset < self.SIZE or offset & 1:
                continue  # text attributes are interleaved with characters
            cell = offset // 2
            if cell >= len(self.screen):
                continue
            char = (value >> (8 * index)) & 0xFF
            self.screen[cell] = char

            if not self.started:
                marker_at = self._find_marker(self.START)
                if marker_at is not None:
                    self.started = True
                    self.last_cell = marker_at + len(self.START) - 1
                continue
            if self.complete or self.runtime_error:
                continue

            row, col = divmod(cell, self.COLS)
            if self.last_cell is not None:
                old_row, old_col = divmod(self.last_cell, self.COLS)
                if row > old_row:
                    if self.error_row is not None and row > self.error_row:
                        self.output.extend(b"\n" * (row - self.error_row))
                        self.runtime_error = True
                        return
                    if self.output:
                        self.output.extend(b"\n" * (row - old_row))
                elif row == old_row and col > old_col + 1:
                    self.output.extend(b" " * (col - old_col - 1))
            self.output.append(char)
            self.last_cell = cell
            if self.screen[row * self.COLS] == ord("?"):
                self.error_row = row

            if self._find_marker(self.END) is not None:
                del self.output[-len(self.END):]
                self.complete = True

    def _find_marker(self, marker):
        for row in range(self.ROWS):
            start = row * self.COLS
            found = bytes(self.screen[start:start + self.COLS]).find(marker)
            if found >= 0:
                return start + found
        return None


def build_banks(bios, itf):
    """Map the 96 KiB BIOS and reset-window ITF into the bench's bank slots."""
    if len(bios) != BIOS_SIZE:
        raise ValueError("bios.rom must be exactly 98,304 bytes (96 KiB)")
    if len(itf) != ITF_SIZE:
        raise ValueError("itf.rom must be exactly 32,768 bytes (32 KiB)")
    banks = [bytes(0x8000) for _ in range(8)]
    banks[4] = itf
    banks[5:8] = [bios[i:i + 0x8000]
                  for i in range(0, BIOS_SIZE, 0x8000)]
    return banks


def compare_bytes(left, right):
    """Return equality and the first differing byte offset, if any."""
    if left == right:
        return True, None
    common = min(len(left), len(right))
    for offset in range(common):
        if left[offset] != right[offset]:
            return False, offset
    return False, common


def extract_self_output(stdout):
    """Remove capture marker lines while preserving all program bytes."""
    lines = stdout.splitlines(keepends=True)
    begin = next((i for i, line in enumerate(lines)
                  if line.rstrip(b"\r\n") == b"@@BEGIN@@"), None)
    if begin is None:
        return stdout, "missing-markers"
    end = next((i for i in range(begin + 1, len(lines))
                if lines[i].rstrip(b"\r\n") == b"@@END@@"), None)
    if end is not None:
        return b"".join(lines[begin + 1:end]), "complete"
    output = b"".join(lines[begin + 1:])
    status = ("runtime-error" if any(line.lstrip().startswith(b"?")
                                      for line in lines[begin + 1:])
              else "partial")
    return output, status


def _tokenize_basic(source):
    """Load the project tokenizer without colliding with stdlib tokenize."""
    module_name = "_pc98_genuine_diff_tokenizer"
    module = sys.modules.get(module_name)
    if module is None:
        spec = importlib.util.spec_from_file_location(
            module_name, TOOLS_DIR / "tokenize.py")
        if spec is None or spec.loader is None:
            raise ImportError("cannot load basic/tools/tokenize.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module.tokenize(source)


def find_reference_images(rom_dir=DEFAULT_ROM_DIR):
    """Return the two local image paths, or None when the set is absent."""
    bios = Path(rom_dir) / "bios.rom"
    itf = Path(rom_dir) / "itf.rom"
    if not bios.is_file() or not itf.is_file():
        return None
    if bios.stat().st_size != BIOS_SIZE:
        raise ValueError(f"{bios}: expected 98,304 bytes, got {bios.stat().st_size}")
    if itf.stat().st_size != ITF_SIZE:
        raise ValueError(f"{itf}: expected 32,768 bytes, got {itf.stat().st_size}")
    return bios, itf


def _reference_runtime():
    """Load the shared Unicorn machine and the measured keyboard helpers."""
    harness_dir = ROOT / "tests" / "harness"
    if str(harness_dir) not in sys.path:
        sys.path.insert(0, str(harness_dir))
    import bios_harness as bh
    from unicorn import UC_HOOK_MEM_WRITE

    class ReferenceMachine(bh.Machine):
        def __init__(self, banks, cmt=None):
            self.system_port_c = 0xFF
            self.input_reads = deque(maxlen=64)
            self.input_port_counts = Counter()
            self.input_value_counts = Counter()
            super().__init__(banks, media=None, cmt=cmt)
            self.text_output = TextRamOutputCapture()
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self._text_write,
                             begin=TextRamOutputCapture.BASE,
                             end=TextRamOutputCapture.BASE
                             + TextRamOutputCapture.SIZE - 1)

        def _text_write(self, _uc, _access, address, size, value, _data):
            self.text_output.write(address, size, value)

        def port_in(self, port):
            if port == 0x35:
                value = self.system_port_c
            elif port == 0x9A0:
                value = super().port_in(0xA0)
            elif port == 0x9A8:
                value = super().port_in(0xA2)
            else:
                value = super().port_in(port)
            cs = self.uc.reg_read(bh.UC_X86_REG_CS)
            ip = self.uc.reg_read(bh.UC_X86_REG_IP)
            self.input_reads.append((port, value, cs, ip))
            self.input_port_counts[port] += 1
            self.input_value_counts[(port, value)] += 1
            return value

        def port_out(self, port, value):
            value &= 0xFF
            if port == 0x35:
                self.system_port_c = value
            elif port == 0x37 and not (value & 0x80):
                bit = (value >> 1) & 7
                if value & 1:
                    self.system_port_c |= 1 << bit
                else:
                    self.system_port_c &= ~(1 << bit)
            super().port_out(port, value)

    return bh, ReferenceMachine


def _cmt_image(source, name="TEST"):
    program = _tokenize_basic(source)
    name_block = name.encode("ascii")[:6].ljust(6, b"\0")
    return (b"\xd3" * 10 + name_block + program
            + b"\x1a\0\0\0\0")


def _reference_boot(banks, first_program, instruction_budget):
    bh, machine_class = _reference_runtime()
    stream = _cmt_image(first_program)
    machine = machine_class(banks, cmt=stream)
    # These are the documented empty-resident marker and the measured DIP
    # result for the local VX setup. POST may replace either value.
    machine.uc.mem_write(0x0500, b"\0")
    machine.uc.mem_write(0x0501, b"\0")
    machine.uc.mem_write(0x05C0, b"\xCE")
    machine.run(0xF800, 0x7FF0, budget=instruction_budget)
    screen = bh._screen_text(machine)
    if "Ok" not in screen and "How many files" in screen:
        bh._drive(machine, "0\r", lambda: "Ok" in bh._screen_text(machine),
                  slices=120)
        screen = bh._screen_text(machine)
    return bh, machine, "Ok" in screen


def _boot_finding(machine, findings_dir, budget):
    bh, _machine_class = _reference_runtime()
    cs = machine.uc.reg_read(bh.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bh.UC_X86_REG_IP)
    top_ports = machine.input_port_counts.most_common(8)
    repeated = machine.input_value_counts.most_common(8)
    report = [
        "# Reference BASIC startup probe",
        "",
        "Status: BASIC prompt not reached; this is a harness finding, not a",
        "BASIC output mismatch.",
        "",
        f"- Instruction budget: {budget}",
        f"- Last CPU location: {cs:04X}:{ip:04X}",
        "- Most-read ports: " + ", ".join(
            f"{port:04X}h ({count})" for port, count in top_ports),
        "- Repeated port values: " + ", ".join(
            f"{port:04X}h={value:02X}h ({count})"
            for (port, value), count in repeated),
        "- Visible text: " + repr(bh._screen_text(machine)[:320]),
        "",
        "The probe's current display stubs return fixed FIFO-empty status.",
        "See `spec/bios/boot-sequence.md`, section II-C, for observed wait",
        "locations and the next device-model questions.",
        "",
    ]
    findings_dir.mkdir(parents=True, exist_ok=True)
    (findings_dir / "boot-probe.md").write_text("\n".join(report),
                                               encoding="utf-8")
    return "\n".join(report)


def _run_self(program, instruction_budget):
    return subprocess.run(
        [sys.executable, str(RUN_BASIC), str(program),
         "--instructions", str(instruction_budget)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=False,
    )


def _type_and_wait(bh, machine, line, predicate, slices):
    return bh._drive(machine, line, predicate, slices=slices)


def _screen_has_runtime_error(screen):
    return any(screen[row * 80:(row + 1) * 80].lstrip().startswith("?")
               for row in range(25))


def _run_reference_program(bh, machine, source, instruction_slices):
    machine.cmt.stream = _cmt_image(source)
    machine.cmt.pos = 0
    loaded = _type_and_wait(
        bh, machine, 'LOAD "CAS2:TEST"\r',
        lambda: "Ok" in bh._screen_text(machine), instruction_slices)
    if not loaded:
        return None, "LOAD"
    ran = _type_and_wait(
        bh, machine, "RUN\r",
        lambda: (("@@END@@" in bh._screen_text(machine)
                 and "Ok" in bh._screen_text(machine))
                or _screen_has_runtime_error(bh._screen_text(machine))),
        instruction_slices)
    capture = machine.text_output
    if capture.complete:
        return bytes(capture.output), "complete"
    if capture.runtime_error:
        return bytes(capture.output), "runtime-error"
    if _screen_has_runtime_error(bh._screen_text(machine)):
        if capture.started:
            return bytes(capture.output), "runtime-error"
        return None, "OUTPUT-DECODE"
    if not ran and capture.started:
        return bytes(capture.output), "partial"
    if capture.started:
        return bytes(capture.output), "partial"
    return None, "OUTPUT-DECODE"


def _program_finding(machine, bh, program, findings_dir, stage):
    cs = machine.uc.reg_read(bh.UC_X86_REG_CS)
    ip = machine.uc.reg_read(bh.UC_X86_REG_IP)
    recent = machine.input_reads[-24:]
    report = [
        f"# Reference BASIC {stage} capture finding: {program}", "",
        f"The reference leg stopped during {stage}; no output pair was",
        "compared for this listing.", "",
        f"- Last CPU location: {cs:04X}:{ip:04X}",
        "- Recent input reads: " + repr(recent),
        "- Visible text: " + repr(bh._screen_text(machine)), "",
    ]
    findings_dir.mkdir(parents=True, exist_ok=True)
    name = Path(program).with_suffix("").as_posix().replace("/", "__")
    (findings_dir / f"capture-{name}.md").write_text(
        "\n".join(report), encoding="utf-8")
    return "\n".join(report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom-dir", type=Path, default=DEFAULT_ROM_DIR,
                        help="local-only genuine ROM directory")
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--findings-dir", type=Path, default=DEFAULT_FINDINGS)
    parser.add_argument("--instructions", type=int, default=80_000_000,
                        help="per-program self-run budget (default: %(default)s)")
    parser.add_argument("--boot-instructions", type=int, default=3_000_000,
                        help="reference startup budget (default: %(default)s)")
    parser.add_argument("--key-slices", type=int, default=120,
                        help="maximum keyboard-drive slices (default: %(default)s)")
    args = parser.parse_args(argv)

    try:
        images = find_reference_images(args.rom_dir)
        if images is None:
            print("SKIP: genuine ROM not placed; see "
                  "basic/tests/genuine-rom/README.md")
            return 0
        required_self_files = [
            BASIC_DIR / "basic_harness.bin",
            BASIC_DIR / "basic_harness.map",
            BASIC_DIR / "basic_gfx_ext.bin",
        ]
        missing_self_files = [path for path in required_self_files
                              if not path.is_file()]
        if missing_self_files:
            names = ", ".join(path.name for path in missing_self_files)
            raise ValueError(
                f"in-tree BASIC harness is not built ({names}); run "
                "make -C basic basic_harness.bin basic_gfx_ext.bin")
        bios_path, itf_path = images
        banks = build_banks(bios_path.read_bytes(), itf_path.read_bytes())
    except (OSError, ValueError) as exc:
        print(f"genuine-diff: {exc}", file=sys.stderr)
        return 2

    programs = sorted(args.corpus_dir.rglob("*.bas"))
    if not programs:
        print(f"genuine-diff: no .bas corpus files in {args.corpus_dir}",
              file=sys.stderr)
        return 2
    bh, machine, prompt = _reference_boot(
        banks, programs[0].read_text(encoding="ascii"), args.boot_instructions)
    if not prompt:
        report = _boot_finding(machine, args.findings_dir,
                               args.boot_instructions)
        print("BLOCKED: reference BASIC prompt not reached; no program pairs "
              "were compared.", file=sys.stderr)
        print(report, file=sys.stderr)
        return 0

    run_dir = args.findings_dir / datetime.now().strftime("run-%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    discoveries = 0
    for index, program in enumerate(programs):
        source = program.read_text(encoding="ascii")
        name = program.relative_to(args.corpus_dir).with_suffix("").as_posix()
        if index:
            bh, machine, prompt = _reference_boot(
                banks, source, args.boot_instructions)
            if not prompt:
                report = _boot_finding(machine, args.findings_dir,
                                       args.boot_instructions)
                print(f"BLOCKED: reference BASIC prompt not reached for "
                      f"{program.name}; remaining corpus not compared.",
                      file=sys.stderr)
                print(report, file=sys.stderr)
                return 0
        self_result = _run_self(program, args.instructions)
        reference_output, capture_stage = _run_reference_program(
            bh, machine, source, args.key_slices)
        if reference_output is None:
            report = _program_finding(
                machine, bh, name, args.findings_dir, capture_stage)
            print(f"BLOCKED: reference output capture stopped in "
                  f"{capture_stage} for {program.name}; "
                  "remaining corpus not compared.", file=sys.stderr)
            print(report, file=sys.stderr)
            return 0
        safe_name = name.replace("/", "__")
        self_output, self_capture = extract_self_output(self_result.stdout)
        (run_dir / f"{safe_name}.self.stdout").write_bytes(self_output)
        (run_dir / f"{safe_name}.self.stderr").write_bytes(self_result.stderr)
        (run_dir / f"{safe_name}.reference.stdout").write_bytes(reference_output)
        if self_capture == "missing-markers":
            (run_dir / f"{safe_name}.self.harness.stdout").write_bytes(
                self_result.stdout)
            with (run_dir / "summary.txt").open("a", encoding="utf-8") as f:
                f.write(f"SELF-CAPTURE-ERROR {name} "
                        f"self_exit={self_result.returncode}\n")
            print(f"SELF-CAPTURE-ERROR: {name}; raw harness output saved")
            continue
        equal, offset = compare_bytes(self_output, reference_output)
        if capture_stage == "partial":
            status = "PARTIAL-MATCH" if equal else "PARTIAL-DISCOVERY"
        elif capture_stage == "runtime-error":
            status = "RUNTIME-ERROR-MATCH" if equal else "DISCOVERY"
        else:
            status = "MATCH" if equal else "DISCOVERY"
        if not equal:
            discoveries += 1
        if self_result.returncode:
            print(f"IN-TREE RUNNER EXIT: {name} "
                  f"status={self_result.returncode}; see saved stderr")
        with (run_dir / "summary.txt").open("a", encoding="utf-8") as f:
            f.write(f"{status} {name} first_difference={offset} "
                    f"self_exit={self_result.returncode} "
                    f"self_capture={self_capture} "
                    f"reference_capture={capture_stage}\n")
        print(f"{status}: {name} (first differing byte: {offset})")
        if not equal:
            sys.stdout.flush()
            print(f"--- self output ({len(self_output)} bytes) ---")
            sys.stdout.flush()
            sys.stdout.buffer.write(self_output)
            if not self_output.endswith(b"\n"):
                sys.stdout.buffer.write(b"\n")
            print(f"--- genuine output ({len(reference_output)} bytes) ---")
            sys.stdout.flush()
            sys.stdout.buffer.write(reference_output)
            if not reference_output.endswith(b"\n"):
                sys.stdout.buffer.write(b"\n")
    print(f"Recorded {len(programs)} programs, {discoveries} discoveries: "
          f"{run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
