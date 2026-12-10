# Numeric runtime contract — N88-BASIC(86)

This sheet specifies the behaviour required of the in-house numeric
runtime that replaces the compiler runtime helpers (currently libgcc)
inside the BASIC image. It is the reference the replacement is judged
by.

**The correctness standard is genuine N88-BASIC(86) behaviour, not the
compiler runtime.** The owner ruled on 2026-12-05 that libgcc is only
the current implementation's accident: where libgcc (IEEE 754
single-precision semantics, as gcc-ia16 implements them) and genuine
BASIC behaviour disagree, genuine behaviour wins and the disagreement
is recorded, never silently inherited. Placement is not part of this
contract: the runtime may live in the BASIC bank or resident-side
behind the private resident table ([`../bios/resident-library.md`](../bios/resident-library.md));
only behaviour is specified here.

Every rule carries a source class:

- **MEASURED** — observed on the genuine ROM (NP2kai, VX
  configuration); the measurement note is cited.
- **MANUAL** — stated in the NEC *N88-BASIC(86) Reference Manual*.
- **UNVERIFIED** — not established; a one-line genuine-measurement
  plan is given. UNVERIFIED rules must not be filled in from IEEE or
  libgcc behaviour.

## Value model

| Type | Model | Source |
| --- | --- | --- |
| Integer | Signed 16-bit, −32768…32767 | MANUAL ([`numeric-model.md`](numeric-model.md)) |
| Single real | MBF 4-byte: 24-bit mantissa (23 stored fraction bits + hidden leading 1), 8-bit exponent (bias 129; exponent byte 0 encodes zero), sign in the top bit of the third byte. Range approximately ±1.70141E+38; 7 significant decimal digits | MANUAL (range/digits); format layout as established in-tree by the MBF encode/decode path and the [`functions/mks-string.md`](functions/mks-string.md) / [`functions/mkd-string.md`](functions/mkd-string.md) format facts |
| Double real | MBF 8-byte: 56-bit mantissa (55 stored fraction bits + hidden leading 1), the same 8-bit exponent field, so the range is the same as single (±1.701411834604692D+38) with 16 significant decimal digits | MANUAL |

Undeclared numeric values default to single precision (MANUAL).

The MBF formats have **no infinity or NaN encoding** in the BASIC
value model: the exponent byte is an ordinary biased exponent and 0
means zero. A runtime result that is an IEEE infinity or NaN bit
pattern is therefore by construction not a BASIC value; wherever the
current libgcc-based build produces one (for example `1/0` evaluating
to IEEE +Inf inside the evaluator), that is a deviation from this
contract: the genuine behaviour is measured below (warning plus
saturation), and the deviation is to be closed by the runtime
replacement.

## Operations the interpreter requires

Derived from the current sources and the link map of the shipped
BASIC image (`basic.map`); the gfx_ext image pulls the marked subset
as well.

Language-visible operations (judged by the BASIC rules in this sheet):

- Single-precision add, subtract, multiply, divide
  (today: `__addsf3`, `__subsf3`, `__mulsf3`, `__divsf3`).
- Single-precision comparisons (today: `__fpcmp_parts_f` and the
  eq/ne/lt/ge entry points built on it).
