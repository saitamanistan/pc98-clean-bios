# Genuine-ROM differential rig for the BASIC interpreter

A research instrument for closing the project's UNVERIFIED
backlog: it runs the same BASIC listings (the corpus in
`corpus/`) under the in-tree interpreter and under the genuine
N88-BASIC(86), both on Unicorn, and diffs their PRINT output.
Mismatches are findings to record, not test failures.

## Placing the genuine ROM (local only)

The genuine ROM images live in `basic/tests/genuine-roms/` and
are **never committed** (the directory's `.gitignore` excludes
everything except its README and the `.gitignore` itself; check
`git status` if in doubt).  Place:

- `bios.rom` — the combined 96 KiB genuine image (98,304 bytes)
- `itf.rom` — the 32 KiB ITF image (32,768 bytes)

On the project VM these are the local NP2kai set in
`~/.config/sdlnp21kai/`.  See `../genuine-roms/README.md`.

## Running

```
make -C basic genuine-diff            # the whole corpus
make -C basic genuine-diff ARGS=mt03  # name-filtered subset
```

`genuine-diff` is a separate target: `make test` never runs it.
With no ROM placed, the differ prints a "genuine leg skipped"
message and exits 0.

Pieces:

- `genuine_run.py LISTING.bas` — the genuine leg: boots the
  genuine image on the bench stub machine and prints the
  program's output.  Program input is by cassette load by
  default (see "Cassette input" below); `--type-input`
  selects the typed route for diagnosis.
  `genuine_run.py --boot-check` runs the boot check only
  (below).
- The in-tree leg is `basic/tools/run_basic.py LISTING.bas`
  (the batch runner): it tokenizes the listing and runs it in
  the Unicorn harness, printing the program output to stdout.
  The differ invokes it with stdin from /dev/null (the corpus
  has no INPUT).
- Both legs are also reachable through the friendly front end
  `basic/tools/pc98-run`: `pc98-run LISTING.bas` (in-tree) and
  `pc98-run --rom LISTING.bas` / `pc98-run --rom --boot-check`
  (genuine).
- `differ.py [filters]` — runs both legs per corpus program and
  prints MATCH / MISMATCH (both outputs verbatim) / ERROR, plus a
  summary.  Exit status is 0 unless the rig itself cannot run.
- `corpus/` — the three-part corpus; see its README.

## The C hot loop (2026-12-05)

Profiling the original pure-Python genuine leg (boot check +
st01_for_next, 2026-12-05) found ~99% of its wall time inside
emu_start at ~2.3M instructions/s.  The cause was the bench
harness's UC_HOOK_CODE over the whole address space: the
Python callback fired per instruction, yet in this leg it
only ever served invoke()'s stop cell (the stop set is empty
everywhere else).  Screen decoding and the rest of the
Python orchestration were noise (<= 0.03 s per program).

`genuine_run_c.c` therefore moves only the hot loop into C
(libunicorn's C API, loaded through ctypes by
genuine_run.py): the emu slices, IRQ/keyboard delivery, the
screen waits and the RUN capture loop, with the port stubs,
budgets and pacing mirrored exactly, and the published
post-POST state handed over from genuine_run.py's tables.
There is no full-range code hook in C -- invoke()'s stop is
a ranged hook on the stop cell and the plot capture a
ranged hook on the plot store.  Boot sequencing, LIST
verification and output trimming stay in Python
(genuine_run.py), which is the convenient control point.

The C loop was first verified byte-identical to the Python
drive (below), and the pure-Python drive was then removed
at the owner's instruction: the C loop is now the only
drive, with no selection switch.  libgenuine_run_c.so is a
build artifact (Makefile in this directory; built on
demand by genuine_run.py) and is not committed; it does
not link libunicorn -- the loader resolves its symbols from
the libunicorn bundled with the unicorn Python package.

