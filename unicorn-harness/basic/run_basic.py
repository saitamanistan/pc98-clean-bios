#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a numbered .bas source file in the Unicorn BASIC harness."""
import argparse
from pathlib import Path
import re
import struct
import sys

HARNESS_BASIC_DIR = Path(__file__).resolve().parent
BASIC_TOOLS_DIR = HARNESS_BASIC_DIR.parents[1] / "bios" / "basic" / "tools"
sys.path.insert(0, str(HARNESS_BASIC_DIR))
sys.path.insert(0, str(BASIC_TOOLS_DIR))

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


_COUNT_SUFFIXES = {
    "k": 1_000,
    "m": 1_000_000,
    "g": 1_000_000_000,
}


def _parse_count(value: str) -> int:
    """Parse an integer count with optional K/M/G (case-insensitive) suffix."""
    s = value.strip()
    if not s:
        raise argparse.ArgumentTypeError(f"invalid count: {value!r}")
    mult = _COUNT_SUFFIXES.get(s[-1].lower())
    if mult is not None:
        num_str = s[:-1]
        if not num_str:
            raise argparse.ArgumentTypeError(f"invalid count: {value!r}")
    else:
        mult = 1
        num_str = s
    try:
        return int(num_str) * mult
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid count: {value!r}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Run a numbered BASIC source file in the Unicorn PC-98 BASIC "
            "harness.\n\n"
            "This is a batch runner: provide all input before execution. It "
            "does not emulate the live PC-98 keyboard wait or line editor. "
            "Standard input is routed automatically when the program reads "
            "from only one channel."
        ),
        epilog=(
            "Examples:\n"
            "  printf '100\\n' | run_basic.py basic/examples/serial_echo.bas\n"
            "  run_basic.py --serial-input modem.txt program.bas < keyboard.txt\n"
            "  run_basic.py --serial-output sent.bin program.bas\n"
            "  run_basic.py --screenshot screen.png program.bas\n\n"
            "A program that reads both keyboard and COM1 needs separate "
            "streams. Use --serial-input FILE to keep stdin on the keyboard, "
            "or --serial-input - to send stdin to COM1 only."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("program", type=Path, help="numbered .bas source file")
    parser.add_argument(
        "--rom-dir", type=Path, default=Path(harness.ROOT), metavar="DIR",
        help="directory containing basic_harness.bin and basic_harness.map. "
             "The helper bank may be basic_gfx_ext.bin, QEMU pc98bank6.bin, "
             "or be extracted from pc98bios.bin / NP21 bios.rom. Standard "
             "pc98basic.bin / basic.rom images are not harness executables. "
             "(default: %(default)s)",
    )
    parser.add_argument(
        "--instructions", type=_parse_count, default=4_000_000,
        help="maximum emulated instructions; 0 means unlimited until END/halt; accepts K, M, G suffixes (default: %(default)s)",
    )
    parser.add_argument(
        "--serial-output", type=Path,
        help="write captured COM1 output to FILE (default: disabled)",
    )
    parser.add_argument(
        "--serial-input", metavar="FILE",
        help="supply COM1 input bytes from FILE; '-' routes stdin to COM1 "
             "only. By default, stdin is routed to the sole input channel "
             "used by the program; programs using both channels must set "
             "this option (default: auto-detect)",
    )
    parser.add_argument(
        "--screenshot", metavar="PNG",
        help="save the post-run display as a PNG and exit (default: disabled)",
    )
    parser.add_argument(
        "--screenshot-view", choices=("screen", "graphics"),
        default="screen",
        help="screen composites text over graphics; graphics saves only the "
             "graphics planes (default: %(default)s)",
    )
    parser.add_argument(
        "--font", type=Path,
        help="PC-98 CG font image for text rendering; auto-detected in "
             "--rom-dir or dist/font (required for screen composite)",
    )
    parser.add_argument(
        "--headless", action=argparse.BooleanOptionalAction, default=True,
        help="run without opening a window (default: %(default)s)",
    )
    args = parser.parse_args(argv)

    if args.instructions < 0:
        parser.error("--instructions must be non-negative")

    try:
        bank_path, map_path, gfx_ext_image, cold_image = _resolve_rom_files(args.rom_dir)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        if args.rom_dir.resolve() == Path(harness.ROOT).resolve():
            print("build the harness with: make -C basic "
                  "basic_harness.bin basic_gfx_ext.bin", file=sys.stderr)
        return 2

    try:
        # Listings are byte streams (a kanji listing carries
        # ESC K + JIS X 0208 + ESC H spans); read them as
        # latin-1 so every byte survives, matching the
        # tokenizer's convention.
        source = args.program.read_bytes().decode("latin-1")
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
        elif not keyboard_input and not serial_input:
            input_text, serial_bytes = "", None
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
    live_state = {"closed": False}
    execute = None
    if not args.headless:
        execute = _make_live_executor(
            args.screenshot_view, args.font, args.rom_dir, live_state,
        )
    streamed_pos = [0]

    def _streaming_execute(uc, start, end, count):
        from unicorn import UC_HOOK_MEM_WRITE
        def _on_out(uc, access, address, size, value, _):
            if value > streamed_pos[0]:
                chunk = uc.mem_read(harness.OUT_BUF + streamed_pos[0], value - streamed_pos[0])
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
                streamed_pos[0] = value
            elif value < streamed_pos[0]:
                streamed_pos[0] = value
        uc.hook_add(
            UC_HOOK_MEM_WRITE, _on_out,
            begin=harness.OUT_LEN, end=harness.OUT_LEN + 1,
        )
        if execute is not None:
            execute(uc, start, end, count)
        else:
            uc.emu_start(start, end, count=count)

    try:
        output, state, serial, *vram_capture = harness.run_case(
            bank, syms, image, entry, count=args.instructions, keys=input_text,
            serial_input=serial_bytes, gfx_ext_image=gfx_ext_image,
            capture_vram=bool(args.screenshot or not args.headless),
            execute=_streaming_execute, cold_image=cold_image,
        )
    except KeyboardInterrupt:
        return 130
    if len(output) > streamed_pos[0]:
        sys.stdout.buffer.write(output[streamed_pos[0]:])
        sys.stdout.buffer.flush()

    if args.serial_output:
        try:
            args.serial_output.write_bytes(serial)
        except OSError as exc:
            print(f"cannot write serial output {args.serial_output}: {exc}",
                  file=sys.stderr)
            return 2
    if args.screenshot or (not args.headless and not live_state["closed"]):
        try:
            _save_screenshot(args.screenshot, args.screenshot_view,
                             vram_capture[0], vram_capture[1], args.font,
                             args.rom_dir, output, headless=args.headless)
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"cannot save screenshot: {exc}", file=sys.stderr)
            return 2
    if args.instructions > 0 and not state.get("halted", True):
        print(
            f"execution stopped at --instructions limit ({args.instructions}) "
            "before reaching END/halt",
            file=sys.stderr,
        )
        return 1
    return 0


