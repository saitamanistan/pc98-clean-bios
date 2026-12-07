# Agent Handoff

Updated: 2026-12-07

## Current BASIC compatibility stage

2026-12-07, goal 1: ON ERROR GOTO, ERROR, ERR/ERL and RESUME now
execute through the normal program runner. The local genuine st17
transcript matches. Paired cases cover retry, RESUME 0, same-line
RESUME NEXT, a numbered resume target, disabled trapping, a second
error within the handler, missing handlers and a raised zero code.
The measured real/integer division and branch failures enter the
handler. The scanner and measured error strings are in BIOS bank 7
at F800:4014 and F800:401C. The packaged BASIC body is 65,370 bytes,
leaving 166 bytes in its executable window and 3,660 bytes after its
cold code in bank 7. Work and reference measurements were local.
The final full run passed 327 CPU and 268 packaged-ROM checks with
13 skips each. The genuine-ROM run matched 39 of 44 programs with
no runner errors, including mt05 and st17. The compound CVD probes
also matched independently. The five remaining corpus differences
are outside goals 5/7/1.

2026-12-07, goal 7: compound CVD now passes decoded double operands
to the double evaluator. The evaluator checks the surrounding grammar
before evaluating string operands to avoid evaluating them twice on a
fallback. Regression cases cover either side of an operator, repeated
calls and grouped precedence. The runtime single formatter moved to the
F800:400C gate. The packaged BASIC body is 65,084 bytes, leaving 452
bytes in the BASIC window and 4,980 bytes after the cold code in bank 7.
The full run passed 317 CPU and 258 packaged-ROM checks with 13 skips
each. The genuine comparison is 38/44, with six differences and no
runner errors. Use the bank bounds above when implementing goal 1.
The standalone
`basic_gfx_ext.bin` build has fixed-section overlaps, reproduced with
the parent commit in an isolated build directory. The packaged ROM uses
the linked BASIC image and does not require that standalone build.

2026-12-07, goal 5/7/1: mt05_pi now matches. At I=49 both ROMs
produced MBF bytes 36 C8 47 82, but only the clean formatter rounded
the displayed result up. Decimal scaling now takes place at double
precision. The full run passed 315 CPU and 256 packaged-ROM checks,
with 13 skips each. Live comparison is 38/44, with six mismatches
and no runner errors. The packaged BASIC body is 65,414 bytes,
leaving 122 bytes in its window and 10,182 bytes in bank 7.
This stage used the local WSL build and reference ROM only.

Next, preserve the exact CVD result across numeric operators, beginning
with the reproductions in `spec/basic/functions/mkd-string.md`.
Then implement the measured error-handler cases from `on-error-goto.md`
and `resume.md`. Both stages must verify packaged bank placement.

2026-12-07 continuation: stored numerical DEF FN definitions now support
multiple single-precision parameters, parameter shadowing, free-variable
lookup and redefinition. The same st17 comparison now reaches the handler
boundary: its first difference is expected `ERR: 11  140`, after the
complete FN and computed-branch output. The MBF double encode/decode
helpers were moved to fixed bank-7 gates F800:4004 and F800:4008 to keep the
production image within the BASIC window (65,260 bytes of code/data).
The current full run passed 314 CPU and 255 packaged-ROM checks with
13 skips each. Live comparison stayed at 37 matches and 7 differences
out of 44 with no runner errors.
The local genuine-ROM probes for the next stage are documented in
`spec/basic/statements/on-error-goto.md` and `resume.md`.

The local WSL build relocates PRINT USING numeric rendering to the existing
F800:4000 slot, packages it in BIOS bank 7, and maps it on both Unicorn
paths. The DEF-type and scalar SWAP changes are restored from the local
stash; the stash entries remain available. CDBL now reaches the double
evaluator. MKD$ preserves double digits and standalone CVD returns them;
compound CVD arithmetic is still open.

The packaged BASIC body is 64,616 bytes (920 bytes available). Cold
code occupies 5,616 bytes at F800:4000 with 10,752 bytes from its end
to the reset vector. `make -C basic test` completed with 0 failures
out of 310 CPU and 251 packaged checks, and 13 skips on each path.
The local genuine-ROM corpus reported 37 matches, 7 mismatches and
0 runner errors out of 44. The full st14 and st15 transcripts match.

Work and verification are local. Reference ROM files and FFT artifacts
stay outside tracked content. Next, measure and split st17 into separate
DEF FN and ON ERROR/ERR/ERL/RESUME contracts. Separately, distinguish
variable-name identity from typed-array representation in ed01 and st18.
The three double arithmetic transcripts still expose the MBF/IEEE
precision boundary. The mt05 pi case still differs in single formatting.