- Float→integer conversion, signed and unsigned
  (today: `__fixsfsi`, `__fixunssfsi`) — one conversion, used by
  integer assignment, `CINT`, logical-operand conversion, and the
  operand conversion of `\` and `MOD`.
- Integer→float conversion (today: the `_si_to_sf` family).
- The in-tree software elementary functions (SIN/COS/ATN/EXP/LOG/SQR
  and the power path) are built on the operations above; their
  accuracy is approximation, not bit-exact ROM equivalence
  ([`numeric-model.md`](numeric-model.md)), and is outside this
  contract except that they consume runtime arithmetic.

Compiler plumbing (no BASIC behaviour is involved; the contract is
exact implementation of the operation the C code requests):

- 32-bit integer divide/modulo, signed and unsigned
  (`__divsi3`, `__modsi3`, `__udivsi3`, `__umodsi3`), 32-bit shifts
  (`__ashlsi3`, `__lshrsi3`), count-leading-zeros (`__clzsi2`), and
  64-bit multiply/shift (`__muldi3`, `__lshrdi3`). These serve C
  `long` arithmetic in output conversion, MBF encode/decode, array
  indexing and graphics marshalling (gfx_ext links `__mulsf3` plus
  the integer helpers). Bit-exactness against the requested C
  operation is the whole contract here; this is the one place where
  matching the compiler's expectation is correct, precisely because
  no language semantics pass through these helpers.

Double precision is a genuine runtime requirement. The implementation
now evaluates MBF double literals and keeps double precision through
supported arithmetic, relations, and scalar `#` variables. Measured
examples include a double literal assigned to a single variable being
stored rounded to single (B=1.23456789D0 prints 1.23457), while the
comparison B=1.23456789 is false, and a double variable retaining
precision (A#=1.000000000000001# compares greater than 1). Double
function and array expressions remain outside the implemented subset.

## Conversion rules

- **Real→integer rounds to the nearest integer, halves away from
  zero**: 3.7→4, 2.5→3, 3.5→4, 4.5→5, −2.5→−3, −3.5→−4, −3.7→−4.
  MEASURED on the genuine ROM for assignment to integer array
  elements and to scalar integer variables, which convert
  identically (genuine DIM measurement note, 2026-12-04). The manual
  corroborates the rule for `CINT` (四捨五入, [`functions/cint.md`](functions/cint.md)).
  This is a single runtime conversion: assignment, `CINT`, logical
  operands and `\`/`MOD` operands all use it.
- **Range**: a converted result must fit −32768…32767; a value whose
  rounded result is outside raises `Overflow`. MANUAL
  ([`functions/cint.md`](functions/cint.md): range −32768…32767,
  outside raises `Overflow`; [`expressions.md`](expressions.md):
  logical operands outside the range cause overflow).
- **Integer→real**: integers with magnitude up to 2^24 are exact
  (follows from the 24-bit mantissa). Beyond that the value rounds to
  nearest, halves away from zero. MEASURED on the genuine ROM via
  single operands: with single variables A=16777216 and B=1,
  (A+B)−A = 2, i.e. the 25-bit result at the 2^24 boundary rounded
  to 16777218 (genuine numeric measurement note, 2026-12-05). The
  same identity written with literals evaluates at double precision
  and yields the exact value, so it does not test this conversion.
- **Double→single** on assignment rounds to 7 significant digits.
  MANUAL ([`numeric-model.md`](numeric-model.md)). **Double→integer**
  uses the same runtime conversion as single→integer. MEASURED on
  the genuine ROM: A%=1.5D0 stores 2, CINT(32767.4D0) = 32767, and
  CINT(32767.6D0) raises `Overflow` (genuine numeric measurement
  note, 2026-12-05).
- `INT` (floor) and `FIX` (truncate toward zero) are language
  functions with their own sheets ([`functions/int.md`](functions/int.md),
  [`functions/fix.md`](functions/fix.md), both MANUAL); they are not
  the runtime conversion above, and the runtime must not implement
  conversion as floor or truncation.

## Arithmetic edge behaviour

- **Real division by zero is not a halting error.** MEASURED on the
  genuine ROM (genuine numeric measurement note, 2026-12-05):
  `PRINT 1/0` and `PRINT 0/0` print the warning `/0` on its own
  line, the result saturates to the maximum single value (displayed
  ` 1.70141E+38`), and execution continues; in a program there is
  no `in <line>` form and the run does not stop. An assignment of
  such a result completes with the saturated value (A=5 followed by
  A=1/0 leaves A at the maximum). The runtime must not substitute
  the IEEE result (+Inf). **DISPUTED**: this sheet previously
  classified the behaviour as a runtime error on MANUAL grounds
  (the manual documents division by zero and numeric overflow as
  runtime errors with recovery/saturation behaviour,
  [`numeric-model.md`](numeric-model.md)); the measurement
  contradicts the error classification — the manual's
  recovery/saturation description is the part that matches. The
  sign of the saturated result for a negative dividend is
  UNVERIFIED (only the positive case was measured).
- **`\` and `MOD` by zero** (after operand rounding) raise
  `Division by Zero` in direct mode and `Division by Zero in
  <line>` in a program, which then stops. MEASURED on the genuine
  ROM (`PRINT 5\0`, `PRINT 5 MOD 0`, direct and in a program;
  genuine numeric measurement note, 2026-12-05). Note the capital
  Z, and the asymmetry with real division above.
- **Single-precision overflow** (result beyond ±1.70141E+38) is
  not a halting error. MEASURED on the genuine ROM: `PRINT 1E38*10`
  and `PRINT 1E38+1E38` print the warning `OV` on its own line, the
  result saturates to the maximum single value (displayed
  ` 1.70141E+38`), and execution continues, in a program as in
  direct mode. **DISPUTED**: as with division by zero above, the
  earlier expectation of a halting error came from the MANUAL
  statement; the measured behaviour is warning plus saturation.
  Only conversion overflow (to integer) is a halting `Overflow`
  error. The sign of the saturated result for a negative overflow
  is UNVERIFIED (only the positive case was measured).
- **Underflow** flushes silently to zero: no error and no warning.
  MEASURED on the genuine ROM: `PRINT 1E-38/10` and `PRINT 1E-39`
  both give 0. The smallest positive magnitude that can be stored
  lies in the 3–5E-39 decade (5E-39 stores and prints; 2.9E-39 is
  zero; the literal 3E-39 also reads as zero, a parser-boundary
  effect next to the format floor 2^-128 ≈ 2.94E-39). `FADD`/`FSUB`/
  `FMUL` produce normal results down to the format floor `2^-128`
  (biased exponent `0x01`) and flush below it. Division flushes
  earlier than storage: when pre-normalization `exp_a - exp_b + 128 <= 0`
  (before shifting if `mant_a < mant_b`), `FDIV` flushes to zero
  (`min-normal / 1` and `2^-100 / 2^28` both yield `0`, whereas
  `2^-100 * 2^-28` is nonzero). No gradual underflow exists in MBF.
- **Arithmetic rounding:** single-precision `FADD`, `FSUB`, `FMUL`,
  and double-precision `FADD` round to nearest, halves away from zero
  (MEASURED: `1# + 2^-56` rounds up to `1# + 2^-55`). Single-precision
  `FDIV` rounds to nearest (observed within ~`2^-45` granularity).
- **Integer-typed overflow at the language level promotes to
  single precision.** MEASURED on the genuine ROM: `32767+1` →
  32768, `-32768-1` → −32769, `32767*2` → 65534, and the promoted
  result compares as a real ((32767+1)>32767 is true). Converting
  the promoted result back into an integer variable is an ordinary
  conversion: A%=A%+1 with A%=32767 raises `Overflow` and leaves
  A% unchanged (genuine numeric measurement note, 2026-12-05).
  The conversion-overflow form and leftover rule: a conversion
  whose rounded result is outside −32768…32767 raises `Overflow`
  in direct mode and `Overflow in <line>` in a program, which then
  stops, and a failed conversion assignment leaves the target
  variable unchanged — MEASURED in the same session (CINT(40000),
  32768 AND 1, A%=1E10 after A%=42).
- **Power** `^`: MEASURED on the genuine ROM — a negative base
  with a fractional exponent raises `Illegal function call`
  (`PRINT (-8)^(1/3)`); `0^0` evaluates to 1; `0^-1` takes the
  division-by-zero path (warning `/0`, result saturated to
  ` 1.70141E+38`).

## Rounding inside operations

- Established: nothing about genuine MBF add/subtract/multiply/divide
  rounding is measured yet. The in-tree MBF *encode* path rounds the
  stored fraction to nearest (a +0.5 ulp bias in the encoder); that
  is an implementation fact about this tree's literal/output
  encoding, not a genuine-ROM measurement, and it does not settle
  arithmetic rounding.
- **Single-precision arithmetic rounds to nearest, halves away
  from zero.** MEASURED on the genuine ROM with single variables:
  (16777216+1)−16777216 = 2 and (8388608+0.5)−8388608 = 1 — both
  exact half-ulp ties resolving away from zero (the lower neighbour
  has the even mantissa in both cases), which excludes truncation
  and round-to-nearest-even, and shows the half-ulp information is
  not dropped. The rule is the same as the conversion rounding
  above. Literal expressions do not probe this: multi-digit
  literals are double constants and evaluate at double precision
  ((16777216+1)−16777216 with literals is exactly 1, and
  (1/3)*3=1 is true), so single rounding is observable only through
  single-typed operands.
- **Comparisons are exact**: no epsilon comparison is documented in
  the manual, so relations compare the runtime values exactly.
  Corroborated by MEASUREMENT on the genuine ROM: (0.1+0.2)=0.3 is
  true both with literals and with single variables G=0.1, H=0.2,
  and the stored single sum I=G+H equals the single literal 0.3.

## Output conversion (boundary of this contract)

Decimal output formatting — digit counts, the fixed/exponent
switching thresholds, sign column and trailing blank — is specified
in [`numeric-model.md`](numeric-model.md) and
[`statements/print.md`](statements/print.md), not here. The runtime
contract only requires that the value handed to the output path is
the unrounded runtime value: the runtime must not pre-round to
display precision. (The current display emits up to 6 significant
digits where the manual gives single precision 7; that is a recorded
display-layer subset gap in [`numeric-model.md`](numeric-model.md),
not a runtime rule.)

## Deviations observed in the pre-implementation build

Recorded from running [`../../basic/tests/cases/numeric-runtime.toml`](../../basic/tests/cases/numeric-runtime.toml)
against the then-current build; see that file for the cases. Deviations
are findings against this contract, not failures of the test run.

The tables below are the pre-implementation baseline recorded on
2026-12-05. The implementation has since changed for integer assignment
conversion, numeric error reporting, positive single overflow,
division-by-zero recovery, underflow flushing, single-operation tie
rounding, and double-precision evaluation. The observations below are
historical snapshots from before those changes.

Historical measurement from 2026-12-05 against build `a61f288`
(CPU harness; the packaged-ROM run skipped the cases deferred at that
time):

| Case | Spec-expected (source) | Build at measurement | Reading |
| --- | --- | --- | --- |
| `runtime_assignment_conversion_halves` | `3 4 5 -3 -4 -5 4 -4` (MEASURED) | `2.5 3.5 4.5 -2.5 -3.5 -4.5 3.7 -3.7` | The integer-array store performs no conversion at all: elements are plain float storage, so the measured genuine conversion is absent from the store path, not merely rounded differently. |
| `runtime_scalar_int_assignment_halves` | `3 -3 5` (MEASURED) | `2.5 -2.5 4.5` | Same absence for scalar `%` variables: the in-tree variable model ignores the type suffix for storage and keeps every scalar as float. |
| `runtime_cint_overflow` | `Overflow in 10` (MANUAL error name; display form measured 2026-12-05 and matching, genuine numeric measurement note) | *(no output)* | `CINT` detects the range error internally (err flag) but the program-run path reports nothing: the run ends silently instead of printing the error. |
| `runtime_logical_operand_overflow` | `Overflow in 10` (MANUAL) | *(no output)* | Same silent exit for the logical-operand range error. |

Passing as specified at that baseline: `CINT` itself implements
the measured conversion including negative halves
(`runtime_cint_negative_halves` passes), the 24-bit mantissa
representability identities hold (`runtime_mantissa_representability`),
and logical-operand conversion and in-range bit behaviour match
(`runtime_logical_operand_conversion`). The deviations are therefore
in the *store* and *error-reporting* paths around the conversion, not
in the conversion arithmetic itself — and none of them is caused by
libgcc semantics: the float helpers compute the values these cases
start from correctly. This is the evidence that the runtime
replacement must be judged by this sheet rather than by bit-equality
with libgcc: two of the four deviations would be invisible to a
libgcc differential test, because libgcc is not involved in either
path.

A second historical batch was recorded 2026-12-05, after genuine
numeric measurements closed the UNVERIFIED items above. The cases
pinning the measured behaviours were activated and run against the
then-current build; deviations were recorded in the case file.

| Case | Spec-expected (source) | Build at measurement | Reading |
| --- | --- | --- | --- |
| `runtime_division_by_zero_real` | `/0` warning, then ` 1.70141E+38 ` (MEASURED) | *(no output)* | 1/0 evaluates to IEEE +Inf inside the evaluator and the run ends silently; the genuine warning-plus-saturation path does not exist in the runtime. |
| `runtime_intdiv_by_zero` | `Division by Zero in 10` (MEASURED) | *(no output)* | Same silent exit for the integer zero divisor. |
| `runtime_mod_by_zero` | `Division by Zero in 10` (MEASURED) | *(no output)* | Same silent exit. |
| `runtime_single_overflow` | `OV` warning, then ` 1.70141E+38 ` (MEASURED) | *(no output)* | The overflowing product becomes IEEE +Inf and the run ends silently; no warning/saturation path. |
| `runtime_half_ulp_tie_probe` | ` 1 ` (MEASURED) | ` 0 ` | The in-tree evaluator computes the literal expression in single precision; the genuine evaluator evaluates multi-digit literals at double precision. |
| `runtime_double_precision_evaluation` | `-1 ` (MEASURED) | ` 0 ` | The in-tree evaluator reduces double to single on store; the genuine evaluator preserves double precision. |
| `runtime_underflow_probe` | ` 0 ` (MEASURED) | ` 1e-39 ` | The in-tree arithmetic keeps a subnormal-scale result instead of flushing underflow to zero. |

Passing as specified in this batch: integer promotion
(`runtime_integer_overflow_promotion`) and the exact-comparison
probe (`runtime_mbf_rounding_probe`).

Current verification after the implementation changes: the CPU harness
passes all 212 active cases, including `runtime_half_ulp_tie_probe` and
`runtime_double_precision_evaluation` (9 DRAW cases are skipped by the
configured build). The packaged-ROM suite passes all 159 active cases
with the same 9 DRAW skips. These results supersede the historical
“Current build” observations in the tables above.


## Differential-rig findings (2026-12-05)

The genuine-diff rig
([`../../basic/tests/genuine_diff/`](../../basic/tests/genuine_diff/))
runs corpus listings on the genuine interpreter and on the in-tree
build and diffs the PRINT output. Its first capture adds the following
MEASURED evidence:

- **Large-operand literal expressions** (corpus `ops_arith_lit`):
  `16777216 + 1`, `16777216 - 1`, `16777216 * 1`, `16777216 / 1` print
  `16777217`, `16777215`, `16777216`, `16777216` — distinct exact
  results in fixed notation, corroborating the double-precision
  literal evaluation described above; `123456789# + 3#`, `- 3#`,
  `* 3#`, `/ 3#` print `123456792`, `123456786`, `370370367`,
  `41152263`. The current build prints ` 1.67772E+7 ` for all four
  single forms. Pinned by the deferred case
  `runtime_literal_large_operand_ops`.
- **Warning lines reproduced mechanically**: the rig's genuine leg
  emits the `/0` and `OV` warning lines exactly as specified above
  (corpus `st11_divzero_real`, `st12_overflow_real`). In the rig's
  stub environment the genuine capture stops after the warning line,
  so the rig does not independently establish the continuation
  behaviour; that rule rests on the NP2kai measurement above. The
  truncation is a rig limitation, recorded here so the capture is not
  misread as a halting behaviour.
- **Underflow, verbatim** (corpus `st13_underflow`): `PRINT 3E-39`
  prints ` 0 ` — the literal flush of the Underflow rule; the current
  build prints ` 3E-39 ` (pinned by the deferred case
  `runtime_underflow_literal_flush`). `PRINT 5E-39` prints ` 5E-39 `
  and `PRINT 1E-30*1E-20` prints ` 0 `; the latter two match the
  current build.

## Differential-rig findings (2026-12-07, Unicorn serial-output sweep)

Full 33-case corpus comparison (`tools/unicorn_diff/run_unicorn_diff.py`,
COM1 serial output mode) between the genuine ROM and the current
in-tree build added the following MEASURED findings:

- **Negative real division by zero** (corpus `st11_divzero_real`): `-1/0`
  prints `-1.70141E+38` on the genuine ROM (signed saturation matching the
  dividend sign). The COM1 transcript contains the result without a warning
  line. Pinned by `runtime_division_by_zero_negative` and the recorded serial
  transcript.
- **Double-precision mixed/variable division and `CDBL`** (corpus
  `ops_arith_mix`, `ops_arith_var`, `ops_convert`): `14 / 3#` prints
  `4.666666666666667`, `2# / 3#` prints `.6666666666666667`, and
  `CDBL(16777216) + 1` prints `16777217` on the genuine ROM; the current
  build outputs single-rounded 6-digit values (`4.66667`, `.666667`,
  `1.67772E+07`). Pinned by the deferred cases
  `runtime_double_division_precision` and `runtime_cdbl_large_int_ops`.
- **Single-precision rounding/display** (corpus `mt05_pi`): at iteration 49
  of the Leibniz series the genuine ROM prints `PI 49 : 3.12159`, whereas
  the current build prints `PI 49 : 3.1216` (6-digit display rounding).

## Transcendental functions (`SIN`, `COS`, `TAN`, `ATN`)

MEASURED on the VX-generation genuine ROM (2026-12-07):

- **Shared single-precision core:** There is no separate double-precision
  trig implementation; double-precision arguments are rounded to single
  precision before evaluation, and the single-precision result is stored
  into the double with the low 4 bytes zero.
- **`SIN(x)`:**
  1. Save the sign of `x` and work on `|x|`.
  2. Range-reduce in double precision: `turns = |x| * (1/(2π))` using the
     double constant `0.15915494309189535` (MBF64 `15 44 4E 6E 83 F9 22 7E`),
     subtract the integer part of `turns` in double precision, and convert
     the fractional turn count `f ∈ [0, 1)` to single precision.
  3. Fold the quadrant in single precision: `f >= 0.75 -> g = f - 1`,
     `0.25 <= f < 0.75 -> g = 0.5 - f`, `f < 0.25 -> g = f`, so
     `g ∈ [-0.25, 0.25]`.
  4. Evaluate `g * P(g^2)` in single precision via Horner's method with
     the 6-term minimax polynomial (highest-degree first):
     `[-14.32685661315918, 41.99995803833008, -76.70365905761719, 81.605224609375, -41.34170150756836, 6.283185005187988]`.
  5. Restore the saved sign.
- **`COS(x)`:** Evaluates `SIN(x + π/2)` using single-precision addition
  with the single constant `π/2 = 1.5707963705062866` (MBF32 `DB 0F 49 81`).
- **`TAN(x)`:** Evaluates `SIN(x) / COS(x)` in single precision.
- **`ATN(x)`:**
  1. Save the sign of `x` and work on `|x|`.
  2. If `|x| >= 1`, replace `|x|` with `1.0 / |x|` in single precision and
     record that the reciprocal was taken.
  3. Evaluate `x * P(x^2)` in single precision via Horner's method with
     the 10-term minimax polynomial (highest-degree first):
     `[-0.0017039359081536531, 0.010485759936273098, -0.030318591743707657, 0.05702246353030205, -0.08343551307916641, 0.10929317772388458, -0.1425921767950058, 0.19997970759868622, -0.33333271741867065, 1.0]`.
  4. If the reciprocal was taken, replace the result with `π/2 - result`
     using the single constant `1.5707963705062866`.
  5. Restore the saved sign.

## Tests

[`../../basic/tests/cases/numeric-runtime.toml`](../../basic/tests/cases/numeric-runtime.toml)
pins the MEASURED and MANUAL rules above: the half-way conversion
cases (±2.5, ±3.5, ±4.5 and the measured 3.7/−3.7) through integer
array assignment, scalar integer assignment and `CINT`; logical
operand conversion and its range rule; 24-bit mantissa
representability identities that hold under any rounding mode.
The behaviours that were UNVERIFIED when this sheet was written
(division by zero, overflow, promotion, MBF rounding, double
evaluation, underflow, power edges) were measured on the genuine ROM
on 2026-12-05. Their cases are active where the implementation has
been verified; cases without implementations remain deferred or
UNVERIFIED as recorded above.

## Evidence

- NEC *N88-BASIC(86) Reference Manual*: numeric types and conversions
  (§5.2–5.6, §6.2, §9), arithmetic (§10.1–10.6) — via
  [`numeric-model.md`](numeric-model.md) and [`expressions.md`](expressions.md).
- Genuine ROM measurement, NP2kai VX configuration, 2026-12-04:
  fractional→integer assignment conversion (halves away from zero),
  scalar/array identity — the DIM/array measurement note kept with
  the project notes.
- Genuine ROM measurement, NP2kai VX configuration, 2026-12-05:
  numeric edge behaviour — real and integer division by zero,
  conversion and arithmetic overflow forms, integer promotion, MBF
  rounding ties, double evaluation, underflow, power edges — the
  genuine numeric measurement note kept with the project notes.
- Current-build link map (`basic/basic.map`) for the operation
  inventory above.

## Implementation records (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b` by a
code-to-SPEC reverse audit. These are design records of THIS
implementation, not genuine-ROM measurements; where a record
touches observable behaviour, genuine behaviour is UNVERIFIED
unless a measurement is cited above.

### Evaluator performance implementation

No sheet previously recorded that the evaluator has a dual
implementation or that benchmark instruction counts drive design.

- **Integer fast-path evaluator.** `expr()` first tries an integer
  evaluator (`try_int_expr` and its add/mul/idiv tail helpers and
  atom, partly hand assembly) and returns `(float)iv` on success
  (`basic/src/core.c:1421-1713`). The float evaluator above is the
  fallback.
- **Fast-path bail-out bounds.** Multiplication is attempted only
  if both operands are within +/-4095; integer division only
  within +/-32768; add/sub bails when a high-word guard
  `(hi+255) > 510` trips. A bail restores the token pointer and
  falls back to the float path, so the bounds are invisible in
  results — but they are arbitrary project choices, recorded here
  as design, not contract. (`core.c:1610-1658, 1694-1696`)
- **Fast-path operator subset.** `^` is rejected in the integer
  atom; logical operators 0xF8-0xFC force a bail; only a
  restricted single-relation form is taken, including a special
  0xF2-led form. (`core.c:1421-1460, 1670-1692`)
- **Caches and invalidation.** The evaluator keeps an 8-slot
  expression-result cache keyed by token-stream offset, a 64-slot
  variable cache (hash `(offset ^ (offset>>7)) & 63`), a 2-slot
  ELSE cache and a single-slot WHILE pairing; slots are
  single-entry with silent overwrite. `clear_caches()` runs only
  on CLEAR, RUN and line store. (`core.c:137-162, 340-344`, call
  sites `core.c:172, 494, 1994, 3278, 3283`)
- **Benchmark drivers.** Instruction count on two programs is a
  de-facto design constraint: the Mexican-hat bench
  (`basic/tools/bench_mexican_hat.py`, 1.5 G-instruction budget,
  per-phase counts) and the `mt01_primes` genuine-diff corpus
  program. No target or budget is asserted as a contract here;
  this records that the constraint exists and where it is
  measured.

### Representation

- **Lazy integer materialisation.** `%` variables and arrays keep
  a separate `int_value` plus `int_dirty` flag and sync to the
  float cell only on demand (`basic/src/basic_internal.h:11-19`;
  `core.c:229-262`). The conversion rules above specify behaviour
  only; the dual representation is an implementation choice.
- **Capacity constants (main bank).** MAXVAR 32, MAXARRAY 24,
  MAXDIMS 64, ARRAYCELLS 2816; string pool 1024 bytes, string
  variables 79 chars (`core.c:26-35, 134-135`). The extension
  bank's own copy uses ARRAY_CELLS 3072 (`gfx_ext.c:10-12`); the
  two values coexist in the build. (The `dim.md` in-tree note
  still quotes 3072 for the runtime as a whole — see the
  divergence note there.)

### In-house runtime internals

The Operations section above lists operation names for the single
runtime; the algorithms were not recorded, and the double runtime
was not inventoried at all.

- **`rsf_*` (single).** Arithmetic works on a 27-bit significand
  with guard/round/sticky bits, rounding up iff the guard bit is
  set; add/sub alignment is capped (`d > 27` reduces the operand
  to sticky-only); multiply folds low product bits into sticky;
  divide is a 28-iteration serial divider
  (`basic/src/rsf_arith.c:79-239`).
- **`rsf_pack` denormal band.** Results with
  `0x200000 <= frac < 0x800000` are returned as IEEE denormal
  encodings; only `frac < 0x200000` flushes to zero
  (`rsf_arith.c:79-102`). The file header's "flushes to zero below
  2^-128" does not state the retained band. The language layer
  separately flushes `< 2.94e-39` in `single_saturate`
  (`core.c:85-97`); the two floors are different and neither is a
  genuine measurement.
- **`rsf_conv` saturation values.** `__fixsfsi`: NaN -> 0, too
  large -> 0x7FFFFFFF, too small -> 0x80000000; `__fixunssfsi`:
  NaN -> 0, >= 2^32 -> 0xFFFFFFFF, negatives reinterpreted via the
  signed helper (`rsf_conv.c:5-23, 57-90`). C leaves these cases
  undefined, so the values are a project decision previously
  recorded only in a code comment.
- **NaN comparison codes.** In `rsf_cmp`/`rdf_cmp`, any NaN
  operand yields +1 for the eq/ne/lt/le family and -1 for the
  gt/ge family (`rsf_cmp.c:24-46`, `rdf_cmp.c:11-33`). The value
  model above excludes NaN as a BASIC value; this is the plumbing
  behaviour when an IEEE NaN reaches the helpers.
- **`rdf_*` (double) inventory and choices.** The shipped double
  runtime provides `__adddf3/__subdf3/__muldf3/__divdf3`, the
  `__eqdf2` comparison family, `__extendsfdf2`, `__truncdfsf2`,
  `__fixdfsi/__fixunsdfsi` and `__floatsidf`. Its choices,
  previously unrecorded: every result with exponent <= 0 flushes
  to signed zero (no gradual underflow, `rdf_arith.c:13-25`);
  add/multiply/divide round ties-to-even on the kept bit
  (`rdf_arith.c:83-90, 140-155, 186-196`); `__truncdfsf2` rounds
  ties-to-even in the normal path but truncates with no rounding
  in the denormal-shift path (`rdf_conv.c:55-87`);
  `__fixdfsi/__fixunsdfsi` have no NaN case (a NaN exponent falls
  into the saturation return, `rdf_conv.c:89-113`), unlike `rsf`;
  `__extendsfdf2` preserves a NaN payload shifted <<29
  (`rdf_conv.c:34-53`).
- **Integer helpers.** `__ashlsi3/__lshrsi3` are now C
  (`rint_shift.c`, commit 53f1654): a two-16-bit-word split so
  gcc-ia16 uses word shifts, count masked &31, an `n >= 16`
  single-word path. `__ashldi3/__lshrdi3/__muldi3` remain assembly
  (`rint_di.S`). Edge contracts, previously only in code headers:
  unsigned div-by-zero returns quotient all-ones and remainder =
  dividend and never traps (`rint_divu.S`); `__clzsi2(0) = 32` by
  a table-free bit scan (`rint_clz.S`); signed div/mod run via the
  unsigned core with the remainder taking the dividend's sign
  (`rint_divs.S`). The per-bank in-house-vs-libgcc inventory
  exists only in `basic/tests/libgcc-inventory.md` (a test
  document, not SPEC).

### Conversion and formatting implementation

- **MBF-double to IEEE-double decode rounding** is
  round-to-nearest-even: `mantissa = fraction>>3`, incremented
  when `(fraction&7) > 4 || ((fraction&7)==4 && (mantissa&1))`
  (`gfx_ext.c:527-551`). The layout rules above give no conversion
  rounding rule for this direction.
- **Exact-integer shortcut in the ext-bank binary op.** If both
  operands are exact integers < 2^23, word-sized operands
  (exponent <= 14) are added/subtracted in `long`, multiplied
  only if the exponent sum is <= 22; larger exact integers use
  the native float op directly, bypassing the rounding path
  below. (`gfx_ext.c:84-104`)
- **Double-intermediate rounding.** Single arithmetic via
  `numeric_round_operation` computes in C `double`, casts to
  `float`, then fixes exact half-ulp ties away from zero by
  comparing against the neighbouring floats (`gfx_ext.c:35-60`).
  The rule above ("rounds to nearest, halves away from zero") is
  implemented this way in the extension bank, and this function —
  not `rsf_*` — is what the language layer's `runtime_binary`
  calls (`core.c:99-103`).
- **Elementary-function approximations.** ATN: 6-term series
  after two range reductions; SIN: 5-term after a +/-2pi wrap;
  EXP: 14-term after an ln2 split; LOG: 10-term atanh series;
  SQR: 14 fixed Newton iterations; integer power by a linear
  loop (`gfx_ext.c:341-465`). Guards: TAN with |cos| < 1e-6
  errors (`core.c:1189`); EXP with x > 88 errors and x < -87
  returns 0 (`core.c:632-636`). The sheets above state only that
  the software functions are approximations, not bit-exact.

### Shipped gate map (code-derived, not a contract)

This sheet states that placement is not part of the contract.
For the record, the shipped runtime is reached through fixed far
gates: numeric op F000:3500, store-double F000:3800, format
F000:3A00, MBF codec F000:3DA0, math F000:02C2, double eval
F000:6452, kanji/DATA F000:7700 (`core.c:43-63` and call sites;
`basic/src/basic_internal.h:21-27`; `list.c:9-10, 37-45`). Since
2026-12-11 the kanji/DATA gate forwards through the bank
pager to the bank-2 extension module
(basic/src/kanji_ext.c, gate at F800:0000); the gate's
address and service contract are unchanged. These
addresses are implementation facts of the current build, recorded
so they are not mistaken for a specified interface.

## Divergence notes (reverse audit, 2026-12-06)

- **Negative / NaN saturation.** `single_saturate`
  (`core.c:85-97`) returns the value unchanged when the exponent
  field is 1..253 and saturates only on `value > max_single`
  (printing `OV`, returning +1.7014117e38f). A negative overflow,
  -Inf or NaN falls through and is returned as-is. This sheet's
  value model says an IEEE Inf/NaN bit pattern is by construction
  not a BASIC value, and its overflow rule is stated for the
  positive case (the negative sign is marked UNVERIFIED above).
  The code's pass-through is a behaviour no sheet states.
  Recorded as a divergence; neither side changed.
- **Real division-by-zero sign.** In `term()`, any `d == 0.0f`
  prints `/0` and sets the result to +1.7014117e38f regardless of
  the dividend's sign (`core.c:1248`). Above, the sign of the
  saturated result for a negative dividend is marked UNVERIFIED;
  the code has silently chosen +max. Recorded as a divergence in
  the weak sense (an UNVERIFIED point settled by the code without
  a measurement); neither side changed.
- **Integer-to-float tie direction in the helper.** `rsf_from_mag`
  rounds ties to even (`rsf_conv.c:92-117`), and its header states
  this is deliberate because no genuine measurement pins the tie
  direction for this conversion (`rsf_conv.c:20-23`). Above,
  integer-to-real conversion is specified as "rounds to nearest,
  halves away from zero", MEASURED on the genuine ROM. The code
  comment's mitigation (the language evaluator converts via
  double) is not in this sheet, and direct C-level callers of
  `__floatsisf/__floatunsisf` get ties-to-even. Recorded as a
  divergence; neither side changed.
- **`rdf` divide with an Inf operand.** `__divdf3` returns NaN
  whenever either operand's exponent is 0x7FF
  (`rdf_arith.c:159-172`), so finite/Inf yields NaN rather than
  0 and Inf/finite yields NaN rather than Inf. The plumbing
  paragraph above makes bit-exactness against the requested C
  operation the whole contract for compiler helpers; the add/mul
  paths in the same file do propagate Inf, making the divide path
  an outlier. Recorded as a divergence; neither side changed.
