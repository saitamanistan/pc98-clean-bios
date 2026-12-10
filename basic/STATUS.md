# Status — ROM BASIC interpreter and verification

## Kanji stage (2026-12-05, branch bios/kanji-display-spec)

- Form correction first: the genuine canonical kanji form is
  ESC K + JIS X 0208 (7-bit) + ESC H, NOT Shift_JIS (the
  NP2kai comparison in ~/qemu-pc98-notes/kanji-compare/);
  the interpreter was already correct, the loss was
  bench-side. Fixtures converted SJIS -> JIS; expectations
  unchanged.
- BIOS font access: INT 18h AH=14h (font read) and AH=1Ah
  (gaiji definition) implemented through the CG port window
  (A1h/A3h/A5h/A9h, KCG mode via port 68h), serving the
  project font image; the core harness gained the matching
  CG model. CORE-FONT-READ-ANK, CORE-FONT-READ-KANJI and
  CORE-FONT-GAIJI are active and passing. BIOS bank 5 image
  is now 9,086 bytes.
- BASIC kanji display: the MDL legs assemble ESC K .. ESC H
  spans -- text screen writes the text-RAM kanji word
  (ten << 8 | (ku - 20h)) in both cells (one cell for
  half-width rows 29h-2Bh); the graphics screen plots the
  glyph fetched through the font path (BIOS AH=14h on the
  packaged leg, the font image on the harness leg), ANK 8
  dots / kanji 16 dots advance, in the COLOR graphics
  colour. The bench text extraction interprets the spans.
  kanji_print_text_screen and kanji_print_graphics_screen
  are active on both legs.
- K-functions: KLEN, KMID$, KTYPE, KEXT$ (bench alias of
  KNEXT$, token 4Ah) and KINSTR are implemented; the
  character scanner lives in the extension bank behind the
  fixed gate at F000:7700 (.kanji_ext is 2,195 of its
  2,304-byte slot) because the main bank is full. KNJ$,
  JIS$ and KACNV$ are NOT implemented -- the manual marks
  them DISK mode and the decision is recorded in their
  sheets; AKCNV$ is unimplemented (no pinned case, its
  mapping table is not guessed). Active cases:
  kanji_klen_counts, kanji_kmid_past_end,
  kanji_kext_single_byte_class, kanji_kinstr_absent.
- String READ from DATA is implemented (the DATA item
  scanner is service 1 behind the same F000:7700 gate);
  kanji_data_read_bytes is active. kanji_input_stores_
  bracketed stays deferred: string INPUT is a separate
  backlog item.
- Sizes after the stage: BASIC main bank image ends at
  0x7BDE (31,710 B), the harness image at 0x7D08
  (32,008 B) with its workspace ending at 0xDFD6 -- only
  42 bytes of stack margin remain in the harness link, so
  further core growth must go behind extension-bank gates.
  The extension bank file is 32,659 B.
- Verification: root `make test` exit 0; BASIC suite CPU
  harness 0/231 failed (23 skipped), packaged suite 0/172
  failed (23 skipped). Genuine-diff: 12 match / 18
  mismatch / 3 error against the merged-main baseline of
  11 / 20 / 2 -- net one more match (eval_if_then_else);
  the two adverse movements are genuine-leg capture
  changes (mt03_sort_strings: both legs now produce the
  identical "not reached" output; gd14_on_gosub moved
  mismatch -> error), not in-tree output regressions.

## Genuine BASIC mismatch fixes (2026-12-05)

- Item 1, numeric output formatting: enabled `print_exponent_two_digit`
  and `print_fraction_no_leading_zero`; updated `single_exponent_print`
  and PRINT expectations pinned to genuine output. The main formatter and
  F000:3A00 extension formatter now omit the leading zero below magnitude 1
  and zero-pad one-digit exponents. `STR$` uses the measured fixed/scientific
  examples documented in `spec/basic/functions/str-string.md`; unmeasured
  notation boundaries remain UNVERIFIED. `list_real_literals_exact` remains
  unchanged for finalization with item 7. CPU harness: 224/224 passed
  (20 skipped). Bank payload: BASIC 30,665 ->
  30,678 B (+13), harness 30,654 -> 30,668 B (+14), extension 30,423 ->
  30,423 B. Root `make test` passed (all executed cases matched; environment-
  dependent cases skipped). Genuine-diff: 33 programs, 11 -> 15 match,
  20 -> 16 mismatch, 2 errors; `mt03_factorial` and `st08_print_fmt`
  now match. `ops_arith_lit` still differs in numeric evaluation precision,
  outside this formatting item. `mt01_primes` capture and the two LIST
  verification errors remain the known rig limitations.

