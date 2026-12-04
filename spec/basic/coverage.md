# BASIC test coverage and remaining-work estimate

This is the handoff ledger for estimating ROM BASIC completion. It separates
the reserved-word inventory, the current test corpus, and untested behavior.
One BASIC test can exercise several words, while one word can need many tests
for syntax forms, boundaries, errors, graphics modes, and state combinations.
The counts below are therefore denominators and a first-pass estimate, not a
claim that each word is complete after one passing case.

## Scope counts

| Measure | Count | Meaning |
|---|---:|---|
| ROM BASIC reserved words | 145 | 71 statements, 53 functions, 7 operators, and 14 keywords in [`inventory.md`](inventory.md) |
| Unique linked contract sheets | 125 | Inventory links deduplicated; aliases share contracts |
| Test case records | 175 | Current TOML case records in `basic/tests/cases/` |
| CPU-harness modes | 187 | Latest full-suite result |
| Packaged-ROM modes | 147 | Latest full-suite result |
| Test case files | 38 | Feature-organized TOML files |

The 145-word inventory is the ROM language surface, not 145 independent
implementation tasks. The 14 keywords are grammar pieces or aliases and are
not generally tested as standalone commands. Several entries share one
contract (`DEF*`, `GO TO`, and statement modifiers, for example). Conversely,
graphics commands and numeric functions need multiple tests for their
combinations and edge behavior.

## First-pass executable-case audit

A lexical source scan of the current TOML fixtures finds an executable-mode case
whose BASIC program or cold-start input contains 71 of the 131
statement/function/operator entries. It finds no executable-mode fixture for
the other 60 entries. This is only a fixture-presence audit: a word appearing
in a program does not prove that the assertion isolates or fully verifies its
behavior. Recalculate it after case changes with
`python3 basic/tools/coverage_audit.py`. The scan found:

| Kind | Inventory | Appears in executable fixture | No executable fixture found |
|---|---:|---:|---:|
| Statements | 71 | 33 | 38 |
| Functions | 53 | 31 | 22 |
| Operators | 7 | 7 | 0 |
| **Behavior-bearing entries** | **131** | **71** | **60** |

Of the 14 keywords, 6 appear in executable fixtures, 1 appears only in a
LIST/tokenization fixture, and 7 have no fixture occurrence. Treat those as
grammar/alias audit items, not 8 additional commands to implement.

### Statement entries without an executable fixture

`AUTO`, `BEEP`, `BLOAD`, `BSAVE`, `CALL`, `COM`, `CONSOLE`, `CONT`, `COPY`,
`DEFDBL`, `DEFINT`, `DEFSNG`, `DEFSTR`, `DELETE`, `EDIT`, `ERASE`, `ERROR`,
`HELP`, `KEY`, `KPLOAD`, `LOCATE`, `NEW`, `OUT`, `PLAY`, `RENUM`, `RESUME`,
`ROLL`, `SEARCH`, `SEGPTR`, `STOP`, `TROFF`, `TRON`, `USR`, `WAIT`, `WEND`,
`WHILE`, `WIDTH`, and `WRITE`.

### Function entries without an executable fixture

`AKCNV$`, `CSRLIN`, `DATE$`, `ERL`, `ERR`, `FRE`, `INKEY$`, `INP`, `INPUT$`,
`INSTR`, `JIS$`, `KACNV$`, `KEXT$`, `KINSTR`, `KLEN`, `KMID$`, `KNJ$`,
`KTYPE`, `LPOS`, `MAP`, `TIME$` (LIST/tokenization only), and `VARPTR`.

### Documented behavior gaps beyond the word-level audit

These are the remaining areas explicitly recorded in the test plan. They
overlap the word-level list above and must not be added to its count as if
they were separate words.

| Area | Remaining behavior recorded by the current SPEC/test plan |
|---|---|
| Integer/single-real arithmetic | MBF arithmetic, type-aware promotion, negative half-value ties, range behavior, signed integer quotient, and exact ROM error behavior |
| Numeric conversions | Type-suffix storage and conversion precision/range; double-precision arithmetic and full `MKD$`/`CVD` precision |
| Numeric functions | ROM differential accuracy, domains, boundaries and errors; exact `RND` sequence; `POS` in 40-column mode |
| Other functions | Full boundaries and errors, string-variable support, `PEEK` ROM map and `DEF SEG` defaults, `TIME$`, and remaining ROM functions |
| Graphics | `COLOR` text/background, tiled fills, `DRAW` (temporarily shelved at build time via `BASIC_ENABLE_DRAW=0` to free 32 KiB BASIC bank capacity; restore with `BASIC_ENABLE_DRAW=1` and un-defer `basic/tests/cases/graphics/draw.toml`), `SCREEN` active/display pages, `WINDOW` edge clipping/non-integral mapping, and remaining clipping/state behavior |

The broad phrases “remaining ROM functions” and “remaining graphics
clipping/state behavior” are not yet decomposed into testable requirements.
They are open estimation work, not a zero-sized backlog.

## QEMU prompt-smoke status

The CPU-harness REPL cases `repl_run_starts_at_existing_line` and
`repl_run_starts_at_line_ten` pass. The owner then reran the QEMU prompt script
five times: all eight assertions passed each time, `RUN 10` echoed correctly,
and the earlier line's sentinel did not appear. The prior single failure was
an intermittent key-delivery loss in the QMP input path; no ROM change was
needed. The script's ROM-directory lookup still needs a direct build-directory
override for this verification setup; that runner-path issue does not alter
the BASIC result.

The 187 CPU-harness and 147 packaged-ROM mode totals were verified by the
latest `make -C basic test` run. The separate QEMU prompt script is not part
of those counts and is not the behavioral oracle.

## Handoff procedure

1. Use [`inventory.md`](inventory.md) to establish the 145-word ROM boundary;
   do not pull DISK-BASIC or DOS-BASIC entries into this target.
2. For each ROM contract sheet, enumerate accepted forms, results, state
   effects, boundaries, errors, and applicable display/model modes as separate
   requirement rows. Mark unmeasured ROM behavior `UNVERIFIED` rather than
   inferring it from a related edition.
3. Map each requirement to one or more cases from the complete case trace in
   [`../../basic/tests/README.md`](../../basic/tests/README.md). Add missing
   case records before implementation and confirm the expected red result.
4. Track implementation and verification independently: a present case is
   not a passing case, and a passing smoke case is not full contract coverage.
5. Update this ledger after each area is audited. The remaining-case total is
   estimable only after the currently broad gaps are split into those
   requirement rows.

## Current test-case index

All 175 case names and their current assertions are listed by spec area in
[`../../basic/tests/README.md`](../../basic/tests/README.md) under “Case
traceability”. The suite execution totals and latest recorded results are in
that file as well. This handoff document intentionally does not duplicate the
case-name list; its 175-record count is the current corpus size, not the final
target size.