Verified 2026-12-05 on the project VM: byte-identical
stdout to the Python leg on the boot check and on
st01_for_next, st11_divzero_real, ops_arith_lit,
ops_convert (stdout, stderr and exit status), mt01_primes
and mt11_sort, and the full-corpus differ through the C leg
reproduces the Python baseline summary exactly (33 programs,
11 match, 20 mismatch, 2 error).  Timings (shared VM,
indicative): boot check 11.2 s -> 0.6 s; the six gate
programs 379.6 s -> 26.6 s in total (~14x), projecting the
genuine legs of the ~26-minute full comparison to under
2 minutes.

After the Python drive's removal, the C-only runner was
re-verified end to end on the same day: the boot check
passes (with libgenuine_run_c.so rebuilt on demand from a
deleted state), the spot set (st01_for_next, ops_arith_lit,
mt01_primes) reproduces the recorded verdicts, the full
differ reproduces the baseline summary (33 programs,
11 match, 20 mismatch, 2 error) in about 2 minutes of wall
time, and the root `make test` exits 0.

## Cassette input (2026-12-05)

Program input for the genuine leg is a cassette load
(`LOAD "CAS1:TEST"`) by default; typing remains the
cache-build path, the `--type-input` diagnostic route and
the automatic fallback.  Three measured facts shape the
design (investigation in the project notes,
`rig-cmt-loading-investigation.md` SS1/SS2/SS8):

- The VX-era genuine BIOS contains **no cassette driver**.
  Its INT 1Ah handler answers the cassette group from a
  ROM stub (receive always reports AH=02h, not ready), and
  nothing in the BIOS body or the BASIC bank touches the
  cassette ports.  An earlier version of this README blamed
  a missing POST registration behind the banked-module
  dispatch; the investigation refuted that — the dispatch
  exists only for the bit-4-set function family, the
  cassette group never reaches it, and there is no
  registration state that could change the stub.  The
  bench therefore serves the group itself, in the C drive
  (`cmt_serve` in genuine_run_c.c), honouring the contract
  measured from the interpreter's own driver code:
  AH=01h close, 02h open receive (AL=80h for CAS1:), 03h
  open transmit, 04h transmit byte, 05h receive byte
  (AH=02h = not ready; the interpreter retries).  The
  interpreter's own LOAD logic — leader hunt, name search,
  block reader, install — remains genuine code under test.
- The payload must be genuine stored-format bytes; the
  project tokenizer's format differs (record layout, a
  record prefix, some constant encodings), so its output
  cannot be framed directly.  Images live in a local-only
  cache, `basic/tests/genuine-roms/cmt-cache/` (file name
  = the listing's SHA-256; gitignored along with the ROMs,
  never committed).  A cache miss builds the image once
  with a typed, LIST-verified session and reads the stored
  bytes back out of RAM via the chain pointers.  A program
  the typed route cannot enter (LIST verification) thus
  reports exactly what the typed route reports; the
  cassette route accelerates entered programs, it does not
  change verdicts.  The tape framing is leader (D3h x10),
  the 6-byte name block, the stored image, 1Ah, and a
  512-byte zero tail — the loader's block reader reads
  past the payload and spins at end of stream without it.
- After LOAD, the installed image is verified by RAM
  readback against the cached image; this replaces the
  chunked LIST verification on the cassette route.  One
  compensation is then applied, recorded here because it
  models a real difference between two genuine code
  paths: the editor leaves the program-chain end pointer
  [0060:06A6h] **at** the 0000h terminator word, while the
  cassette loader leaves it **two bytes past** it, and the
  chain walk behind RUN and LIST stops when its cursor
  equals [06A6h] — with the loader's value the walk keeps
  adding the terminator word (0000h) to its cursor and
  never terminates (RUN spins in the walk; LIST falls back
  into the cold start).  The bench subtracts the 2, but
  only under a guard: the readback has proven the
  installed bytes, so the terminator's address is known,
  and [06A6h] must equal terminator + 2 with the 0000h
  word at [06A6h] - 2.  Any other state raises, is
  reported on stderr, and the run falls back to a fresh
  typed session; nothing is patched blindly.

Verified on the project VM: the full-corpus differ
through the cassette route reproduces the typed route's
results exactly — 33 programs, 11 match, 20 mismatch,
2 error, per-program outputs identical.  Timings (shared
VM, indicative; both legs, warm image cache): the full
differ drops from 2m15s (typed route) to 35s; a single
st01 run drops from ~3.7s to ~0.5s.  A cold cache pays
one typed pass per program, once.