## Numeric extension capacity work (2026-12-05)

- Item 1, before: BASIC 32,226 B (542 B free), harness 32,176 B
  (592 B free), extension 31,300 B (1,468 B free). After: BASIC
  32,226 B, harness 32,176 B, extension 28,825 B (3,943 B free).
  The evaluator entry is fixed at F000:6552, immediately after `.rodata`;
  the linker map confirms `mdl_numeric_eval_ext == 0x6552`, with the helper
  section following it.
  All four fixed numeric gates have linker assertions. CPU harness
  212/212 passed (9 DRAW skips); packaged-ROM suite 159/159 passed
  (9 DRAW skips), including Boot/Repl and `repl_basic`.
- Item 2, before: BASIC 32,226 B, harness 32,176 B, extension
  28,825 B. After: BASIC 31,330 B (1,438 B free), harness 31,282 B
  (1,486 B free), extension 30,423 B (2,345 B free). LIST now passes
  MBF bytes through the F000:3A00 formatter gate. The existing LIST
  formatter output was captured before the move and compared with the new
  output for single and double literals: both captures were 80 bytes and
  `cmp` reported no differences. CPU harness 212/212 passed (9 DRAW
  skips); packaged-ROM suite 160/160 passed (9 DRAW skips).
- Item 3 checkpoint after ATN and SIN: BASIC 30,528 B
  (2,240 B free), harness 30,478 B (2,290 B free), extension
  31,314 B (1,454 B free). CPU harness 213/213 passed (9 DRAW
  skips); packaged-ROM suite 160/160 passed (9 DRAW skips). A LOG
  move attempt added one failure in `single_math_function_edges`; that
  initial attempt was reverted while its integer-to-float conversion was
  investigated.
- Item 3 complete: before BASIC 31,330 B, harness 31,282 B, extension
  30,423 B. After BASIC 29,912 B (2,856 B free), harness 29,864 B
  (2,904 B free), extension 30,423 B (2,345 B free). ATN, SIN, LOG, EXP,
  SQR and POW kernels use the asserted F000:02C2 gate; the kernels occupy
  the reserved F000:02C2–0x0AC6 gap without increasing extension image size.
  The same-input cases cover ATN/SIN,
  five LOG inputs, five EXP inputs, and integer/fractional POW and SQR.
  Each function move was followed by the full BASIC test command; final
  CPU harness 216/216 passed (9 DRAW skips), packaged-ROM suite 163/163
  passed (9 DRAW skips), and case-loader tests 2/2 passed.

