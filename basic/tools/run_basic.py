#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a numbered .bas source file in the Unicorn BASIC harness."""
import argparse
from pathlib import Path
import re
import sys

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))

try:
    from tokenize import tokenize
    import harness
except ModuleNotFoundError as exc:
    if exc.name == "unicorn":
        print("run_basic.py requires Python 3.11+ with project dependencies; "
              "run 'uv sync' and use '.venv/bin/python'",
              file=sys.stderr)
        raise SystemExit(2)
    raise


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run a numbered BASIC source file with the Unicorn CPU harness."
    )
    parser.add_argument("program", type=Path, help="numbered .bas source file")
    parser.add_argument(
        "--rom-dir", type=Path, default=Path(harness.ROOT), metavar="DIR",
        help="directory containing the BASIC harness ROM and map; accepts "
             "QEMU/NP21 bank names (default: basic/)",
    )
    parser.add_argument(
        "--instructions", type=int, default=4_000_000,
        help="maximum emulated instructions (default: 4000000)",
    )
    parser.add_argument(
        "--serial-output", type=Path,
        help="write captured COM1 output to this file",
    )
    parser.add_argument(
        "--serial-input", metavar="FILE",
        help="supply COM1 input bytes from FILE, or '-' for standard input",
    )
    args = parser.parse_args(argv)

    if args.instructions <= 0:
        parser.error("--instructions must be positive")

    try:
        bank_path, map_path, gfx_ext_image = _resolve_rom_files(args.rom_dir)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        if args.rom_dir.resolve() == Path(harness.ROOT).resolve():
            print("build the harness with: make -C basic "
                  "basic_harness.bin basic_gfx_ext.bin", file=sys.stderr)
        return 2

    try:
        source = args.program.read_text(encoding="ascii")
    except (OSError, UnicodeError) as exc:
        print(f"cannot read {args.program}: {exc}", file=sys.stderr)
        return 2

    try:
        image = tokenize(source)
    except (ValueError, IndexError) as exc:
        print(f"cannot tokenize {args.program}: {exc}", file=sys.stderr)
        return 2

    keyboard_input, serial_input = _input_channels(source)
    if args.serial_input is None and keyboard_input and serial_input:
        print("program reads both keyboard and COM1; use "
              "--serial-input FILE for separate streams, or "
              "--serial-input - to route stdin to COM1 only",
              file=sys.stderr)
        return 2

    try:
        if args.serial_input == "-":
            input_text, serial_bytes = "", sys.stdin.buffer.read()
        elif args.serial_input:
            input_text = (_keyboard_text(sys.stdin.buffer.read())
                          if keyboard_input else "")
            serial_bytes = Path(args.serial_input).read_bytes()
        else:
            stdin_bytes = sys.stdin.buffer.read()
            if serial_input:
                input_text, serial_bytes = "", stdin_bytes
            else:
                input_text, serial_bytes = _keyboard_text(stdin_bytes), None
    except (OSError, UnicodeError) as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 2

    bank = bank_path.read_bytes()
    syms = harness.symbols(map_path)
    if "harness_run" not in syms:
        print(f"{map_path}: does not describe a BASIC harness image "
              "(missing harness_run)", file=sys.stderr)
        return 2
    entry = syms["harness_run"]
    output, _, serial = harness.run_case(
        bank, syms, image, entry, count=args.instructions, keys=input_text,
        serial_input=serial_bytes, gfx_ext_image=gfx_ext_image
    )
    sys.stdout.buffer.write(output)
    sys.stdout.buffer.flush()

    if args.serial_output:
        try:
            args.serial_output.write_bytes(serial)
        except OSError as exc:
            print(f"cannot write serial output {args.serial_output}: {exc}",
                  file=sys.stderr)
            return 2
    return 0


