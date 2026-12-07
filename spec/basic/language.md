# N88-BASIC(86) language and numeric specification

This sheet defines the evidence-backed behavior used by the in-tree ROM
BASIC implementation and its executable tests. It is a clean-room behavioral
specification, not a description of the implementation's internal design.
The interpreter is a deliberately small subset; a passing subset test does
not imply full N88-BASIC(86) compatibility.

## 1. Target and evidence rules

The target is the ROM-resident BASIC in the PC-9801 generation currently
being implemented. The 1988 NEC N88-日本語BASIC(86) MS-DOS版 6.0 Reference
Manual is a primary language reference for common language features. Its
preface describes that MS-DOS interpreter as equivalent to or more capable
than the ROM BASIC, but the two execution environments are not identical.
Therefore a manual rule is a candidate ROM contract until ROM behavior is
measured where mode or version differences could matter.

Evidence labels used below:

- **Manual** — stated in the NEC reference manual; ROM-specific differences
  remain open where not cross-checked.
- **Specimen** — token encoding or spelling observed in genuine tokenized
  BASIC program specimens.
- **Measured** — behavior observed against a genuine ROM or reference
  emulator and recorded in the project verification notes.
- **Subset** — the in-tree implementation's explicit v1 acceptance contract;
  it is not a claim about the full language.
- **UNVERIFIED** — evidence is insufficient to define a test expectation.

Each sheet carries one of these statuses; an UNVERIFIED item is not a fact. Reference
implementations may establish observations for the spec; their code and
algorithm are not copied into this repository.

## 3. Current executable language subset

The rules in this section describe what the current harness is intended to
protect. All are **Subset** expectations unless a more direct evidence class
is specified. The case names refer to `basic/tests/cases.json`.

### 3.1 Expressions, variables, and output

- `PRINT` emits string literals and numeric expressions. Numeric output uses a
  leading sign column and trailing blank; `;` continues immediately and `,`
  advances to the next 14-column zone. A PRINT with no item emits a line
  ending. Cases: `hello`, `print_separators`, `print_zone`, `mult_table`.
- Expressions support integer and single-real `+`, `-`, `*`, `/`, unary minus,
  integer powers, parentheses, and variables. `/` is real division. Cases:
  `arith_precedence`, `arith_unary`, `int_division`, `single_arithmetic`,
  `single_power`, `for_negative_step`, `mult_table`, `fizzbuzz_lite`.
- Runtime numeric functions currently covered by smoke cases are ABS, ATN,
  COS, EXP, FIX, INT, LOG, SGN, SIN, SQR, TAN, CINT, CSNG, and CDBL. The
  implementation's internal arithmetic uses 32-bit float; double precision,
  exact MBF arithmetic, and ROM-level numerical equivalence are UNVERIFIED.
- `LET A=...` and bare `A=...` assign numeric values; an unseen variable
  starts at zero. Variables and arrays are distinguished by their full name
  beyond the first two characters (matching the genuine ROM's behaviour
  measured on `edge/ed01_var_names_arrays`).
  identity rule is a project limitation, not a general N88 language claim.
  Cases: `var_assign`, `let_assignment`, `enc_long_names`, `enc_dotted_name`,
  `enc_suffix_name`, `if_then_stmt_false`, `repl_run_clears_variables`.
- `END` stops execution. `REM` and apostrophe comments do not execute their
  tails. `:` separates statements unless it is inside REM/DATA/string content.
  Cases: `hello`, `rem_and_colon`, `enc_apostrophe`.

### 3.2 Program flow

- `GOTO` takes a numeric line reference in this subset. A missing target
  prints `?UL` and stops the current RUN. Label-form references are
  tokenized/LISTed but are not executable in this subset. Cases:
  `goto_forward`, `goto_backward_if`, `goto_undefined`, `enc_label`.
- `FOR variable=start TO limit [STEP step]` and `NEXT [variable]` are
  supported. The test-recorded behavior is that the body executes at least
  once, including when the initial value is already beyond the limit; STEP
  defaults to 1, negative STEP counts down, and NEXT with no name uses the
  active loop. Cases: `list_for`, `for_step`, `for_negative_step`,
  `for_initial_outside_limit`, `for_nested`, `next_no_name`,
  `for_step0_breakout`, `for_final_value`.
- `NEXT` without a matching active loop prints `?NF` and stops RUN. Cases:
  `next_without_for`, `next_wrong_name`.
- `IF condition THEN line` and `IF condition THEN statements` are supported.
  Conditions accept a bare nonzero expression or one comparison using `=`,
  `<`, `>`, `<=`, `>=`, or `<>`. A false condition skips the remainder of
  that line when there is no ELSE clause. Cases: `list_if_goto`,
  `goto_backward_if`, `if_then_stmt_true`, `if_then_stmt_false`,
  `if_then_stmts_colon`, `if_false_then_line`, `if_comparisons`,
  `if_bare_condition`.
- `GOSUB line` and `RETURN` are supported with nested calls and mid-line
  return. Undefined targets use `?UL`, empty RETURN uses `?RG`, and return
  stack overflow uses `?OM`; each stops the current RUN. Cases:
  `gosub_basic`, `gosub_midline_resume`, `gosub_nested`,
  `gosub_recursive`, `gosub_in_for`, `gosub_undefined`,
  `return_without_gosub`, `gosub_overflow`.
