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

## Build and test

See STATUS.md for the toolchain setup, the exact build/test
commands, and the current milestone state.
Running the BASIC test suite requires Python 3.11 or newer and
Unicorn. Both the BASIC CPU harness and the ROM/CAS2 bench run in Unicorn;
the case loader uses Python's standard-library TOML parser.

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