## Boot check (first-class result, 2026-12-05)

**The genuine N88-BASIC(86) boots under the Unicorn stub
environment.**  Verified end to end: the cold start completes,
the interpreter answers the files prompt, and a typed program
runs — `10 PRINT 6*7` prints ` 42`, and the multi-line FOR/NEXT
probe prints its full trace.  `genuine_run.py --boot-check`
re-runs this check.

How it works (and what did not):

- The full POST from the reset vector does **not** complete in
  the stub: the ITF first waits for a toggling VSYNC status bit
  (satisfied by the runner's port stub), then stops at "SET THE
  SOFTWARE DIP-SWITCH" because the battery-backed CG-RAM store
  (software DIP / memory-switch cells) is not emulated.
- The runner therefore enters the genuine cold start directly at
  E800:0000 with the post-POST state published by hand (interrupt
  vectors and work-area cells measured from the genuine set
  running under the project's QEMU fork).  Entering the main
  BIOS at FD80:0000 does not bypass the ITF phase.
- Two stub substitutions matter: the VSYNC status toggle above,
  and periodic invocation of the timer/VSYNC interrupt handlers
  from the drive loop — the cold start's display setup waits for
  a VSYNC interrupt to clear a work-area flag.
- Keys are fed one make code at a time through the genuine
  keyboard ISR; burst delivery loses keys in this environment.
  Program entry is verified with LIST before RUN.
- The interpreter's text-cell stride bit ([0060:0474] bit 1)
  stays clear here, so the screen uses 4-byte cells and logical
  lines land in 40-column cells; the runner's decoder mirrors
  both.  The setter of that bit on real hardware is UNVERIFIED.
- Program input was originally typed at the editor; it is
  by cassette load now (see "Cassette input" below).  The
  files prompt is answered "0", but the cold-start-phase
  key translation makes the interpreter allocate a
  different file count; only the banner's "Bytes free"
  figure changes, which is not compared.

## SCREEN modes 2 and 3: the [054Ch] flag byte (2026-12-05)

SCREEN 2 and SCREEN 3 raised Illegal function call on the
genuine leg while SCREEN 0 and SCREEN 1 worked, so the
original mexican_hat.bas (SCREEN 3) could not run here at
all.  Traced with the pre-C Python drive (kept in git
history) plus a memory-read hook over the statement window:

- In the whole window, the only read of the BIOS work area
  (below 0600h) on either path is the SCREEN handler's test
  of **[054Ch] bit 6**, in the graphics LIO (F990:00E4).  It
  is taken for modes >= 2 only; modes 0 and 1 and the
  no-argument form skip it.  With bit 6 clear the LIO entry
  returns without acting and the interpreter raises the
  error.  (A sibling entry tests [054Dh] bit 7 the same way.)
- Reference state, measured from the genuine set under the
  project's QEMU fork (pc9821, real POST): **[054Ch] = CFh,
  [054Dh] = 58h**, at the files prompt and again after the
  files answer.  The same dump re-confirms every previously
  published cell byte for byte ([0500h] = 23 24,
  [0524h] = 02 05 02 05, [053Ch] = 84h, [0597h] = 84h,
  [05C0h] = 80h), so the original measurement was this same
  setup; the flag pair simply was not published.
- Cause: rig state, not a genuine limitation.  The pair
  started zeroed here; the cold start sets bit 7 of [054Ch]
  but leaves bit 6 as POST left it -- clear in this leg --
  so the high-resolution modes were rejected.  (PC-98
  graphics is 640x400 standard; nothing in the ROM set
  lacks the mode.)

Fix: `_writes_blob` now publishes the measured pair.
Verified on the branch: `10 SCREEN 3` / `20 PRINT "S3OK"`
prints S3OK on the genuine leg (unpatched main prints
"Illegal function call in 10"); the unmodified
mexican_hat.bas completes on the genuine ROM (RUN phase
2.14 s wall, <= 100M instructions by 1M-instruction slice
accounting; final screen shows the title and the returning
Ok); the full differ is unchanged (33 programs, 12 match,
19 mismatch, 2 error); root `make test` exits 0.

Side observation from the same fork session: booted via
the BIOS's own no-disk path, the interpreter sat in
"Terminal mode" instead of presenting the Ok prompt (the
state above was read from memory, not via the console).
That is a separate environment difference from Route B's
direct E800:0000 entry, which reaches the Ok prompt; it is
recorded here only so the next fork session does not
rediscover it.

## Reading results

- MATCH — both legs produced identical output (after the
  documented normalisation: CRLF→LF, per-line trailing spaces
  stripped, empty edge lines dropped; leading spaces are kept —
  they are numeric formatting signal).
- MISMATCH — a finding.  The differ prints both outputs verbatim
  with `G|` (genuine) and `I|` (in-tree) prefixes.  Record
  interesting ones in the project's UNVERIFIED inventory /
  numeric-runtime deviation list.
- ERROR — a leg failed to run the program at all (boot failure,
  LIST verification failure, runner error); the message says
  which leg and why.

Known sensitivity: transcendental functions may differ in the
last printed digit (see the corpus README); the corpus is
deterministic (no RND/INKEY$/time) and screen-sized (printed
lines ≤ 38 chars, ≤ ~30 lines per program), because the genuine
leg reads output from the 25-line text screen.

## First corpus results (2026-12-05)

Full corpus (33 programs): **12 match, 19 mismatch, 2 error**.
Mismatches are findings for the UNVERIFIED backlog; the headline
ones:

- Exponent format: genuine prints two-digit exponents
  (`3.6288E+06`); in-tree prints one digit (`3.6288E+6`).  This
  alone makes most numeric-output programs differ textually.
- st01_for_next: for a zero-trip loop (`FOR K=1 TO 0`) the
  genuine interpreter skips the body; the in-tree interpreter
  executes it once (extra `F06:NEVER` line).
- ops_arith_lit family: for the 16777216-operand single checks
  the in-tree evaluator returns the same value for +, -, * and /
  (genuine returns distinct values) -- an evaluator divergence,
  recorded verbatim by the differ output.
- st11/st12/st13 (division by zero, overflow, underflow): the
  genuine warning + saturation lines (`/0`, `OV`, then
  ` 1.70141E+38`, execution continues) are absent in-tree, which
  matches the deviations already recorded in
  basic/tests/cases/numeric-runtime.toml.

The 2 remaining errors (ops_arith_mix, ops_convert) are
genuine-leg LIST-verification limits, not run failures: a few
lines (ops_arith_mix 60/80, ops_convert 260) resist all three
comparison tiers in the full-entry flow although the same lines
verify in isolation.  Recorded as a rig limitation.

Genuine LIST canonicalisation facts measured while building the
verifier (the verifier handles all of them): LIST reprints
numeric literals from their stored MBF values -- leading zeros
are dropped (`0.5` lists as `.5`), multi-digit integer literals
may come back as doubles (`16777216#`), and a literal below the
single-precision floor is flushed at tokenize time (`3E-39`
lists as `0!`).  Lines longer than the 40-cell console width
wrap in the screen text.

## Luna's parallel harness — preserved assets (merge canonicalisation)

A second genuine-differential harness was developed in
parallel (commit 3a39ef2, entry points
`basic/tools/genuine_diff.py` and
`basic/tests/test_genuine_diff.py`).  When the two were
merged, this rig became the canonical implementation
(it has the verified genuine boot, the 33-program corpus
with recorded results, and the SPEC formalisation), and
Luna's duplicate entry points were removed as superseded.
Her unique assets are preserved, not discarded:

- Her corpus listings and their generator
  (`generate_matrix.py`, the `matrix_*`, `math_*` and
  `structure.bas` listings) live under `luna/` in this
  directory.  That is deliberately **outside** `corpus/`:
  the differ walks `corpus/` recursively, and Luna's
  listings are preserved for later use rather than added
  to the recorded comparison set.
- Her boot-probe findings are at
  `findings-luna-boot-probe.md` in this directory.
- Her spec sheet `spec/basic/genuine-differential.md`
  remains in place.
