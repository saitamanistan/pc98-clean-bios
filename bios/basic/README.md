# pc98-basic-rom

Copyright (C) 2026 Kazuhiko Hotta (@saitamanistan)
SPDX-License-Identifier: GPL-2.0-or-later

A clean-room, minimal BASIC interpreter that runs from a ROM bank
on the PC-98 architecture, developed for the 32 KiB BASIC bank of
the [qemu-pc98 fork](https://github.com/saitamanistan/qemu-pc98).
Graphics, language helpers, and the keyword/function-name tables use a
7,857-byte extension in BIOS bank 6, shipped with the BIOS bank set so the
BASIC bank remains within its 32 KiB limit.

## Goal

Boot through the BASIC handover and run small programs stored in
the tokenized (intermediate-code) format of the PC-9801 ROM BASIC
(N88-BASIC(86)). The current compact subset includes PRINT, GOTO,
GOSUB/RETURN, FOR/NEXT, IF/THEN/ELSE, LET, CLEAR, END, REM, PRINT TAB/POS,
numeric variables, single-real arithmetic, selected numeric functions,
numeric relations and literal-string comparisons — enough
for HELLO WORLD-class programs and for the loader-style programs that bootable software
of the era used (load binary code, POKE parameters, CALL it).

## Method (clean room)

The language and numeric subset contract is in [`../spec/basic/README.md`](../spec/basic/README.md),
with every harness case mapped to its contract in
[`tests/README.md`](tests/README.md). The specification is based on
published manuals and genuine program specimens, never on the original
interpreter's code. Specimens and ROM images are local verification
material and are not committed.

## Status

The interpreter is split into execution, listing, program/cassette, and
tokenization modules. Cold-start policy and the hardware MDL are written in C;
assembly remains for the bank entry, segment setup, IRET gates, and the test
harness segment trampolines. `STATUS.md` records the current implementation
and verification state; the specification defines expected behavior.

## Demo

The [FFT comparison gallery](../../README.md#fft--spectrum-demo-comparison-clean-rom-vs-genuine-rom)
shows the Clean-ROM and Genuine ROM outputs. The [comparison instructions](../../README_BASIC.md#fft-spectrum-comparison)
cover both full screens and graphics alone. The [numeric specification](../../spec/basic/numeric-accuracy.md#log-and-fft-normalization)
records the single-precision LOG approximation used by power and SQR.
At the FFT001 peak, the normalized power is one representable step above
1. That makes `INT((1-D2)*128)` return −1, placing the endpoint at y=199.

![Mexican Hat 3D plot](examples/mexican_hat.png)

Generated from [`examples/mexican_hat.bas`](examples/mexican_hat.bas) using `n86basic`:

```sh
bios/basic/tools/n86basic --instructions 200M --screenshot-view graphics --screenshot bios/basic/examples/mexican_hat.png bios/basic/examples/mexican_hat.bas
```

## Build and test

See STATUS.md for the toolchain setup, the exact build/test
commands, and the current milestone state.
Running the BASIC test suite requires Python 3.11 or newer. Set up the
project-managed environment with `uv sync`; it installs Unicorn, pygame and
NumPy from `pyproject.toml` into the root `.venv`. `requirements.txt` provides
the same runtime dependencies for pip-based environments. The BASIC CPU
harness and ROM/CAS2 bench run in Unicorn; the case loader uses Python's
standard-library TOML parser.

[`tools/test.sh`](tools/test.sh) runs the CPU harness and full-ROM Unicorn
suite. The ROM suite loads each numbered execution case from virtual CAS2
tape, routes PRINT output through COM1, and compares the captured text with
the case expectation.
To include the slower qemu-pc98 boot, graphics, and numeric demo, set
`RUN_QEMU=1`, `QEMU_BIN` to the emulator executable, and `QEMU_ROM_DIR`
to its ROM bundle directory. The build toolchain's `ia16-elf-as`,
`ia16-elf-ld`, and `ia16-elf-objcopy` must be on `PATH` or selected
through `IA16_AS`, `IA16_LD`, and `IA16_OBJCOPY`. QEMU is an external
test runtime; its implementation code is not imported.

## Run a `.bas` file in the Unicorn harness

Build `basic_harness.bin` and `basic_gfx_ext.bin`, then run:

```sh
uv sync
make -C basic basic_harness.bin basic_gfx_ext.bin
printf '100\n' | .venv/bin/python unicorn-harness/basic/run_basic.py basic/examples/sum_squares.bas
```

From a fresh shell, `basic/tools/n86basic` is the friendly entry
point: it selects the project `.venv` itself and delegates to
`run_basic.py`. With `--rom` it runs the same listing on the
genuine N88-BASIC(86) ROM instead (see
`basic/tests/genuine_diff/README.md`), and `--rom --boot-check`
runs the genuine boot check.

### CLEAN-ROM and genuine ROM commands

Run these commands from the repository root in a shell with the project
environment set up. On Windows, use the WSL shell for the Linux `.venv`
and gcc-ia16 toolchain.

**CLEAN-ROM** runs the in-tree BASIC build. To save the graphics VRAM
as a PNG, build the harness and use `--screenshot-view graphics`:

```sh
make -C basic basic_harness.bin basic_gfx_ext.bin
mkdir -p build
.venv/bin/python basic/tools/n86basic basic/examples/graphics_demo.bas \
  --screenshot build/clean-graphics.png --screenshot-view graphics
```

Omit `--screenshot-view graphics` to include the text layer. Replace
the example path with the listing to run.

**Genuine ROM** runs N88-BASIC(86) in Unicorn using locally supplied
`bios.rom` and `itf.rom`. Set `PC98_GENUINE_DIR` to their directory:

```sh
export PC98_GENUINE_DIR=/path/to/local/roms
.venv/bin/python unicorn-harness/diff/run_unicorn_diff.py \
  --genuine-dir "$PC98_GENUINE_DIR" --boot-check
.venv/bin/python basic/tools/n86basic --rom \
  basic/tests/genuine_diff/corpus/structural/st01_for_next.bas
```

The ROM runner reads listings using Python's default text encoding
(usually UTF-8 under WSL) and uses cassette input by default.
`--type-input` selects keyboard injection for diagnosis. For a CP932
listing, such as the local FFT demos, use a UTF-8 copy for the file
reader. Execution of listings containing Japanese characters also
depends on the characters supported by the selected input route.

The genuine-ROM CLI reports output as text. It currently has no
`--screenshot` option or GVRAM-to-PNG command.

The CLEAN-ROM harness also uses `basic_cold.bin` at physical FC000h
for the numeric PRINT USING formatter. The harness make target builds
it automatically. A custom `--rom-dir` can provide this image directly,
in `pc98bank7.bin`, or in a complete 96 KiB BIOS image.

[`tools/README.md`](../tools/README.md) is the user-facing
guide to all the runnable tools, including `n86basic`.

Standard input is routed to the input device used by the program: keyboard
`INPUT` or `INPUT$`, or COM1 `INPUT #` or `INPUT$(n,#1)`. This is batch input:
pipe or redirect all bytes before starting the emulation. The COM1 subset
supports `INPUT #1,A$`, numeric `INPUT #1,A`, and `INPUT$(n,#1)`. If a program
reads both keyboard and COM1, use `--serial-input FILE` for separate streams;
`--serial-input -` routes standard input to COM1 only. For example:

```sh
printf 'hello\r' | .venv/bin/python unicorn-harness/basic/run_basic.py \
  basic/examples/serial_echo.bas
```

Save the post-run display to a PNG with SDL's renderer:

```sh
.venv/bin/python unicorn-harness/basic/run_basic.py basic/examples/graphics_demo.bas \
  --screenshot basic-screen.png
```

The default `--screenshot-view screen` overlays captured BASIC text on the
graphics VRAM. Use `--screenshot-view graphics` to save only the graphics
planes. The renderer selects 640×200 or 640×400 from the BASIC `SCREEN` mode
and expands 200-line output to the 640×400 PNG canvas. Composite screenshots
need the project's PC-98 font image; it is found as `pc98font.bin` or
`font.rom` in `--rom-dir`, or at `build/font/pc98font.bin`. Pass `--font FILE`
to select another image. Graphics-only output does not need a font file.

This runner uses preloaded input and does not emulate the live PC-98 keyboard
wait or its line editor. Use it for batch programs with known input; an empty
keyboard buffer is treated as Return.

The harness captures BASIC screen output on standard output. COM1 transmitted
bytes can be saved separately with `--serial-output FILE`.

`--rom-dir DIR` selects a directory containing `basic_harness.bin` and
`basic_harness.map`. The helper ROM is found by filename: `basic_gfx_ext.bin`,
QEMU's `pc98bank6.bin`, or bank 6 inside QEMU's `pc98bios.bin` / NP21's
`bios.rom`. The standard `pc98basic.bin` / `basic.rom` images are not a
substitute for the harness executable used by this direct-entry runner.
