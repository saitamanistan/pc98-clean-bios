# Status — boot from ROM; PRINT/LIST plus GOTO/FOR/IF control flow

Verified on VM1 (2026-12-02).  The demo flow runs end to end on the
qemu-pc98 fork: FD boot → IPL far-jumps to E800:0002 → the BIOS
trampoline pages this bank in → cold start → **LIST** shows the
resident program → **RUN** prints `HELLO, WORLD` on the text screen.
The control-flow milestone (GOTO / FOR / NEXT / IF) is implemented
on top of that; see the dedicated section below.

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
  REM, `:` multi-statement lines, and the control-flow statements
  GOTO / FOR / NEXT / IF / THEN (next section).  LIST (`core_list`)
  detokenizes the resident program through the same output path.
  Anything else prints `?SN` and halts — honest scope, no hangs.
- Cold start (assembly, `src/entry.S`): segment-0 `[0500]` flag,
  DS=SS=ES=0060, SP=F000, IVT[1Eh]=E800:000A, work-area zeroing,
  program segment from `[0500]` bit 0x40 (1000/1600), rodata copy
  ROM→RAM, then LIST + RUN of the resident tokenized program.
- Harness (spec layer 0): `make test`
  - Unicorn 16-bit, stubbed MDL output capture, data-driven cases
    (`tests/cases.json`) authored as BASIC text and tokenized by
    `tools/tokenize.py`.  **55/55 checks pass in well under a
    second.**  `--break LABEL` stops at a symbol and dumps
    registers (tools/harness.py).  `--list-image FILE` lists an
    existing tokenized image (used for specimen verification).
- QEMU integration (spec layer 2): `./tools/qemu_check.sh`
  - Installs `basic.bin` as `pc98basic.bin` in a scratch ROM dir,
    builds synthetic D88 test FDs whose IPL embeds a tokenized
    program, boots headless (QMP), and checks the text screen.
    **PASS** for both boots: the hello program (LIST output lines
    and `HELLO, WORLD`) and a control-flow program (FOR loop
    printing `LOOP1..3`, a GOTO skipping a PRINT, then `DONE`;
    whole-line matching keeps the LIST text from false-matching).
    `tools/mkfd.py` takes the program source from `MKFD_SRC` when
    set, defaulting to the hello program.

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

- Whole image: **6,434 bytes** of code+data (rest is padding).
  The control-flow milestone added ~1.4 KiB over the encoding
  milestone's 5,013.
- Reverse tables for LIST (`src/kwtab.c`, generated): keyword
  table **765 bytes** (127 main-token entries) plus function
  table **433 bytes** (70 entries), in packed
  `[token][len][name]` form.  (The genuine ROM's own table is
  1,223 bytes for 200 entries; this is the price of LIST, as
  anticipated in the spec.)

## Control-flow milestone: GOTO / FOR / NEXT / IF (2026-12-02)

Semantics pinned down where the spec left them open:

- GOTO resolves its target by walking the line-link chain from
  the program start.  An undefined target prints `?UL` and halts
  (the `?SN` two-letter style, extended).
- FOR/NEXT: the limit test lives in NEXT, so the body always runs
  at least once.  STEP defaults to 1; negative STEP works.  STEP 0
  takes the step >= 0 branch, i.e. the loop repeats until the body
  itself moves the variable past the limit or control leaves via
  GOTO/IF — the genuine family's behaviour, pinned by a harness
  case that breaks out by modifying the loop variable.  Loop
  state is a fixed stack of 10 frames in the work area; overflow
  prints `?OM` and halts.  Re-entering FOR for a variable that
  already has a frame cancels that frame and any nested inside
  it.  NEXT with a name searches the stack from the top for that
  variable (popping frames nested inside the match); NEXT without
  a name uses the top frame; no match prints `?NF` and halts.
  After a loop finishes, the variable holds the first value past
  the limit.
- IF: the condition is `expr [relop expr]` with relops =, <, >,
  <=, >=, <> (paired operator tokens, either order); a bare
  expression is true when nonzero.  THEN is followed by a line
  number (jump) or by statements executed in place; a false
  condition skips to the end of the line.  Comparisons exist only
  in IF conditions in this milestone (not in general expressions).
- ELSE is not executed: an ELSE token reached after a THEN branch
  skips the rest of the line (correct for the true path), and a
  false IF skips the whole rest of the line including any ELSE
  part.  ELSE-branch execution is deferred (spec §9.2-5).
- Tokenizer fix in passing: line-reference mode after GOTO /
  THEN / etc. now ends at the next non-number token (a keyword,
  function, name or operator clears it), so `THEN B=1` tokenizes
  the 1 as an integer literal instead of a line reference.
  `ON ... GOTO 100,200` lists are unaffected.

Harness: 20 new checks (the two existing LIST-only FOR/IF cases
gained RUN expectations, plus 18 new cases: forward/backward
GOTO, counted / stepped / negative-step / nested FOR, NEXT with
and without a name, STEP 0 breakout, IF true/false with THEN
line and THEN statements, all six comparisons, `?UL` / `?NF`
error cases, a multiplication-table fragment and a FizzBuzz-lite
combining FOR + IF + GOTO + NEXT).  **55/55.**

## Deliberate limits of this milestone

- No GOSUB / RETURN yet (next candidates).  Their tokens already
  round-trip through the tokenizer and LIST.
- ELSE-branch execution deferred (see above); `NEXT I,J` var
  lists are not supported (single name or none).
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

## Next candidates (not started)

GOSUB / RETURN on the same control-flow machinery (a return
stack alongside the FOR stack), ELSE-branch execution, and
DATA / READ.  Order and pace are kaz's call; this is a long-term
project worked in small milestones.