def _keyboard_text(stdin_bytes):
    text = stdin_bytes.decode("ascii")
    # BASIC INPUT ends a response on CR or LF. Collapse host CRLF to one
    # terminator, then use CR as the emulated keyboard line ending.
    return text.replace("\r\n", "\n").replace("\n", "\r")


def _input_channels(source):
    """Return whether source reads from keyboard and/or COM1.

    Strip quoted text and BASIC comments before matching so prompts and REM
    text cannot select an input path accidentally.
    """
    code_lines = []
    for line in source.splitlines():
        clean = re.sub(r'"(?:[^"]|"")*"', '""', line)
        clean = clean.split("'", 1)[0]
        clean = re.sub(r"\bREM\b.*$", "", clean, flags=re.IGNORECASE)
        code_lines.append(clean)
    code = "\n".join(code_lines)
    keyboard = serial = False
    for match in re.finditer(r"\bINPUT\b", code, re.IGNORECASE):
        pos = match.end()
        if pos < len(code) and code[pos] == '$':
            continue
        while pos < len(code) and code[pos].isspace():
            pos += 1
        if pos < len(code) and code[pos] == '#':
            serial = True
        else:
            keyboard = True
    for match in re.finditer(r"\bINPUT\$\s*\(", code, re.IGNORECASE):
        pos = match.end()
        depth = 1
        serial_function = False
        while pos < len(code) and depth:
            char = code[pos]
            if char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
            elif char == ',' and depth == 1:
                next_pos = pos + 1
                while next_pos < len(code) and code[next_pos].isspace():
                    next_pos += 1
                if next_pos < len(code) and code[next_pos] == '#':
                    serial_function = True
                    break
            pos += 1
        if serial_function:
            serial = True
        else:
            keyboard = True
    return keyboard, serial


def _resolve_rom_files(rom_dir):
    """Find the harness bank, helper bank, and map in a ROM directory.

    The execution bank is harness-specific. The helper bank can be the raw
    BASIC extension, QEMU's bank 6, or bank 6 embedded in a QEMU/NP21 BIOS ROM.
    """
    if not rom_dir.is_dir():
        raise ValueError(f"ROM directory does not exist: {rom_dir}")
    files = {path.name.lower(): path for path in rom_dir.iterdir()
             if path.is_file()}

    def find(names):
        return next((files[name.lower()] for name in names
                     if name.lower() in files), None)

    harness_bank = find(("basic_harness.bin", "pc98basic_harness.bin"))
    symbol_map = find(("basic_harness.map", "pc98basic_harness.map"))
    if harness_bank is None:
        regular_basic = find(("pc98basic.bin", "basic.rom"))
        detail = (f"found standard BASIC ROM {regular_basic.name}, but this "
                  "Unicorn runner requires basic_harness.bin" if regular_basic
                  else "missing basic_harness.bin")
        raise ValueError(f"{rom_dir}: {detail}")
    if symbol_map is None:
        raise ValueError(f"{rom_dir}: missing basic_harness.map")

    extension = find(("basic_gfx_ext.bin",))
    if extension:
        extension_image = extension.read_bytes()
    else:
        bank6 = find(("pc98bank6.bin",))
        if bank6:
            extension_image = bank6.read_bytes()
        else:
            bios_rom = find(("pc98bios.bin", "bios.rom"))
            if bios_rom is None:
                raise ValueError(
                    f"{rom_dir}: missing BASIC helper ROM "
                    "(basic_gfx_ext.bin, pc98bank6.bin, pc98bios.bin, or bios.rom)"
                )
            bios_image = bios_rom.read_bytes()
            bank_start, bank_end = 0x8000, 0x10000
            if len(bios_image) < bank_end:
                raise ValueError(
                    f"{bios_rom}: expected a 96 KiB QEMU/NP21 BIOS image "
                    "containing bank 6"
                )
            extension_image = bios_image[bank_start:bank_end]
    return harness_bank, symbol_map, extension_image


if __name__ == "__main__":
    raise SystemExit(main())