- **ELSE (Manual):** `IF condition THEN clause [ELSE clause]` chooses the
  THEN clause for a nonzero condition and the ELSE clause for zero. A clause
  may be a line number or one or more statements. In a nested one-line IF,
  ELSE pairs with the nearest unmatched THEN. These rules are from the NEC
  N88-日本語BASIC(86) MS-DOS版 6.0 manual; exact equivalence to the older ROM
  target remains to be confirmed. The current subset implements both
  branches, including line clauses, colon-separated statements, and nearest
  unmatched THEN pairing. Cases: `if_else_true`, `if_else_false`,
  `if_else_word_in_string`, `if_else_false_colon`, `if_else_false_line`,
  `if_else_nearest_nested`, `if_else_nested_false_outer`.

### 3.3 Tokenized programs and LIST

LIST decodes the supported specimen-derived token stream without executing
it. The current regression set covers counted spaces, TAB, names and suffixes,
line-reference tokens, function tokens, raw REM/DATA tails, apostrophe
comments, ESC K…ESC H string spans, and single/double MBF literal rendering.
The DISK-BASIC end marker is outside the current `cases.json` suite.
Case set: all `enc_*` cases and the LIST expectations in `hello`,
`rem_and_colon`, `list_for`, `list_if_goto`, and `gosub_basic`.

## 4. ROM cold start and interactive prompt

**Project splash (Subset):** the no-program cold-start path prints
`Copyright (C) 2026 @saitamanistan` after the version line and before the
available-memory line. This is project identification, not an emulated
N88-BASIC message. Cases: `cold_noprogram`, `repl_basic`, `repl_edit`,
`repl_bs`, `repl_err`, `repl_run_clears_variables`,
`repl_run_clears_previous_variables`, `repl_run_closes_com1`, `repl_str`,
and `repl_prog`.

Cold-start work-area and resident-system contracts are specified in
`../bios/minimal-boot.md` and `../bios/boot-sequence.md`. BASIC harness cases that exercise
those contracts are listed in `../../basic/tests/README.md`; their presence here
does not make boot behavior a language rule.

For the interactive prompt, the current subset's regression cases cover
line submission, numbered-line insert/replace/delete, LIST and RUN, direct
execution, backspace editing, lowercase keyword entry, variable persistence
between direct commands, RUN starting at an existing line, variable reset and
COM1 close on RUN, error return to `Ok`, and tokenized string/REM content.
These are local ROM subset contracts pending broader differential coverage.
Cases: `repl_basic`, `repl_edit`, `repl_bs`, `repl_err`,
`repl_run_clears_variables`, `repl_run_clears_previous_variables`,
`repl_run_starts_at_existing_line`,
`repl_run_missing_line_reports_subset_error`, `repl_run_closes_com1`,
`repl_str`, `repl_prog`.

## 5. Test and evidence index

`../../basic/tests/README.md` is the case-to-clause traceability matrix. Each test
must state an observable result and link it to this sheet or to a boot
specification. An output that merely matches the current implementation is
not sufficient evidence that the behavior matches N88-BASIC(86).


## 6. References

- NEC, *PC-9800 Series N88-日本語BASIC(86) (MS-DOS版) 6.0 Reference Manual*
  (1988), [Internet Archive scan and OCR](https://archive.org/details/NECPC9800N88BASIC86MSDOS6.0MSDOS1988).
  Used for language-level features and numeric type distinctions. The manual
  identifies the MS-DOS language as equivalent to or more capable than ROM
  N88-BASIC(86); ROM-specific differences remain subject to measurement.
- Sirius Systems, *BASIC-86 Reference Manual* (1982),
  [digitized manual](https://retronik.silicium.org/DOCUMENTS/Info/Sirius/Sirius%201%20BASIC-86%20Reference%20Manual%20%28Sirius%20Systems%201982%29.pdf).
  Its arithmetic-precedence table is treated only as a family-level candidate,
  not as proof of the N88-BASIC(86) ROM contract.
- Genuine tokenized program specimens, used locally to establish byte-level
  token encodings and LIST behavior. Specimens and ROM images are verification
  material and are not included in this repository.
- [N-series BASIC intermediate-language and numeric-format notes](https://www.antun.net/tips/p2v/nBasic.html),
  a secondary cross-dialect reference used only to identify numeric behaviors
  that need ROM-level confirmation.
- Project verification notes: `../../basic/STATUS.md`; executable tests:
  `../../basic/tests/cases.json`.

## Implementation record (reverse audit, 2026-12-06)

- **Type normalisation in the current build.** Any variable
  suffix other than `%`/`#` is normalised to `!`, and variable
  identity is the first two characters (`basic/src/core.c:222-225,
  328-329`). Section 3 above notes the two-character limit as a
  project limitation; the `%`/`#`-only type distinction in the
  current build was not recorded in `numeric-model.md`.

## Divergence note (reverse audit, 2026-12-06) — stale statements

Two statements above no longer describe the implementation at
main `d54ca4b`, and both are contradicted by newer sheets:

- Section 3.2's "the body executes at least once, including when
  the initial value is already beyond the limit" is the current
  code's behaviour, but `statements/for-next.md` records the
  measured genuine contract as skipping a zero-trip body and
  flags the in-tree build as deviating. (On the unmerged branch
  `basic/mismatch-fixes`, worktree state, the code is changed to
  skip — which makes this sheet contradict that branch's code
  instead. The sentence is stale in both directions.)
- The claims that the implementation's internal arithmetic uses
  32-bit float with double precision UNVERIFIED, and that a type
  suffix is ignored during evaluation, predate the double
  evaluator and `%`/`#` typing (`gfx_ext.c:711-753`,
  `core.c:222-285`).

Recorded as SPEC-internal divergences; the statements have not
been rewritten.
