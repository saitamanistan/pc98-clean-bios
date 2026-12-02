# Status — Phase 2 milestone: boot from ROM, LIST + PRINT work

Verified on VM1 (2026-12-02).  The demo flow runs end to end on the
qemu-pc98 fork: FD boot → IPL far-jumps to E800:0002 → the BIOS
trampoline pages this bank in → cold start → **LIST** shows the
resident program → **RUN** prints `HELLO, WORLD` on the text screen.

## What works

- Build pipeline (single command): `make`
  - Produces `basic.bin` (QEMU/real MDL) and `basic_harness.bin`
    (stub MDL), each exactly 32 KiB with byte sum ≡ 0 (mod 256),
    plus linker maps (`basic.map`, `basic_harness.map`) as the
    symbol maps for debugging.
  - Bank head follows the fork's trampoline contract: entries at
    offsets 0 (boot service) / 3 (disk IPL) / 6 (INT 1Eh, a bare
    `iret` in this milestone), `PC98BAS1` signature at 0x40.
- Interpreter core (C, `src/core.c`): PRINT (string literals,
  integer expressions with + - * / and parentheses, variables,
  `;` and `,` zone-14 separators), LET / bare assignment, END,
  REM, `:` multi-statement lines.  LIST (`core_list`) detokenizes
  the resident program through the same output path.
  Anything else prints `?SN` and halts — honest scope, no hangs.
- Cold start (assembly, `src/entry.S`): segment-0 `[0500]` flag,
  DS=SS=ES=0060, SP=F000, IVT[1Eh]=E800:000A, work-area zeroing,
  program segment from `[0500]` bit 0x40 (1000/1600), rodata copy
  ROM→RAM, then LIST + RUN of the resident tokenized program.
- Harness (spec layer 0): `make test`
  - Unicorn 16-bit, stubbed MDL output capture, data-driven cases
    (`tests/cases.json`) authored as BASIC text and tokenized by
    `tools/tokenize.py`.  **35/35 checks pass in well under a
    second.**  `--break LABEL` stops at a symbol and dumps
    registers (tools/harness.py).  `--list-image FILE` lists an
    existing tokenized image (used for specimen verification).
- QEMU integration (spec layer 2): `./tools/qemu_check.sh`
  - Installs `basic.bin` as `pc98basic.bin` in a scratch ROM dir,
    builds a synthetic D88 test FD whose IPL embeds the tokenized
    hello program, boots headless (QMP), and checks the text
    screen.  **PASS**: screen shows the LIST output lines and
    `HELLO, WORLD`.

## Encoding layer — genuine token format (2026-12-02)

The tokenizer, LIST and the expression evaluator now use the
token-stream encodings measured from genuine tokenized specimens
(spec §9), replacing the Phase 1/2 working model:

- Space runs stored as count bytes 01h–08h; TAB as 09h.
- Names as first char + count byte + remaining chars [A-Z0-9.]
  + optional type suffix; labels share the form after `*`.
- Integers as 10h+v (0–10), 0Fh+byte, 1Ch+u16, 0Ch+u16 (&H);
  line references as 0Eh+u16 (also inside ON GOTO/GOSUB lists).
- Functions as FFh + (value+80h); FFh followed by a byte outside
  80h–CFh is REM with a raw tail.  DATA tails are raw but end
  where an apostrophe comment (00h + stored `'`) begins.
- Float literals as 1Dh + MBF single / 1Fh + MBF double; LIST
  prints them with an integer-only formatter (7/15 significant
  digits), byte-identical to the reference detokenizer.
- Strings are raw to the closing quote, except that quote and
  00h bytes inside an ESC K … ESC H span are graphic content.
- DISK-BASIC file form: a lone 1Ah byte ends the program
  (recognised when the would-be line number is 0).

Verification: the reference detokenizer walks a 69-program
corpus plus two ROM-boot specimens — 12,010 lines with exactly
one unexplained byte, inside a zero-padded damaged tail line.
The ROM's LIST agrees with the detokenizer line for line on
71 of the 72 files (the damaged line is the exception).  The
harness gained 16 encoding cases (35/35 checks in total).
Build fix in passing: `bank.ld` now includes `.rodata.*` in
the copied data region — string literals previously landed
outside it and read back as zeros.

## Toolchain (kaz's decision: hybrid, GNU throughout)

- C core: **gcc-ia16** — `ia16-elf-gcc` 6.3.0 from TK Chia's
  Launchpad PPA (build-ia16) resolute .debs, extracted user-level
  at `~/tools/ia16/` (no sudo).  Needs
  `LD_LIBRARY_PATH=~/tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib`
  (the Makefile sets it; `~/tools/ia16/env.sh` for interactive use).
  Verified first with a freestanding hello-world flat binary at a
  controlled address (0x7C00) before any project code depended on it.
- Assembly + linking: GNU as/ld (binutils-ia16-elf 2.39) for the
  machine layer; linker script `bank.ld`.
- Harness: Python + Unicorn 2.1.4 in `~/tools/venv-basic`
  (`uv pip install unicorn`).  `make test` uses that interpreter.

## Size accounting (32 KiB bank)

- Whole image: **5,013 bytes** of code+data (rest is padding).
- Reverse tables for LIST (`src/kwtab.c`, generated): keyword
  table **765 bytes** (127 main-token entries) plus function
  table **433 bytes** (70 entries), in packed
  `[token][len][name]` form.  (The genuine ROM's own table is
  1,223 bytes for 200 entries; this is the price of LIST, as
  anticipated in the spec.)

## Deliberate limits of this milestone

- No GOTO / FOR / IF yet (next milestone).  Their tokens already
  round-trip through the tokenizer and LIST (see the `list_for` /
  `list_if_goto` harness cases, which are LIST-only).
- Integers only; no floating point.  Numbers print without the
  genuine format's surrounding spaces (documented v1 choice).
- The INT C6h resident-system protocol (registration tables, the
  four-step handover, runtime services) is NOT implemented: the
  cold start detects a resident tokenized program in the program
  area and runs it directly, which is this milestone's contract.
  Genuine-title compatibility needs that protocol (spec §9).
- INT 1Eh services: none (bare `iret`); the bank stays paged in
  the F800 window afterwards — same caveat class as the fork's
  own stub, to be revisited with the INT C6h work.
- Floating-point literals are decoded by LIST but not
  evaluated by RUN (the evaluator is integers only).

## Next milestone: GOTO / FOR / IF

Needs, in the core: statement dispatch for GOTO (0xA3) / GOSUB /
RETURN, FOR (0x9E) / NEXT (0xB7) with a loop stack in the work
area, IF (0xA8) / THEN (0xD6) with comparison operators in the
expression evaluator, and line lookup by walking the link chain.
Test cases are already named in the spec (§6.6); the harness
fixtures for FOR/IF listings exist and pass as LIST cases.