def _load_renderer_deps(view, font_path, rom_dir):
    """Load pc98_basic renderer module and optional CG font."""
    import importlib.util

    tool_dir = Path(__file__).resolve().parents[2] / "tools" / "pc98-basic"
    spec = importlib.util.spec_from_file_location(
        "pc98_basic", tool_dir / "pc98_basic.py")
    pc98_basic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc98_basic)

    if font_path is None:
        candidates = (rom_dir / "pc98font.bin", rom_dir / "font.rom",
                      Path(harness._REPO_ROOT) / "dist" / "font" / "pc98font.bin")
        font_path = next((candidate for candidate in candidates
                          if candidate.is_file()), None)
    font = None
    if font_path is not None:
        font = pc98_basic.Font(Path(font_path).read_bytes())
    if view == "screen" and font is None:
        raise ValueError("screen composite needs --font or pc98font.bin/font.rom "
                         "in --rom-dir (or dist/font/pc98font.bin)")
    return pc98_basic, font


def _render_vram_surface(pygame, pc98_basic, font, view, snapshot,
                         screen_mode, text_output):
    """Render captured PC-98 VRAM and text output onto a pygame Surface."""
    graphics_renderer = pc98_basic.Renderer(pygame, font)
    text_region = _text_region_from_output(text_output)

    class CapturedMachine:
        def text_region(self):
            return text_region

        def plane(self, index):
            offset = (0x8000, 0x10000, 0x18000)[index]
            return snapshot[offset:offset + 0x8000]

    machine = CapturedMachine()
    graphics_view = "gfx200c" if screen_mode < 2 else "gfx400c"
    surface = graphics_renderer.render_gfx(
        machine, graphics_view, 0).copy()
    if view == "screen":
        text_renderer = pc98_basic.Renderer(pygame, font)
        text_surface = text_renderer.render_text(
            machine.text_region()).copy()
        text_surface.set_colorkey((0, 0, 0))
        surface.blit(text_surface, (0, 0))
    return surface


def _make_live_executor(view, font_path, rom_dir, live_state):
    """Return a harness execute() callback that updates an SDL window live."""
    import os
    from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_IP

    pc98_basic, font = _load_renderer_deps(view, font_path, rom_dir)
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    def execute(uc, start, end, total_count):
        pygame.init()
        window = pygame.display.set_mode((640, 400))
        pygame.display.set_caption("n86basic")
        chunk = 200_000
        pc = start
        remaining = total_count
        try:
            while remaining > 0:
                step = min(chunk, remaining)
                uc.emu_start(pc, end, count=step)
                remaining -= step
                cs = uc.reg_read(UC_X86_REG_CS)
                ip = uc.reg_read(UC_X86_REG_IP)
                pc = (cs << 4) + ip

                n = struct.unpack("<H", uc.mem_read(harness.OUT_LEN, 2))[0]
                text_out = uc.mem_read(harness.OUT_BUF, n)
                snapshot = uc.mem_read(0xA0000, 0x20000)
                screen_mode = uc.mem_read(0x30002, 1)[0]
                surface = _render_vram_surface(
                    pygame, pc98_basic, font, view, snapshot,
                    screen_mode, text_out,
                )
                window.blit(surface, (0, 0))
                pygame.display.flip()

                for event in pygame.event.get():
                    if event.type == pygame.QUIT or (
                        event.type == pygame.KEYDOWN
                        and event.key == pygame.K_ESCAPE
                    ):
                        live_state["closed"] = True
                        return
                if pc == end:
                    return
        finally:
            if live_state["closed"]:
                pygame.quit()

    return execute