## Purpose and state

Clean-room PC-98 firmware. IDE POST primary-master IDENTIFY and INT 1Bh services are implemented: INITIALIZE, SENSE, extended SENSE, and 512-byte LBA/CHS PIO sector READ/WRITE for classes 00h/80h and unit 0. FORMAT and fixed-disk IPL are not implemented.

## Environment and authorization

Local repository work, builds, tests, and emulator verification are authorized. The Windows host currently has no native `ia16-elf-gcc`; WSL invocation returned `E_ACCESSDENIED`. QEMU-pc98 TCG was run from a verified temporary package. NP21W MCP checks use isolated profiles and cloned media. Do not add credentials, machine-specific paths, reference ROM bytes, or test disk images to distributable sources.

## Evidence

`spec/bios/spec-1b-ide.md` defines the current slice. `src/bios/ide.c` probes IDENTIFY with bounded waits, registers IDE classes after detection, returns geometry, and transfers sectors through ATA PIO. Eight IDE Unicorn cases now cover LBA/CHS boundary reads, mock-sector writes, invalid requests, ATA ERR, and stuck-BSY handling. The full core run matched all 66 declared expectations; the ATA ERR and stuck-BSY case also passed alone.

Read-only NP21W checks showed that project BIOS bytes were loaded at E8000h, but reset pointed to FD80:0000, INT 1Bh to FD80:A800, and the IDE class table to D800h; NP21W ran its HLE paths. QEMU-pc98 TCG did execute the project reset and IDE handler against a temporary raw copy of the supplied HDI payload: POST published the disk, AH=84h returned 512-byte sectors and QEMU geometry 203/16/63, and AH=06h returned sector 0 byte-for-byte. The temporary payload hash was unchanged. The committed `MB-IDE-READ` runner exists, but its GAS probe was not rebuilt in this Windows turn because the compiler is unavailable and WSL failed; an equivalent temporary probe passed earlier. The original HDI was untouched. DOS did not reach a verified prompt, and FORMAT target listing remains unverified; no formatting or HDI write was run.

## Next actions

1. Re-run `MB-IDE-READ` with a working gcc-ia16 toolchain, then fix any mismatch in the checked-in probe path.
2. Diagnose DOS startup under QEMU TCG and reach a DOS prompt.
3. Measure FORMAT's INT 1Bh calls and target-list requirements with cloned media; stop before any formatting command.

## BASIC cold-start checkpoint (2026-12-07)

The shared `.venv` had been left incomplete after a Windows-side `uv sync`
attempt; it was restored from WSL with Python 3.12.3, Unicorn 2.1.4, and the
remaining project dependencies. WSL provides `/usr/bin/ia16-elf-gcc` and
`make`. BASIC cold start had skipped the measured `Disk version` identifier
and the no-program files-count prompt. `spec/basic/repl.md` and
`basic/tests/cases/boot-repl.toml` now define/check that path, and
`basic/src/entry.c` implements it. `make -C basic test` passes: CPU harness
242 cases, 0 failures/32 skips; packaged ROM suite 187 cases, 0 failures/32
skips; helper Python tests 13/13; libgcc differential 11,072 cases with only
the 83 already documented rounding/underflow differences. BASIC test failures
from the cold-start gap are resolved.

The 2026-12-07 full Unicorn corpus rerun after a forced BASIC rebuild reproduced
18 matches, 20 mismatches and 0 runner errors. See the [comparison report](../basic-unicorn-comparison-2026-12-07.md).

The 20 mismatches are specified in [Measured BASIC compatibility regressions](../../spec/basic/unicorn-regressions.md). The separate recorded-serial test uses reference transcripts with the existing corpus and requires only the clean BASIC build. Use the focused TOML cases for individual fixes and this target for complete output checks.

The 2026-12-07 implementation pass fixed left-associative exponentiation
and the sign of real division-by-zero saturation. The recorded-serial test
now passes `st16_logic_bits` and `st11_divzero_real`, leaving 18 mismatches.
The division warning goes to the console, so the packaged COM1 cases use
`rom_run` expectations. Continue with the remaining P3 cases.

2026-12-07: The BASIC ROM console boot banner now omits `Disk version`
at the owner's request. The resident front-end work-area record and the
file-count prompt retain their contracts.

