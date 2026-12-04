# BASIC test suite

The JSON files under cases/ are the executable regression suite for the
in-tree ROM BASIC. They are grouped by feature; each newly added built-in
function has its own case file linked to the corresponding SPEC sheet.
Each case either supplies BASIC source and an expected `list`/`run` result, or
uses the real bank-head cold-start entry and asserts output, memory cells,
keyboard interaction, or resident-system call order. `make test` runs the CPU
harness and then builds the ROM banks and runs all source-backed execution
cases through virtual CAS2 loading and COM1 capture.

The behavioral authority is [`../../spec/basic/README.md`](../../spec/basic/README.md) for the language
subset and numeric boundary, and [`../../spec/bios/minimal-boot.md`](../../spec/bios/minimal-boot.md)
plus [`../../spec/bios/boot-sequence.md`](../../spec/bios/boot-sequence.md)
for boot contracts. [`../STATUS.md`](../STATUS.md) records implementation
milestones and verification history; it is not a substitute for a testable
contract.

## Case traceability

| Spec area | Cases | What the assertions establish |
|---|---|---|
| §3.1 expressions/output | `arith_precedence`, `arith_unary`, `int_division`, `single_arithmetic`, `single_real_variable`, `single_power`, `single_math_functions`, `single_math_function_edges`, `numeric_conversion_functions`, `single_exponent_print`, `print_separators`, `print_zone`, `mult_table`, `hello` | Integer/single-real arithmetic, powers, selected numeric functions, PRINT numeric formatting, strings, separators, zones and line endings |
| §3.1 assignment/statements | `var_assign`, `rem_and_colon`, `enc_apostrophe` | Assignment, zero-initialized variables, END, REM, colon, apostrophe comment |
| §3.2 GOTO/IF | `goto_forward`, `goto_backward_if`, `goto_undefined`, `if_then_stmt_true`, `if_then_stmt_false`, `if_then_stmts_colon`, `if_false_then_line`, `if_comparisons`, `if_bare_condition`, `if_else_true`, `if_else_false`, `if_else_word_in_string`, `if_else_false_colon`, `if_else_false_line`, `if_else_nearest_nested`, `if_else_nested_false_outer`, `list_if_goto`, `fizzbuzz_lite` | Line transfer, condition forms, THEN/ELSE statement and line clauses, string payload exclusion, nearest-THEN pairing, current error marker, combined control flow |
| §3.2 FOR/NEXT | `list_for`, `for_step`, `for_negative_step`, `for_initial_outside_limit`, `for_nested`, `next_no_name`, `for_step0_breakout`, `for_final_value`, `next_without_for`, `next_wrong_name` | Loop counting, initial out-of-range case, nesting, STEP, unnamed/named NEXT, final value, missing-frame errors |
| §3.2 GOSUB/RETURN | `gosub_basic`, `gosub_midline_resume`, `gosub_nested`, `gosub_recursive`, `gosub_in_for`, `gosub_undefined`, `return_without_gosub`, `gosub_overflow` | Call/return position, nesting/recursion, interaction with FOR, error markers and stack bound |
| §3.3 tokenized LIST | `enc_space_runs`, `enc_small_ints`, `enc_hex_const`, `enc_long_names`, `enc_dotted_name`, `enc_suffix_name`, `enc_string_name`, `enc_lineref_list`, `enc_functions`, `enc_func_stmt`, `enc_float_single`, `enc_float_double`, `enc_data`, `enc_apostrophe`, `enc_tab`, `enc_label`, plus LIST modes in `hello`, `rem_and_colon`, `list_for`, `list_if_goto`, `gosub_basic` | Specimen token encoding round-trip and detokenized line text; float cases assert LIST only, not evaluation |
| §4 cold start/handover | `cold_handover`, `cold_noprogram`, `cold_cells`, `cold_fallthrough` | Resident handover order, no-program path and project splash credit, published cells, and resident tokenized program path |
| §4 prompt/REPL | `repl_basic`, `repl_edit`, `repl_bs`, `repl_err`, `repl_vars`, `repl_str`, `repl_prog` | Prompt, edits, direct mode, persistent variables, errors, and tokenized program entry |
| §3 screen | `cls_text_default`, `cls_text_mode1` | Text screen clear, output cursor home, and same-line continuation |
| Serial file output | `serial_print_text_and_number` | COM1 OPEN, PRINT # text and numeric output, CLOSE; harness captures transmitted bytes separately from screen output |
| §3 built-in functions / PRINT control | `func_asc_first_character`, `func_chr_ascii`, `func_len_counts_bytes`, `func_left_basic`, `func_left_zero_and_overlength`, `func_mid_bounds`, `func_right_bounds`, `func_space_length`, `func_string_first_character`, `func_str_sign_format`, `func_val_radices_and_termination`, `func_oct_negative_word`, `func_hex_negative_word_length`, `func_mki_cvi_round_trip`, `func_mks_cvs_round_trip`, `func_mkd_cvd_round_trip`, `func_spc_print_control` | Manual-backed function results and selected boundaries; all are memory-injection-only expected-red cases until implemented |