The numeric evaluator now supports MBF single/double literal decoding,
single-precision `+`, `-`, `*`, `/`, integer `^`, console numeric formatting,
and the tested numeric functions ABS, ATN, CINT, CDBL, COS, CSNG, EXP, FIX,
INT, LOG, SGN, SIN, SQR, TAN, and the RND range/state subset. Numeric relations return −1/0 in expressions;
NOT, AND, OR, XOR, IMP, and EQV use the specified 16-bit bitwise model. Values
are evaluated with 32-bit compiler
`float`, so this is not exact MBF arithmetic and does not establish numerical
equivalence to the target ROM. Double-precision elementary functions are not
implemented; the manual marks them DISK-mode only. `DRAW` is out of ROM
scope: the reference ROM reports `Feature not available in <line>` for it
(measured 2026-12-07; the in-tree interpreter and its `BASIC_ENABLE_DRAW`
build flag were removed — see `spec/basic/statements/draw.md`), and
executing `DRAW` reports `?SN`. Unsuffixed
numeric scalar variables now support SWAP; string-variable SWAP, distinct
numeric suffix types, and type-mismatch handling remain unimplemented because
variables do not retain type data.
RANDOMIZE accepts an explicit seed; its omitted-seed prompt remains
unimplemented, and the RND sequence is not measured against the reference ROM.
No-argument CLEAR resets numeric scalar variables, DEF SEG and the in-tree RND
state; ROM behavior for size arguments and nonnumeric variable storage remains
unverified.
POS(dummy) reports the current output column in the 80-column text path; the
40-column mode and ROM-specific device behavior remain unverified.
TAB is supported as a PRINT control for the fixed 80-column path, including
negative values and width wrap. Fractional arguments and backward movement
remain unverified against the ROM. RUN starts at the first line or at a
requested existing line, clears numeric scalar state, and closes open COM1
before executing the stored program.
String literal comparisons implement all documented relational spellings,
character-code order, string length, and significant blanks. String-valued
variables/functions as comparison operands and string concatenation remain
unimplemented. Latest BASIC checks: 187/187 CPU-harness modes and 147/147
packaged-ROM modes passed. The BASIC bank is 32,758 bytes, the graphics,
language and token-table extension is 10,836 bytes in BIOS bank 6, and the CPU
harness image is 32,650 bytes. The
BASIC and harness banks have valid checksums. QEMU TCG previously passed the
RND, arithmetic, SCREEN/COLOR/LINE/POINT demos using the packaged extension.
The owner reran the QEMU prompt check five times; all eight assertions passed
each time, including `RUN 10` starting at the requested line. The earlier
one-off failure was a transient QMP key-delivery loss; no ROM change was needed.
See `spec/basic/coverage.md`. The
size-saving compiler options include link-time optimization,
`-fno-inline-functions-called-once`, `-fno-ipa-cp`, `-fno-reorder-blocks`,
`-fno-tree-dominator-opts`, and `-fno-tree-vrp`.
Exact MBF
arithmetic, type promotion, negative half-value ties, and overflow recovery
remain unverified.

Verified on VM1 (2026-12-02; REPL 2026-12-03).  The demo flow runs
end to end on the qemu-pc98 fork: FD boot → IPL far-jumps to
E800:0002 → the BIOS trampoline pages this bank in → cold start →
**LIST** shows the resident program → **RUN** prints `HELLO, WORLD`
on the text screen.  The control-flow milestone (GOTO / FOR / NEXT /
IF) is implemented on top of that; see the dedicated section below.
With no resident program, the cold start now lands in an interactive
Ok prompt (line editor, tokenizer, program storage, direct mode)
instead of the historical idle halt; see the REPL section below.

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
  GOTO / FOR / NEXT / IF / THEN (next section) and GOSUB / RETURN
  (see the GOSUB section below).  LIST, program storage/cassette
  loading, and interactive tokenization are separated into
  `src/list.c`, `src/program.c`, and `src/tokenizer.c`.
  Anything else prints `?SN` and halts — honest scope, no hangs.
- Cold start policy (C, `src/entry.c`) with a small assembly entry
  (`src/entry_boot.S`): full parity with the
  measured cold-start contract (see the handover section
  below): entry-kind-dependent `[0500]` bit 0x40 handling,
  RAM-copy bootstrap (the image runs from segment 9000h with the
  BIOS bank paged back in, so BIOS INT 18h stays reachable),
  segment-0060 work-area publication, the INT C6h resident-system
  scan and handover, the files-prompt fallback, then LIST + RUN
  of a resident tokenized program when there is one.
- Harness (spec layer 0): `make test`
  - Unicorn 16-bit, stubbed MDL output capture, data-driven cases
    (`tests/cases/`) authored as BASIC text and tokenized by
    `tools/tokenize.py`. **187/187 CPU-harness modes pass**, including
    cold-start, REPL, CLEAR, POS, TAB, numeric SWAP, built-in functions, and a
    synthetic resident system exercising INT C6h.
    The full-ROM suite passes **147/147** source-backed modes. Cold
    cases stop as soon as their expected output is complete,
    since the no-program path now ends in the REPL, not a halt.
    `--break LABEL`
    stops at a symbol and dumps registers (tools/harness.py).
    `--list-image FILE` lists an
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

## Toolchain (GNU throughout)

- C core: **gcc-ia16** — `ia16-elf-gcc` 6.3.0 from TK Chia's
  Launchpad PPA (build-ia16) resolute .debs, extracted user-level
  in the project-local tool area `.tools/ia16/` at the repository
  root (no sudo; set up by `make setup` via
  `tools/setup-dot-tools.sh`).  Needs
  `LD_LIBRARY_PATH=.tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib`
  (the Makefile sets it; `.tools/ia16/env.sh` for interactive use).
  Verified first with a freestanding hello-world flat binary at a
  controlled address (0x7C00) before any project code depended on it.