2026-12-07: String concatenation and variable-led string comparisons now
match the recorded `mt10_digits`, `st04_if`, and `st05_strings` transcripts.
The sine kernel folds into the central quadrant, and the focused `COS(1)`
case passes. The full `ops_funcs` transcript still differs. CPU harness
247 executed, zero failures, 27 skips. The original 20 recorded transcripts
now have 15 mismatches. The separate `edge/` live comparison remains at
1 match, 5 mismatches, zero runner errors.

The next loop pass added zero-trip FOR, ordinary multi-variable NEXT, and
leading-point fractions in the host tokenizer. Four FOR regression cases
failed before the change and passed afterward. The CPU harness passed 250
executed cases with 26 skips. Live comparison now matches `st01_for_next`
and `edge/ed02_for_while_flow`. The edge subset stands at 2 matches,
4 mismatches and zero runner errors. A zero-trip FOR whose closing NEXT
list also names an enclosing active loop still needs a regression and
continuation handling.

`OPTION BASE` now sets the lower bound for numeric arrays created by DIM
or first reference, including cached accesses. CLEAR and RUN reset the
option. The tests cover one-based bounds and duplicate declarations.
`make -C basic test` passed with 255 CPU cases and 197 ROM cases executed,
zero failures and 25 skips per suite. The genuine ROM and clean ROM match
the full `st07_option_base` transcript.

Standalone `RETURN` now reports `RETURN without GOSUB in <line>` for
stored programs. The paired cases cover the error and stopping after a
preceding PRINT. `make -C basic test` passed with 256 CPU cases and 198
packaged-ROM cases executed, zero failures and 24 skips per suite.
For the next numeric fix, the `mt09_poly` program first READs a decimal
fraction. The DATA scanner accepts only whole numbers today. The
reference literal probe also found that 3E-39 and 4E-39 print zero,
whereas 4.5E-39 and 5E-39 survive. The exact threshold is unverified.

The DATA scanner now classifies signed decimal fractions and converts them
with the existing decimal VAL implementation after checking the entire item.
READ into a string still copies the original item. The polynomial case failed
before the fix and passes both BASIC suites afterward. The signed decimal and
string preservation case passed separately on both suites after being added.
The standard run executed 257 CPU and 199 ROM cases with zero failures and
23 skips per suite. Exponent notation in DATA remains unverified.

The subsequent radix probe measured signed 16-bit hexadecimal and octal
evaluation, octal token 0Bh, and canonical LIST prefix `&O`. Both tokenizers,
the numeric evaluators, control scanners, and LIST now handle those forms.
For the next numeric fix, the complete `ops_funcs` transcript currently
differs only on `TAN(.5)`: .546303 versus .546302. The finer underflow
probe found nonmonotonic results across spellings (for example 4.4E-39
survives and 4.408E-39 flushes), so a single observed cutoff is insufficient.

The radix pass matched `edge/ed05_int_div_logic` live, bringing the full
corpus to 30 matches and 14 mismatches. The standard suite passed 261 CPU
and 202 ROM cases, with 23 skips per suite. A follow-up `TAN(.5)` regression
reproduced the final digit difference, and the cosine path now evaluates
the sine of the complementary angle directly. Afterward the standard
suite passed 262 CPU and 203 packaged-ROM cases, with 23 skips per suite.

For the outstanding `edge/ed04_string_funcs`, the reference accepted
`MID$(A$,2)="xy"` on `ABCDE`, producing `AxyDE`. Replacing from
position 4 with length 9 and source `WXYZ` produced `AxyWX`. Length
zero made no change. Start beyond the current length reported
`Illegal function call in 10`. The reference outputs for
`INSTR(5,"ABC","")`, `INSTR(4,"ABC","")`, `INSTR(1,"","")`,
and `INSTR(2,"ABAB","AB")` were 5, 4, 0, and 3.

The latest implementation adds MID$ assignment, INSTR, and whitespace
handling at the string-expression entry. The reference copies forward
when MID$ uses the same variable as source and destination. All five new
cases pass in the CPU and packaged ROM suites. The full standard run
passed 267 CPU and 208 packaged ROM cases, with 23 skips per suite.
The full live comparison is now 32 matches, 12 mismatches, and zero
runner errors out of 44 in 26.33 s. `edge/ed04_string_funcs`, `edge/ed06_print_using_math`, and
`ops/ops_convert` now match. Known remaining live mismatches are
intentionally tracked for the next implementation pass.
See the [continuation prompt](BASIC-COMPATIBILITY-PROMPT.md).