def _save_screenshot(path, view, snapshot, screen_mode, font_path, rom_dir,
                     text_output, *, headless=True):
    """Render captured PC-98 VRAM with the existing SDL renderer."""
    import os

    pc98_basic, font = _load_renderer_deps(view, font_path, rom_dir)

    if headless:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    try:
        import pygame
    except ModuleNotFoundError as exc:
        if exc.name == "pygame":
            raise RuntimeError("SDL screenshot support needs pygame; run "
                               "'uv sync' to install project dependencies")
        raise
    pygame.init()
    try:
        pygame.display.set_mode((1, 1) if headless else (640, 400))
        surface = _render_vram_surface(
            pygame, pc98_basic, font, view, snapshot,
            screen_mode, text_output,
        )
        if path is not None:
            pygame.image.save(surface, str(path))
        if not headless:
            window = pygame.display.set_mode(surface.get_size())
            pygame.display.set_caption("n86basic")
            window.blit(surface, (0, 0))
            pygame.display.flip()
            running = True
            while running:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif (event.type == pygame.KEYDOWN
                          and event.key == pygame.K_ESCAPE):
                        running = False
                pygame.time.wait(16)
    finally:
        pygame.quit()


def _text_region_from_output(output):
    """Place captured BASIC console bytes in the SDL renderer's text layout.

    ESC K ... ESC H spans carry JIS X 0208 byte pairs: each
    pair becomes a text-RAM kanji code word
    (ten << 8 | (ku - 20h)) in the first cell, with the same
    word in the paired right-half cell; JIS rows 29h-2Bh are
    half-width and take one cell."""
    region = bytearray(0x4000)
    for cell in range(80 * 25):
        region[cell * 2] = 0x20
        region[0x2000 + cell * 2] = 0xE1
    row = col = 0
    i = 0
    span = False
    while i < len(output):
        byte = output[i]
        if span:
            if byte == 0x1B and i + 1 < len(output) \
                    and output[i + 1] == 0x48:      # ESC H: span ends
                span = False
                i += 2
                continue
            if byte == 0x1B:
                # Any other escape ends the span; reprocess it
                # as a single-byte-stream byte.
                span = False
                continue
            if i + 1 >= len(output):
                break
            ku, ten = byte, output[i + 1]
            i += 2
            word = (ten << 8) | (ku - 0x20)
            width = 1 if 0x29 <= ku <= 0x2B else 2
            if col + width > 80:
                row = min(row + 1, 24)
                col = 0
            cell = row * 80 + col
            region[cell * 2] = word & 0xFF
            region[cell * 2 + 1] = (word >> 8) & 0xFF
            if width == 2:
                region[(cell + 1) * 2] = word & 0xFF
                region[(cell + 1) * 2 + 1] = (word >> 8) & 0xFF
            col += width
            continue
        if byte == 0x1B and i + 1 < len(output) \
                and output[i + 1] == 0x4B:          # ESC K: span starts
            span = True
            i += 2
            continue
        if byte == 0x0D:
            col = 0
        elif byte == 0x0A:
            row = min(row + 1, 24)
            col = 0
        elif byte == 0x08:
            col = max(0, col - 1)
        elif byte == 0x09:
            col = min(79, (col + 8) & ~7)
        else:
            if col >= 80:
                row = min(row + 1, 24)
                col = 0
            cell = row * 80 + col
            region[cell * 2] = byte if 0x20 <= byte <= 0x7E else 0x20
            col += 1
        i += 1
    return bytes(region)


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
            if bios_rom is None and rom_dir == Path(harness.ROOT):
                fallback = Path(harness._REPO_ROOT) / "dist" / "banks" / "pc98bios.bin"
                if fallback.is_file():
                    bios_rom = fallback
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
    cold = find(("basic_cold.bin",))
    bank7 = find(("pc98bank7.bin",))
    if cold:
        cold_image = cold.read_bytes()
    elif bank7:
        cold_image = bank7.read_bytes()[0x4000:0x7ff0]
    else:
        bios_rom = find(("pc98bios.bin", "bios.rom"))
        bios_image = bios_rom.read_bytes() if bios_rom else b""
        cold_image = bios_image[0x14000:0x17ff0] if len(bios_image) == 0x18000 else None
    if cold_image is not None and not 0 < len(cold_image) <= 0x3ff0:
        raise ValueError(f"{rom_dir}: invalid BASIC cold ROM size ({len(cold_image)})")
    return harness_bank, symbol_map, extension_image, cold_image


if __name__ == "__main__":
    raise SystemExit(main())