- Assembly + linking: GNU as/ld (binutils-ia16-elf 2.39) for the
  machine layer; linker script `bank.ld`.
- Harness: Python 3.11 or newer, managed with `uv sync` from the repository
  root. `pyproject.toml` pins Unicorn 2.1.4, `uv.lock` records the resolution,
  and `make test` uses the root `.venv` by default.

## Size accounting (32 KiB bank)

- Current BASIC image: **32,758 bytes** of code+data, leaving 10 bytes in
  the 32,768-byte bank. The CPU harness image is 31,662 bytes of code+data.
- Graphics, language, and token-name-table extension: **10,836 bytes** in BIOS
  bank 6. The 765-byte keyword table and 433-byte function-name table are
  addressed as far ROM data at fixed offsets in that bank.
- The REPL growth pushed `.text` past the linker script's fixed
  `.rodata` VMA of 0x2000 (a DS-space offset that only worked
  while the code stayed under 8 KiB).  `.rodata` now follows
  `.text` in the flat image and the cold start / harness
  trampolines copy it via the `__rodata_vma` symbol.
- Reverse tables for LIST and the prompt tokenizer (`src/kwtab.c`, generated,
  placed in BIOS bank 6): keyword
  table **765 bytes** (127 main-token entries) plus function
  table **433 bytes** (70 entries), in packed
  `[token][len][name]` form.  (The genuine ROM's own table is
  1,223 bytes for 200 entries.)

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
- At this milestone, ELSE execution was not implemented; the later ELSE
  milestone below supersedes this historical limitation.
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

## Resident-system handover (INT C6h)

This BASIC bank implements the measured boot contract for resident
system images (DISK-BASIC-style loads) using clean-room code in
this repository. Emulator and ROM observations define expected
behavior; no upstream BASIC implementation is incorporated:

- **RAM-copy bootstrap.** The head stubs do the entry-kind
  `[0500]` bit 0x40 operation (boot-service entry clears it,
  disk-IPL entry sets it), copy the image to RAM segment 9000h,
  and continue there with the BIOS bank paged back in (port
  043Dh = 02h).  This is required, not cosmetic: the BIOS INT 18h
  handler lives inside the F800 window and is unreachable while
  this bank is paged in, and BIOS keyboard input requires the BIOS
  bank to be visible. Parked vectors and the `[140C]` cell therefore
  carry segment 9000h.
- **Work-area parity.** DIP-switch cell, `[0451] &= 7Fh`,
  IVT[1Eh] = E800:000A, both zeroed work areas, program/system
  area cells `[1400]`/`[1410]` (1000h/1600h by the 0500h bit),
  the `[1429]` flag derived from the 0500h/0501h switch bits,
  file-buffer cells `[1402]`/`[1404]`/`[140E]`, the top-of-memory
  clamp `[06A2]`, `[06AC]`, the front-end block mirrored to
  `0060:0AB4` (this ROM's own texts), the VRAM probe (`[157E]`),
  the fixed cells (`[1406]`, `[1408]`, `[15AE]`, `[06A4]`,
  `[14AC]`, `[1574]`, `[1576]`, `[153A..1540]`), and the stack
  bookkeeping cells (`[06AA]`/`[06A8]`/`[1582]`/`[1580]`/`[06B2]`)
  with SP taken from `[06AA]`.
- **Registration scan.** IVT[C6h] and IVT[B4h] are parked on
  local defaults (C6h answers AL=FFh, "no system"), SS is
  recorded at `[05FE]`, and the load images at segments
  1000h/1200h/1400h are scanned for vector-registration tables,
  checked against the measured contract (count 1..16 with a
  zero high byte, reserved word zero); registered vectors are
  installed with the image's segment.
- **Four-step handover.** "Disk version" is printed, and when a
  resident INT C6h handler was registered: INT C6h DI=002Dh
  (start; AL=FFh falls back to the prompt path), the returned
  file count is stored at `[0504]`, INT B4h runs with BP carried
  through `[06A4]` (skipped, banner-only, when no B4h was
  registered), then INT C6h DI=002Eh (load) and DI=0000h
  (execute). Register state at each step follows the measured
  handover contract.
- **No resident system.** The interpreter's own contract is
  preserved: a resident tokenized program is run (LIST + RUN).
  The published program area `[1410]` is probed first; the
  IPL pattern of the earlier milestones leaves the program at
  segment 1000h under a system-area layout, so segment 1000h is
  probed as a fallback when the published area is empty.  The
  published cells retain their specified values either way.
- **No program either.** The cold-start flow: "How many files
  (0-15)? " with a blocking key read (echo, values above 15
  rejected; the count itself is discarded after input), then this
  ROM's banner ("N-88 BASIC(86) compatible interpreter version
  1.0"), the project copyright line, "65536 Bytes free", and the
  interactive Ok prompt loop (see the REPL section).
  No INT 18h display
  initialisation — output is VRAM-direct through the MDL in
  both builds, as before.