The current suite has 104 case records and 118 CPU-harness assertions/modes.
The 17 new function cases run only through memory injection in the CPU harness;
the full-ROM bench continues to run its 84 source-backed `run` and `list`
modes through virtual CAS2 loading.
The six ELSE cases are specification-driven regressions for both branches,
line and statement clauses, colon-separated statements, nested pairing, and
token-like text inside strings.

## Completion target and current numeric gaps

The project test target is semantic coverage of every BASIC feature specified
for the target ROM, generation by generation. For each applicable statement,
operator, and built-in function, tests must cover accepted syntax and runtime
results; relevant boundary conditions, error behavior, and mode differences
also need cases. Tokenization or LIST round-trip coverage alone does not count
as execution coverage for a function.

| Area | Current execution coverage | Remaining work |
|---|---|---|
| Integer and single-real arithmetic | `+`, `-`, `*`, `/`, unary minus, parentheses, precedence, integer powers, MBF literal loading | MBF arithmetic, type-aware promotion, rounding/range, signed integer quotient and exact ROM error behavior |
| Numeric type conversions | `CINT`, `CSNG`, `CDBL` smoke cases | Type suffix storage and conversion precision/range; double-precision arithmetic is outside this ROM milestone |
| Built-in numeric functions | ABS, ATN, COS, EXP, FIX, INT, LOG, SGN, SIN, SQR, TAN | ROM differential accuracy, domains, boundaries, errors, and RND sequence/seed behavior |
| Other built-in functions | `CHR$`, `PEEK`, and `TIME$` appear in LIST/tokenization cases only | Runtime contracts and tests for each function applicable to the target ROM |

Function behavior enters the executable suite only after its expected results
are specified from primary documentation or measured against the reference
target. Unsupported or unmeasured behavior remains explicit work; it is not
counted as covered because its token can be listed.

## Evidence boundary

The suite proves the ROM image behaves as expected in the CPU harness for the
listed inputs. Token/list cases are based on genuine tokenized specimens;
other language expectations are labeled as subset behavior until supported
by the NEC manual or differential measurements. Passing these tests alone
does not establish full compatibility with the reference BASIC.

The qemu-pc98 integration runner [`../tools/qemu_prompt_check.sh`](../tools/qemu_prompt_check.sh)
boots the built BASIC ROM with an empty test disk, enters two tokenized
program lines that calculate `7/2`, `3-1`, `7/4`, and `9/3`, runs them,
and checks the displayed results and return to `Ok` in
text VRAM.

## ROM serial output bench

`tools/rom-serial-test.sh program.bas --expect expected.txt --output actual.txt`
boots the built ROM in the Unicorn bench, loads the numbered source from a
virtual CAS2 stream with `LOAD ...,R`, captures COM1 data-port bytes, writes
them to `actual.txt` and compares them byte-for-byte with `expected.txt`.
Build the ROM bank set first; Unicorn must be available in the selected
Python environment (`PC98_UNICORN_PYTHON` may select it).
`tools/test-serial.sh` runs the checked-in fixture after the ROM bank set has
been built and stores captured bytes in the temporary directory.
The complete ROM suite writes a serial capture for each `run` mode and a VRAM
screen capture for each `list` mode to the system temporary directory by
default. CLS cases assert the actual VRAM after clear.
