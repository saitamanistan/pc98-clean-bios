# BASIC test suite

For the FFT regressions, `cases/numeric-accuracy.toml` checks the MBF32
bytes from LOG through normalization and the guard-byte and exponent-gap
boundaries in inverse FFT subtraction. `cases/graphics/view.toml` checks
the SCREEN 3 line endpoints with POINT. To exercise the same backend as
the [demo comparison](../../../README_BASIC.md#fft-spectrum-comparison),
build the banks and run from the repository root:

```sh
make -C unicorn-harness/diff
PC98_BASIC_MACHINE=c .venv/bin/python unicorn-harness/basic/rom_test_suite.py
```

Use `rom_run` when the packaged ROM's COM1 capture has a different
expectation from the CPU harness's console `run` output.
Use `rom_screen_contains` for a console message, with optional
`rom_run` for any COM1 output expected before the message.

The TOML files under cases/ are the executable regression suite for the
in-tree ROM BASIC. They are grouped by feature; each newly added built-in
function has its own case file linked to the corresponding SPEC sheet.
Each `[[case]]` entry keeps BASIC source and expected output in multiline
strings so diffs show the actual program text. Python 3.11 or newer is required
for the standard-library `tomllib` parser.
Each case either supplies BASIC source and an expected `list`/`run` result, or
uses the real bank-head cold-start entry and asserts output, memory cells,
keyboard interaction, or resident-system call order. `make test` runs the CPU
harness and then builds the ROM banks and runs all source-backed execution
cases through virtual CAS2 loading and COM1 capture.

Both runners print cases under category headings. Top-level TOML files form
their own categories; cases under `cases/functions/` share the `functions`
category. The category comes from the case file location, so adding a case
does not require repeating category metadata in each `[[case]]` record.
The root `make test` matrix reports BASIC CPU-harness and full ROM runs as
separate category rows. Full ROM cases boot the packaged BIOS and BASIC banks;
the BIOS POST installs the interrupt vectors used by BASIC's machine layer.

The behavioral authority is [`../../spec/basic/README.md`](../../spec/basic/README.md) for the language
subset and numeric boundary, and [`../../spec/bios/minimal-boot.md`](../../spec/bios/minimal-boot.md)
plus [`../../spec/bios/boot-sequence.md`](../../spec/bios/boot-sequence.md)
for boot contracts. [`../STATUS.md`](../STATUS.md) records implementation
milestones and verification history, and [`../../docs/basic-compatibility.md`](../../docs/basic-compatibility.md)
tracks the latest genuine-ROM compatibility matrix; neither is a substitute
for a testable contract.

## Case traceability

| Spec area | Cases | What the assertions establish |
|---|---|---|
| §3.1 expressions/output | `arith_precedence`, `arith_unary`, `int_division`, `integer_division_and_mod_follow_manual_examples`, `numeric_relations_are_expression_values`, `string_relations`, `logical_operators_use_16_bit_masks`, `relation_and_logical_precedence`, `single_arithmetic`, `single_real_variable`, `single_power`, `single_math_functions`, `single_math_function_edges`, `numeric_conversion_functions`, `cint_fraction_threshold_and_range_edges`, `single_exponent_print`, `print_separators`, `print_zone`, `mult_table`, `hello` | Integer/single-real arithmetic, numeric and literal-string relations, 16-bit logical masks and precedence, integer division and MOD examples/precedence, powers, selected numeric functions, CINT positive half boundary and range endpoints, PRINT formatting, separators, zones and line endings |
| Numeric runtime contract ([`../../spec/basic/numeric-runtime.md`](../../spec/basic/numeric-runtime.md)) | `runtime_cint_negative_halves`, `runtime_mantissa_representability`, `runtime_logical_operand_conversion`, `runtime_integer_overflow_promotion`, `runtime_mbf_rounding_probe` active; the remaining 11 `runtime_*` cases deferred | MEASURED/MANUAL conversion rules through CINT and logical operands, 24-bit mantissa representability, integer promotion, exact comparison; deferred cases record current-build deviations (unconverted integer store paths, silent error exits, missing warning-plus-saturation paths for division by zero and arithmetic overflow, single-precision literal evaluation, double-to-single reduction, missing underflow flush) against behaviours measured on the genuine ROM on 2026-12-05 |
| Numeric accuracy ([`../../spec/basic/numeric-accuracy.md`](../../spec/basic/numeric-accuracy.md)) | `accuracy_trig_single_values`, `accuracy_sin_near_pi_fold`, `accuracy_trig_double_args_use_single_core`, `accuracy_add_ties_away_and_sticky`, `accuracy_mul_tie_and_div_nearest`, `accuracy_double_add_tie`, `accuracy_literal_pi_one_ulp_low`, `accuracy_division_flushes_before_floor`, `accuracy_floor_reached_by_add_sub_mul`, `mbf_int_to_single_conversion_tie`, `mbf_double_overflow_is_error`, `mbf_double_floor_flushes` (all deferred) | MEASURED genuine accuracy contract at PRINT precision: fitted-polynomial trig values, near-pi fold error, single-core evaluation of double arguments, ties-away rounding with sticky alignment, per-operation underflow flush points, integer-to-single conversion tie, double Overflow error and double floor; the deferred reasons record the current build's deviations (silent stop at SIN, ?SN on !-suffixed literal forms, ties-to-even in double addition and integer conversion, D-exponent literals dropped, double print form) |
| §3.1 assignment/statements | `var_assign`, `let_assignment`, `swap_numeric_variables`, `clear_resets_numeric_variables_and_rng`, `clear_accepts_size_arguments`, `clear_resets_default_types`, `poke_and_peek_with_def_seg`, `rem_and_colon`, `enc_apostrophe` | Bare and explicit LET assignment, scalar SWAP, CLEAR (with/without size arguments, resetting variables, RNG, and default types), DEF SEG, POKE/PEEK byte round-trip, zero-initialized variables, END, REM, colon, apostrophe comment |
| §3.2 GOTO/IF | `goto_forward`, `goto_backward_if`, `goto_undefined`, `if_then_stmt_true`, `if_then_stmt_false`, `if_then_stmts_colon`, `if_false_then_line`, `if_comparisons`, `if_bare_condition`, `if_else_true`, `if_else_false`, `if_else_word_in_string`, `if_else_false_colon`, `if_else_false_line`, `if_else_nearest_nested`, `if_else_nested_false_outer`, `list_if_goto`, `fizzbuzz_lite` | Line transfer, condition forms, THEN/ELSE statement and line clauses, string payload exclusion, nearest-THEN pairing, current error marker, combined control flow |
| §3.2 FOR/NEXT | `list_for`, `for_step`, `for_negative_step`, `for_initial_outside_limit`, `for_nested`, `next_no_name`, `for_step0_breakout`, `for_final_value`, `next_without_for`, `next_wrong_name` | Loop counting, initial out-of-range case, nesting, STEP, unnamed/named NEXT, final value, missing-frame errors |
| §3.2 GOSUB/RETURN | `gosub_basic`, `gosub_midline_resume`, `gosub_nested`, `gosub_recursive`, `gosub_in_for`, `gosub_undefined`, `return_without_gosub`, `gosub_overflow` | Call/return position, nesting/recursion, interaction with FOR, error markers and stack bound |
| §3.2 DATA/READ/RESTORE | `read_crosses_data_lines_and_statements`, `restore_restarts_at_first_data_item`, `restore_line_starts_at_named_data_line`, `read_signed_decimal_data_and_original_string`, `data_read_poly_colon_chain`, `data_read_exponent_notation` | DATA read order across lines and READ statements, signed decimal/exponent numeric parsing, raw text on string READ, and default/line-target RESTORE |
| §3.2 DIM | `dim_integer_array_initializes_and_reads_elements`, `dim_declares_multiple_integer_arrays`, `dim_integer_array_reads_multidimensional_subscripts`, `implicit_integer_array_uses_default_maximum`, `dim_integer_array_rejects_subscript_above_declared_maximum`, `implicit_integer_array_rejects_subscript_above_default_maximum` | Zero-based integer array initialization, indexed reads/writes, multiple declarations, multidimensional subscripts, default maximum, and rejection of indices above the supported bounds |
| §3.2 INPUT / serial input | `input_reads_numeric_value`, `input_reads_string_response`, `input_function_reads_keyboard_bytes_without_echo`, `serial_input_statement_reads_string_record`, `serial_input_statement_reads_numeric_field`, `serial_input_statement_skips_lf_after_cr`, `serial_input_function_returns_requested_bytes` | Keyboard numeric and string scalar input, un-echoed keyboard `INPUT$`, COM1 line records and numeric fields, CRLF record boundaries, and fixed-length `INPUT$` reads from the keyboard or COM1 |
| §3.3 tokenized LIST | `enc_space_runs`, `enc_small_ints`, `enc_hex_const`, `enc_long_names`, `enc_dotted_name`, `enc_suffix_name`, `enc_string_name`, `enc_lineref_list`, `enc_functions`, `enc_func_stmt`, `enc_float_single`, `enc_float_double`, `enc_data`, `enc_apostrophe`, `enc_tab`, `enc_label`, plus LIST modes in `hello`, `rem_and_colon`, `list_for`, `list_if_goto`, `gosub_basic` | Specimen token encoding round-trip and detokenized line text; float cases assert LIST only, not evaluation |
| §4 cold start/handover | `cold_handover`, `cold_noprogram`, `cold_noprogram_default_files`, `cold_cells`, `cold_fallthrough` | Resident handover order, no-program path, bare-Return default file count (`2`), published cells, and resident tokenized program path |
| Screen editor ([`../../spec/basic/editor.md`](../../spec/basic/editor.md)) | `editor_ctrl_u_deletes_typed_line`, `editor_del_at_end_is_noop`, `editor_input_bs_edits_value`, `editor_input_ctrl_u_clears_value` (failing against the current append-only readers, as specified), `editor_ctrl_e_at_end_is_noop`, `editor_ctrl_k_return_gathers_whole_line`, `editor_ctrl_x_return_gathers_whole_line` | Byte-stream-expressible editor semantics: CTRL+U line delete at the prompt and in INPUT, DEL-at-end no-op versus BS delete, CTRL+E no-op at end of line, Return gathering the whole line after CTRL+K/CTRL+X; cursor-key behaviours are specified in the sheet but cannot be staged in the queued-bytes model |
| §4 prompt/REPL | `repl_basic`, `repl_edit`, `repl_bs`, `repl_err`, `repl_run_clears_variables`, `repl_run_clears_previous_variables`, `repl_run_starts_at_existing_line`, `repl_run_starts_at_line_ten`, `repl_run_missing_line_reports_undefined_line`, `repl_run_closes_com1`, `repl_str`, `repl_prog` | Prompt, edits, direct mode, RUN line selection and missing-line error, variable reset and COM1 close, and tokenized program entry |
| §3 screen | `cls_text_default`, `cls_text_mode1` | Text screen clear, output cursor home, and same-line continuation |
| Serial file I/O | `serial_print_text_and_number`, `serial_input_statement_reads_string_record`, `serial_input_statement_reads_numeric_field`, `serial_input_statement_skips_lf_after_cr`, `serial_input_function_returns_requested_bytes` | COM1 OPEN, INPUT # string/numeric record reads, INPUT$ byte reads, PRINT # output, CLOSE; harness captures transmit output separately and injects receive bytes |
| Serial file input | `serial_input_reads_numeric_value`, `serial_input_reads_multiple_values`, `serial_input_quoted_string_with_comma`, `serial_line_input_preserves_commas_and_spaces` (all deferred) | COM1 INPUT # / LINE INPUT # receive path; deferred until the bench serial-input stub and the receive path exist (spec: statements/serial-input.md) |
| §3 built-in functions / PRINT control | `func_asc_first_character`, `func_chr_ascii`, `func_len_counts_bytes`, `func_left_basic`, `func_left_zero_and_overlength`, `func_mid_bounds`, `func_right_bounds`, `func_space_length`, `func_string_first_character`, `func_str_sign_format`, `func_val_radices_and_termination`, `func_oct_negative_word`, `func_hex_negative_word_length`, `func_mki_cvi_round_trip`, `func_mks_cvs_round_trip`, `func_mkd_cvd_round_trip`, `func_spc_print_control`, `func_tab_column_negative_and_width_wrap`, `func_peek_uses_def_seg`, `func_pos_reports_current_output_column`, `width_40_sets_pos_wrap_and_reports_column`, `func_rnd_sequence_controls`, `randomize_without_argument_prompts_for_seed` | Manual-backed smoke results and selected boundaries; TAB checks negative input and width wrap, POS checks 80/40-column wrap after WIDTH, PEEK uses injected CPU-harness memory, and RND/RANDOMIZE test range, bare-prompt input, and state |
| §3 graphics | `gfx_cls_graphics_clear`, `gfx_cls_both_clear`, `gfx_color_foreground_default`, `gfx_color_sets_border`, `gfx_draw_reports_syntax_error`, `gfx_line_horizontal_point_readback`, `gfx_line_omitted_start_uses_point`, `gfx_line_step_diagonal_and_endpoint`, `gfx_line_style_mask_repeats`, `gfx_line_rectangle_outline`, `gfx_line_filled_rectangle`, `gfx_line_bf_respects_viewport`, `gfx_pset_point_readback`, `gfx_point_statement_step`, `gfx_preset_clears_pixel`, `gfx_view_function_and_lp`, `gfx_view_fill_border_and_clip`, `gfx_view_cls_keeps_border`, `gfx_view_clips_line`, `gfx_view_rejects_degenerate_rectangle`, `gfx_window_maps_corners_and_queries`, `gfx_window_rejects_degenerate_bounds`, `gfx_window_scales_interior_points`, `gfx_circle_full_circle_extremes_and_lp`, `gfx_circle_quarter_arc`, `gfx_circle_sector_radius_line`, `gfx_circle_aspect_ratio`, `gfx_circle_aspect_ratio_vertical_major`, `gfx_screen_modes_set_graphics_bounds`, `gfx_screen_resets_view_window_and_lp`, `gfx_paint_fills_closed_outline`, `gfx_paint_start_on_border_is_unchanged`, `gfx_paint_outside_window_errors`, `gfx_circle_fills_interior_only_with_f` | CLS 2/3 viewport clearing, VIEW query/LP/fill/border/clipping and coordinate error, WINDOW bound query/corner mapping/interior scaling, full CIRCLE outline, quarter arc, negative-angle radius/sector, horizontal-major and vertical-major aspect ratios, SCREEN mode bounds and state reset, F fill with interior/exterior checks, PAINT within a closed outline and outside-window error, COLOR graphics foreground and border, DRAW syntax error (DISK BASIC only, out of ROM scope), solid/style LINE and B/BF rectangles, PSET/PRESET and POINT readback; run in the CPU harness |

The current suite has **409 active CPU-harness assertions/modes** (`0` failed).
Memory-only function, POKE/PEEK and keyboard/serial input cases run through the
CPU harness; they use injected memory or byte streams. The
latest full-ROM bench passed 147 source-backed `run` and
`list` modes through virtual CAS2 loading, including SCREEN and graphics cases.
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

For the ROM inventory denominator, current test-corpus size, first-pass
untested-word estimate, and handoff procedure, see the SPEC-side
[`coverage ledger`](../../spec/basic/coverage.md). Its word-level scan is a
presence check only; the case traceability below remains the authority for
what each assertion currently checks.

| Area | Current execution coverage | Remaining work |
|---|---|---|
| Integer and single-real arithmetic | `+`, `-`, `*`, `/`, `\`, `MOD`, `^`, unary minus, parentheses, precedence, numeric relations and aliases, 16-bit logical operators and precedence, MBF32/MBF64 arithmetic, negative half-value `CINT` ties, integer overflow promotion, and 44/44 genuine-ROM corpus parity | Deferred `runtime_*` and `accuracy_*` cases (unconverted integer store edge paths, warning-plus-saturation overflow/div-by-zero paths, exact per-operation underflow flush points) |
| Numeric type conversions | `CINT`, `CSNG`, `CDBL`, `%`/`!`/`#` literal/variable suffixes, `DEFINT`/`DEFDBL`/`DEFSTR`, 16-digit double-precision arithmetic and formatting, and full `MKD$`/`CVD` double precision | Deferred conversion/precision edge cases in `numeric-runtime.toml` and `numeric-accuracy.toml`; structural 53-bit IEEE vs 55-bit MBF double mantissa boundary on non-dyadic division |
| Built-in numeric functions | `ABS`, `ATN`, `COS`, `EXP`, `FIX`, `INT`, `LOG`, `POS` (80- and 40-column text), `SGN`, `SIN`, `SQR`, `TAN` (including bit-exact MBF32 trig cases), `RND` range, `RANDOMIZE` prompt, and state controls | Exact `RND` PRNG sequence (`UNVERIFIED`), deferred `accuracy_*` double-arg trig cases, and double-precision math functions (DISK BASIC only) |
| Other built-in functions | `ASC`, `CHR$`, `CVI`/`CVS`/`CVD`, `HEX$`, `INSTR`, `LEFT$`/`MID$`/`RIGHT$`, `LEN`, `MKI$`/`MKS$`/`MKD$`, `OCT$`, `SPACE$`, `STR$`, `STRING$`, `VAL`, `SPC`, `TAB`, `KLEN`/`KMID$`/`KTYPE`/`KEXT$`/`KINSTR`, string variables and `MID$` assignment; `PEEK` via synthetic CPU-harness memory | `TIME$`/`DATE$` and remaining ROM/DISK functions, full `PEEK` ROM memory map and `DEF SEG` defaults |
| Graphics commands | CLS 2/3 viewport clear, VIEW queries/fill/border and clipping, WINDOW bounds/corner mapping, full outline, quarter arc, sector/radius line, horizontal-major and vertical-major aspect ratios, F-filled CIRCLE, PAINT within a closed outline, COLOR foreground and border, solid/style LINE, B/BF rectangles, LINE STEP, PSET/PRESET and POINT readback/LP, SCREEN mode bounds and state reset, DRAW syntax error (DISK BASIC only, out of ROM scope) | CPU-harness coverage includes the listed behaviors. Remaining work includes COLOR text/background, tiled fills, SCREEN active/display pages, WINDOW edge clipping and non-integral mapping, and remaining graphics clipping/state behavior |

The BIOS services called by the in-tree BASIC, their SPEC links and the test
path for each call are tracked in [`bios-coverage.md`](bios-coverage.md).

Function behavior enters the executable suite only after its expected results
are specified from primary documentation or measured against the reference
target. Unsupported or unmeasured behavior remains explicit work; it is not
counted as covered because its token can be listed.

## Evidence boundary

The suite proves the ROM image behaves as expected in the CPU harness for the
listed inputs. Token/list cases are based on genuine tokenized specimens;
other language expectations are backed by the NEC manual and differential
measurements against the genuine PC-9821 ROM (`unicorn-harness/diff/run_unicorn_diff.py`
passes **44 / 44** corpus cases and `genuine_diff/test_recorded_serial.py` passes
**20 / 20** recorded transcripts; see [`../../docs/basic-compatibility.md`](../../docs/basic-compatibility.md)).

The qemu-pc98 integration runner [`../tools/qemu_prompt_check.sh`](../tools/qemu_prompt_check.sh)
boots the built BASIC ROM with an empty test disk, enters a program that uses
CLEAR, SCREEN, LINE, POINT, numeric arithmetic and RND, runs it, and checks
the displayed results and return to `Ok` in text VRAM.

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