- **Keyboard via the MDL.** `mdl_getkey()` joins `mdl_putc()`:
  INT 18h AH=00h in the QEMU build (safe from the RAM copy),
  a scripted byte buffer in the harness build.

Harness: 4 new cold-start cases run the real entries end to
end — `cold_handover` (a synthetic resident system: fake
registration tables at 1000h/1200h and tiny handlers that log
the call sequence; asserts the 002Dh → B4h → 002Eh → 0000h
order, the `[0504]` store, and the published cells),
`cold_noprogram` (files prompt with a scripted "3"),
`cold_cells` (the 1429h/buffer/clamp derivation under a
different switch setting), `cold_fallthrough` (disk-IPL entry
with a resident tokenized program at 1000h: LIST + RUN still
run it).  Unicorn does not dispatch real-mode software
interrupts, so the harness emulates the IVT dispatch in a
`UC_HOOK_INTR` hook (push FLAGS/CS/IP, jump through the
vector); the handlers' `iret` runs natively.  **59/59**, and
the QEMU smoke test still passes both boots.

## Interactive REPL (2026-12-03)

The no-program cold path (files prompt → banner) now enters
`core_repl` instead of halting; the auto-load paths (resident
program, INT C6h handover, handover-returns-to-banner) are
unchanged, and a program that was auto-run still ends in the
idle halt, as before.

- **Line editor.** Blocking `mdl_getkey` read with echo through
  `mdl_putc`; Backspace (08h, and 7Fh) erases one character with
  the BS-space-BS sequence (the QEMU MDL's `mdl_putc` now treats
  08h as cursor-left so the sequence erases on screen too);
  Enter (0Dh) submits; other control keys are ignored.  Line
  buffer 128 chars.
- **In-ROM tokenizer.** A C mirror of `tools/tokenize.py`'s
  `tokenize_line`: space runs, counted names with type suffixes,
  integer literals in all four genuine forms, `&H` literals,
  line references after GOTO/GOSUB/THEN/ELSE/RESTORE/RUN,
  string literals copied raw (ESC K…H spans honoured), REM/DATA
  raw tails, apostrophe comments.  Keyword/function lookup
  searches the packed LIST tables (`kwtab.c`) in reverse —
  longest match, reference boundary rule, duplicates resolve to
  the lowest token except LOAD (0xB1) / SAVE (0xD3), exactly as
  `tools/tokens.py` resolves them.  `?` is PRINT.