2026-12-07 (second pass): double-precision printing and literal typing
were implemented from window probes measured on the reference ROM. A
whole-number literal of seven or fewer digits is single and of eight or
more digits is double (`1000000` prints `1E+06`, `16777216 + 1` prints
exactly `16777217`); `#` and the `D` exponent force double, `!` forces
single, and `%` rounds a whole-number constant to integer type.
PRINT now formats doubles with 16 significant digits over the measured
fixed window (decimal exponent -17..+15) and the `D` exponent marker,
and singles keep the widened fixed window (-7..+5, so `1E-7` prints
`.0000001`). The double evaluation state no longer leaks across nested
expression evaluation (`INT(2.5#)` prints `2` again). One precision
boundary is structural: the ROM keeps a 55-bit MBF double mantissa and
the in-tree pipeline stores 53-bit IEEE doubles, so non-dyadic double
division can differ in the last printed digit (`1.5/2.25` on the ROM
prints `.6666666666666667`, in-tree `.6666666666666666`) and a literal
on the fixed-window edge can cross it during the 55->53-bit load. The
affected corpus programs (ops_arith_lit/mix/var) stay on the tracked
list for that reason. `spec/basic/numeric-model.md` records the
measured rules, `basic/tests/cases/double-precision.toml` carries the
paired cases, and `language.toml`'s `single_exponent_print` now asserts
the ROM-measured outputs. The standard suites pass 298 CPU and 239
packaged-ROM cases with zero failures and 24 skips. The live
comparison is 34 matches, 10 mismatches, zero runner errors out of 44,
and the recorded-serial failures dropped to nine. DRAW was measured for
the first time: the reference ROM reports `Feature not available in
<line>` in every mode, so a genuine VRAM differential for DRAW has
nothing to compare; `spec/basic/statements/draw.md` records it and the
DRAW cases stay deferred.

2026-12-07 (third pass): the subnormal single-literal flush boundary was
measured on the reference ROM - 3E-39, 3.5E-39 and 4E-39 print 0, 4.1E-39
and larger survive; the exact boundary in (4.0E-39, 4.1E-39] is
UNVERIFIED. The tokenizer now flushes those literals to the zero record
at tokenize time, `runtime_underflow_literal_flush` is un-deferred and
green, and the live comparison is 35 matches, 9 mismatches, zero runner
errors out of 44 (`st13_underflow` now matches). A DEF-type / SWAP
implementation stage (DEFINT/DEFDBL/DEFSTR ranges, type-default
resolution in read_name, string SWAP) was built and passes 303 CPU
cases but overflows the 64 KiB BASIC bank by about 950 bytes; the work
is held in a stash with the specs updated
(`spec/basic/statements/def-type.md`, `statements/swap.md`) and the
paired cases in `basic/tests/cases/deftype-swap.toml`. It un-blocks when
part of the extension surface is moved out of the BASIC bank (the BIOS
bank 7 has about 17 KB free - the owner approved moving low-usage
functions out via far call; note ia16-gcc ignores the `far` attribute on
functions, so the call sites need hand-written `lcall` wrappers).

2026-12-07: PRINT USING is implemented from 23 fresh one-line probe
programs measured against the reference ROM. The ROM string fields are
only `!` (first character) and `@` (whole string); `&` and a single
backslash print literally, `\\` is the numeric backslash field
(`\5` for 5), a string value in a numeric field reports
`Type mismatch in <line>`, and a format without any field reports
`Illegal function call in <line>`. Numeric fields cover `#`/`.` runs
with right justification, half-away-from-zero rounding, leading-zero
units, `$$`, `**` fill, a leading `+`, a trailing `-` (space when
positive), comma groups that survive overflow, `^^^^` exponent form,
the `%` overflow marker, and `_` escapes. The pattern repeats per
expression and stops at the first field without a value. The new
`spec/basic/statements/print-using.md` records the measured contract
and the manual deltas; `basic/tests/cases/print-using.toml` has the 18
paired cases. The standard run passed 285 CPU and 226 packaged ROM
cases with zero failures and 23 skips per suite. The live comparison is
now 33 matches, 11 mismatches, and zero runner errors out of 44 —
`edge/ed06_print_using_math` matches completely, and all 23 probes
match the reference ROM. The recorded-serial failures stay at the same
ten transcripts, unchanged. The remaining live mismatches are
`ed01_var_names_arrays`, `mt05_pi`, `ops_arith_lit`, `ops_arith_mix`,
`ops_arith_var`, `ops_convert`, `st13_underflow`, `st14_type_conv`,
`st15_deftype_swap`, `st17_on_err_fn`, and `st18_matrix_all_types`.