- **Program storage.** A numbered line is tokenized and inserted
  or replaced in the program area (`g_prog_seg`, capacity from
  the cold start's published `[1580]` span cell) in ascending
  line order; a bare number deletes the line; overflow prints
  `?OM` and stores nothing.
- **Direct mode.** LIST and RUN act on the stored program; any
  other unnumbered line executes through the same record runner
  as `core_run`, on a scratch record, so variables persist
  between direct lines and the program, and GOTO can jump from
  a direct line into the stored program.  Errors return to the
  prompt: handler-printed `?XX` forms as in program mode, and an
  err-flag exit (silent expression errors, division by zero)
  is reported as `?SN`.  The machine never halts from the
  prompt.

Harness: 7 new cold-path cases (`repl_basic`, `repl_edit`,
`repl_bs`, `repl_err`, `repl_run_clears_variables`,
`repl_run_clears_previous_variables`, `repl_run_closes_com1`, `repl_str`,
`repl_prog`)
script the files answer plus typed lines — entry, replacement,
deletion, LIST, RUN, direct PRINT, backspace editing, lowercase
keywords, string/REM fidelity, a typed FOR loop, and the error
paths.  **66/66.**  Also verified on QEMU (QMP-injected
keystrokes, text-VRAM readout): files prompt → `10 print 7-2` →
LIST shows `10 PRINT 7-2` → RUN prints `5` → direct
`print 8/2` prints `4`, returning to Ok after each.

## Deliberate limits at the REPL milestone (historical snapshot)

This section records the state before the later GOSUB/RETURN milestone
below. For current contracts and current gaps, see `../spec/basic/README.md`.

- The REPL is reachable only on the no-program cold path.  After
  an auto-loaded program runs (or a resident system hands back),
  the machine still halts as before.
- Typed float literals (a `.` / exponent form, a `#` suffix, or
  an integer above 32767) are rejected with `?SN` at tokenize
  time: the reference tokenizer promotes them to MBF floats,
  which the integer-only evaluator cannot run anyway.  Floats in
  loaded programs still LIST correctly.
- At this point GOSUB / RETURN had not yet been implemented; their tokens
  already round-tripped through the tokenizer and LIST. The later GOSUB /
  RETURN section below supersedes this milestone limit.
- `NEXT I,J` variable lists are not supported (single name or none).
- Integers only; no floating point.  Numbers print without the
  genuine format's surrounding spaces (documented v1 choice).
- The INT C6h *boot* protocol is implemented (previous
  section).  What remains open is the *runtime* side: a resident
  system that stays in control issues further INT C6h services
  while it runs, and this interpreter neither issues nor serves
  those — after the DI=0000h execute step the system's behaviour
  is its own.  INT 1Eh services are still none (bare `iret`).
- Floating-point literals are decoded by LIST but not
  evaluated by RUN (the evaluator is integers only).

## Candidates recorded before the GOSUB milestone (historical)

GOSUB / RETURN on the same control-flow machinery (a return
stack alongside the FOR stack), ELSE-branch execution, and
DATA / READ. Order and pace are set by the project owner; this is a long-term
project worked in small milestones.

## GOSUB / RETURN (2026-12-03)

The next single statement unit after the REPL milestone, in the
order fixed when the daily pace was set.  Semantics pinned down
where the spec left them open:

- GOSUB takes a numeric line reference only, resolved exactly
  like GOTO (an undefined target prints `?UL` and halts).  The
  label form (`GOSUB *label`) remains LIST-only, as with GOTO:
  executing one prints `?SN` and halts.
- The return address is the resume point just after the GOSUB
  statement — the record plus the token position past its line
  reference — so RETURN resumes mid-line, at the statement after
  the next `:` when the call was mid-line.  Return state is a
  fixed stack of 10 frames in the work area, independent of the
  FOR stack; overflow prints `?OM` and halts, and a RETURN with
  an empty stack prints `?RG` and halts (the `?NF` style,
  extended).  Nesting and recursion work: a subroutine may call
  itself, bounded by the stack depth.
- The stack is cleared at every RUN / direct-mode start, like
  the FOR stack, so a subroutine entered from a direct line
  behaves the same as one entered from the stored program.

Harness: 8 new cases (9 checks: basic call/return with a LIST
expectation, mid-line resume after `:`, nested calls, a
recursive countdown that returns through three frames, a call
inside a FOR loop, `?UL` for an undefined target, `?RG` for a
bare RETURN, and `?OM` from an unbounded self-call).
**75/75.**  The QEMU smoke test still passes both boots.
Next in the fixed order: DATA / READ.

## ELSE (2026-12-03)

Implemented the NEC manual's one-line IF/ELSE clause selection in the
current subset. A false condition starts the ELSE clause when present;
a true THEN statement clause skips the ELSE tail. Numeric line clauses
transfer control, colon-separated clauses execute normally, and nested
ELSE tokens pair with the nearest unmatched THEN. The scanner uses the
record length and skips token operands, names, strings, and REM/DATA raw
tails, so embedded zero bytes and token-like payload do not terminate or
misdirect the scan.

Harness: 6 ELSE cases cover both condition outcomes, a false line clause,
colon-separated statements, nested pairing, and `ELSE` text inside a string.
The full suite is **85/85**. The ELSE rule is from the NEC MS-DOS 6.0
manual; exact behavior against the older ROM target remains unmeasured.

libgcc differential-test foundation (branch `basic/libgcc-diff-test`): the linked libgcc helpers are inventoried in `tests/libgcc-inventory.md` (31 symbols / 3,519 bytes in the BASIC bank, 17 / 2,193 in the extension bank, 4 / 66 in the BIOS image), and `tests/libgcc_diff/` runs each driven helper against a renamed copy of the same libgcc under the CPU harness — 23 helpers, 9,614 cases, 0 mismatches (self-consistency) at the 7d91074 baseline. No helper has been replaced yet.

- 2026-12-05: libgcc replacement Phase 1 (integer/bit helpers),
  branch basic/libgcc-replacement.  Placement: the helpers are
  compiler-emitted near calls inside each bank, so they cannot sit
  behind far gates without replacing the callers; one shared source
  set (src/rint_*.S) is built into src/runtime.a and linked into
  each bank ahead of -lgcc, with -Wl,-u flags forcing the runtime
  symbols undefined first so the runtime wins even where the only
  references come from inside libgcc's own soft-float members
  (verified per-helper in the link maps).  Each family is proven
  in the differential runner as the repl_ side before linking in.
  * div/mod family (__divsi3 __modsi3 __udivsi3 __umodsi3
    __ia16_ldivmods __ia16_ldivmodu): own shift-subtract core, C
    truncation semantics; 187 -> 182 bytes in the main bank.  The
    extension bank links the unsigned half only (rint_divu.S):
    106 -> 97 bytes.  Differential runner: the div/mod helpers run
    from the replacement, 0 mismatches.
  * shift helpers (__ashlsi3 __lshrsi3): own loop forms,
    24 -> 24 bytes.
  * count-leading-zeros (__clzsi2): table-free bit scan,
    52 bytes + the 256-byte __clz_tab -> 29 bytes; the table no
    longer appears in either bank's link map.
  * 64-bit helpers (__muldi3, __lshrdi3): own limb schoolbook /
    two-half decomposition; 275 -> 207 and 160 -> 155 bytes.
  Phase 1 totals (payload text+data): basic 31,281 -> 30,924
  (-357), basic_harness 31,270 -> 30,913 (-357), gfx_ext text
  22,906 -> 22,545 (-361; the .bin stays 30,423 because the bank
  layout uses fixed slots).  Differential runner over all Phase 1
  families: 9,614 cases, 0 mismatches; root make test exit 0.
  Not replaced: __ashldi3 (not linked in either BASIC bank --
  nothing to replace); the BIOS image's four stack-passed helpers
  (66 bytes total, already minimal wrappers over a shared body,
  no table -- no measurable win).
- libgcc replacement, Phase 2 (single precision, 2026-12-05).
  The family lives in src/runtime_sf.a, linked into the main and
  harness banks only.  The extension bank keeps the libgcc float
  helpers for now: it is at capacity around its pinned gates (the
  flowing region ahead of the 0x6552 evaluator gate had ~360
  bytes free at the Phase 1 landing, while the rsf family is
  ~460 bytes larger than the libgcc float surface it would
  displace there, whose framework parts are shared with the
  double apparatus), and its float use is internal to the
  transcendental kernels and the numeric formatter -- the
  language-visible single-precision arithmetic path is the main
  bank's.  Revisit after Phase 3 frees extension-bank room.
  The rsf objects are built as fat LTO objects: slim-LTO objects
  carry no symbol table entries for the helpers, so the archive
  index never lists them and the linker never pulls the members.
  * arithmetic (__addsf3 __subsf3 __mulsf3 __divsf3,
    src/rsf_arith.c): spec-driven per
    spec/basic/numeric-runtime.md -- round to nearest with ties
    AWAY from zero (the measured genuine rule), results below
    the MBF floor 2^-128 flush to signed zero, IEEE Inf
    propagation kept for the language layer's warning and
    saturation handling.  The differential runner proves the
    family against libgcc over the full driven set: 83
    mismatches, all classified by exact rational arithmetic as
    the two recorded spec differences (14 exact ties, 69
    underflow flushes), 0 unexplained; NaN operand patterns
    propagate with the quiet bit set, matching libgcc
    bit-for-bit on the driven set.  basic/tests/
    libgcc-inventory.md records the differences.  Size note:
    this family alone GROWS the main bank (30,924 -> 31,252
    payload): it displaces only the add/sub/mul/div members,
    while libgcc's pack/unpack framework stays linked for the
    still-unreplaced comparison and conversion families; the
    framework leaves with them below.
  * comparisons (__eqsf2 __nesf2 __ltsf2 __lesf2 __gtsf2
    __gesf2, src/rsf_cmp.c): return the raw parts-compare code
    the compiler expects (-1/0/+1), with libgcc's NaN
    convention (the eq/ne/lt/le family reports +1 when either
    operand is NaN, the gt/ge family -1).  Bit-exact against
    libgcc over the full driven set (0 mismatches); main bank
    payload 31,252 -> 31,176 (-76).
  * conversions (__fixsfsi __fixunssfsi __floatsisf
    __floatunsisf, src/rsf_conv.c): float->integer truncates
    toward zero with libgcc's probed saturation (NaN -> 0,
    out-of-range clamps; the unsigned form reinterprets the
    signed result for negative inputs).  Integer->float keeps
    round-to-nearest-EVEN: no genuine measurement pins the tie
    direction for this conversion, the language evaluator
    converts integers through double precision, and keeping the
    conversions bit-exact isolates the recorded spec
    differences to the arithmetic family.  Bit-exact against
    libgcc over the full driven set (0 mismatches).  With this
    family in, libgcc's float framework (_fpadd_parts,
    __pack_f, __unpack_f, __fpcmp_parts_f, __thenan_sf) is no
    longer pulled into the main bank at all (verified in the
    link map).
  Phase 2 totals (payload text+data): basic 30,924 -> 30,665
  (-259), basic_harness 30,913 -> 30,654 (-259); the extension
  bank is unchanged (text 22,545, .bin 30,423) per the
  placement note above.  Differential runner: 9,614 cases, 83
  mismatches, all classified as the recorded spec differences,
  0 unexplained; root make test exit 0.  Phase 3 (the
  extension bank's double apparatus) is not started: the
  evaluator there computes in C double throughout, so replacing
  the apparatus means rewriting the evaluator to MBF-double
  arithmetic -- a semantics project, not a helper swap.

## Kanji / DATA bank-2 relocation (2026-12-11, branch basic/kanji-data-bank2)

- The kanji character scanner and the DATA item scanner
  moved out of the resident BASIC image into a bank-2
  extension module (basic/src/kanji_ext.c, gate at
  F800:0000), under the relocation rule: both are cold
  services reached only through the one resident gate.
  The gate at F000:7700 (basic/src/gfx_ext.c) keeps its
  address and service contract and forwards through the
  bank pager (port 043Fh, interrupts masked); pack.py
  composes the module into bank 2. A fractional DATA
  datum still gets its value from the resident VAL
  evaluator: the module flags it
  (BasicDataRequest.val_pending) and the gate completes
  the number on the way back, so the double-precision
  evaluator is not duplicated in the module.
- Sizes: the resident image end (__rom_end) moves
  0xFE57 -> 0xF5B3, so the space under the 64 KiB gate
  grows 425 -> 2,637 bytes (2,212 freed; the gate itself
  grows 23 -> 100 bytes for the pager and the VAL
  completion). The module image is 3,441 bytes (gate at
  offset 0, services 2,336 bytes, the rest the MBF /
  runtime helpers for mbf32_from_i32). With the AUTO
  implementation applied on top in a scratch build, the
  link fits at __rom_end 0xF7B5 (2,139 bytes free) and
  its cases pass; AUTO itself is not merged here.
- Verification: BASIC CPU harness 0/377 failed (all
  kanji and DATA/READ cases, fractional DATA included,
  run through the pager; a kanji + DATA/READ program
  under n86basic is byte-identical to the unrelocated
  build); libgcc_diff 11,072 cases, 0 mismatches; root
  make test 1 unexpected (CORE-GFX-AREA, the recorded
  baseline); the fork boots the composed bank set to
  the BASIC Ok prompt. The core harness window switch
  gained the Unicorn TB flush (a raw mem_write does not
  invalidate translations cached from the outgoing
  bank). tools/rom_test_suite.py fails 314/314 on this
  branch and identically on unmodified main
  (pre-existing; unrelated to this move).
