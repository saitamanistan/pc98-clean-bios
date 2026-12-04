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
contract, to be closed when the corresponding genuine error behaviour
below is measured.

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

No double-precision helpers are linked today: the evaluator reduces
double values to single precision ([`numeric-model.md`](numeric-model.md),
ROM implementation status). Whether the runtime must grow double
operations depends on the UNVERIFIED promotion rules below; it is an
open question, not a requirement of this sheet.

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
  (follows from the 24-bit mantissa). Beyond that the value rounds;
  the rounding mode is UNVERIFIED (part of the in-operation rounding
  question below). Plan: genuine probe of `PRINT (2^24+1)-2^24` and
  `PRINT (2^25+1)-2^25` style identities.
- **Double→single** on assignment rounds to 7 significant digits.
  MANUAL ([`numeric-model.md`](numeric-model.md)). Double→integer is
  UNVERIFIED (plan: genuine `A%=1.5D0`-form assignment and `CINT` of
  a double literal near the range edge).
- `INT` (floor) and `FIX` (truncate toward zero) are language
  functions with their own sheets ([`functions/int.md`](functions/int.md),
  [`functions/fix.md`](functions/fix.md), both MANUAL); they are not
  the runtime conversion above, and the runtime must not implement
  conversion as floor or truncation.

## Arithmetic edge behaviour

- **Real division by zero is a runtime error.** MANUAL: the manual
  documents division by zero and numeric overflow as runtime errors
  with recovery/saturation behaviour ([`numeric-model.md`](numeric-model.md)).
  The exact ROM error code, displayed text, the value left behind,
  and the continuation behaviour are UNVERIFIED. Plan: on the genuine
  ROM, run `PRINT 1/0`, `PRINT 0/0`, and `A=1/0` followed by
  `PRINT A`, in direct mode and in a program; record text, the
  `in <line>` form, and the leftover value. Until measured, the
  runtime must not substitute the IEEE result (+Inf).
- **`\` and `MOD` by zero** (after operand rounding): UNVERIFIED.
  Plan: genuine `PRINT 5\0` and `PRINT 5 MOD 0`.
- **Single-precision overflow** (result beyond ±1.70141E+38): an
  error per the manual statement above; exact text and whether any
  saturated value is left are UNVERIFIED. Plan: genuine
  `PRINT 1E38*10` and `PRINT 1E38+1E38`, direct and in a program.
- **Underflow** (result below the smallest positive MBF value):
  UNVERIFIED — flush to zero, a subnormal-style gradual result, and
  an error are all open. Plan: genuine `PRINT 1E-38/10` and repeated
  halving of the smallest printable magnitude.
- **Integer-typed overflow at the language level** (`32767+1`):
  whether the result promotes to single precision is part of the
  expression promotion rules, UNVERIFIED ([`numeric-model.md`](numeric-model.md)).
  Plan: genuine `PRINT 32767+1`, `PRINT -32768-1`, and
  `PRINT 32767*2`, checking both value and type-visible behaviour
  (for example assignment of the result to an integer variable).
- **Power** `^`: negative base with a fractional exponent, and
  `0^0`: UNVERIFIED. Plan: genuine `PRINT (-8)^(1/3)`,
  `PRINT 0^0`, `PRINT 0^-1`.

## Rounding inside operations

- Established: nothing about genuine MBF add/subtract/multiply/divide
  rounding is measured yet. The in-tree MBF *encode* path rounds the
  stored fraction to nearest (a +0.5 ulp bias in the encoder); that
  is an implementation fact about this tree's literal/output
  encoding, not a genuine-ROM measurement, and it does not settle
  arithmetic rounding.
- **UNVERIFIED**: whether genuine MBF arithmetic rounds to nearest,
  truncates, or mixes by operation, and how guard bits are handled.
  Plan: differential probes on the genuine ROM whose exact results
  sit on a half-ulp boundary — `PRINT (0.1+0.2)=0.3`,
  `PRINT (16777216+1)-16777216`, `PRINT (1/3)*3=1` — compared against
  candidate rounding modes computed offline; a small set of such
  identities separates round-to-nearest-even, round-half-away, and
  truncation.
- **Comparisons are exact**: no epsilon comparison is documented in
  the manual, so relations compare the runtime values exactly.
  Working rule from MANUAL silence; the `0.1+0.2` probe above also
  tests this against the genuine ROM.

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

## Deviations of the current (libgcc-based) build

Recorded from running [`../../basic/tests/cases/numeric-runtime.toml`](../../basic/tests/cases/numeric-runtime.toml)
against the current build; see that file for the cases. Deviations
are findings against this contract, not failures of the test run:
the affected cases are marked deferred with the deviation in their
reason until the runtime replacement (or a measured spec change)
closes them.

Measured 2026-12-05 by running the cases against the current build
(main `a61f288`, CPU harness; the packaged-ROM run skips deferred
cases identically):

| Case | Spec-expected (source) | Current build | Reading |
| --- | --- | --- | --- |
| `runtime_assignment_conversion_halves` | `3 4 5 -3 -4 -5 4 -4` (MEASURED) | `2.5 3.5 4.5 -2.5 -3.5 -4.5 3.7 -3.7` | The integer-array store performs no conversion at all: elements are plain float storage, so the measured genuine conversion is absent from the store path, not merely rounded differently. |
| `runtime_scalar_int_assignment_halves` | `3 -3 5` (MEASURED) | `2.5 -2.5 4.5` | Same absence for scalar `%` variables: the in-tree variable model ignores the type suffix for storage and keeps every scalar as float. |
| `runtime_cint_overflow` | `Overflow in 10` (MANUAL error name; display form pending measurement) | *(no output)* | `CINT` detects the range error internally (err flag) but the program-run path reports nothing: the run ends silently instead of printing the error. |
| `runtime_logical_operand_overflow` | `Overflow in 10` (MANUAL) | *(no output)* | Same silent exit for the logical-operand range error. |

Passing as specified on the current build: `CINT` itself implements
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


## Tests

[`../../basic/tests/cases/numeric-runtime.toml`](../../basic/tests/cases/numeric-runtime.toml)
pins the MEASURED and MANUAL rules above: the half-way conversion
cases (±2.5, ±3.5, ±4.5 and the measured 3.7/−3.7) through integer
array assignment, scalar integer assignment and `CINT`; logical
operand conversion and its range rule; 24-bit mantissa
representability identities that hold under any rounding mode.
Cases that pin UNVERIFIED behaviour (division by zero, overflow,
promotion, MBF rounding probes, double evaluation) are present but
deferred, each with its measurement plan in the reason.

## Evidence

- NEC *N88-BASIC(86) Reference Manual*: numeric types and conversions
  (§5.2–5.6, §6.2, §9), arithmetic (§10.1–10.6) — via
  [`numeric-model.md`](numeric-model.md) and [`expressions.md`](expressions.md).
- Genuine ROM measurement, NP2kai VX configuration, 2026-12-04:
  fractional→integer assignment conversion (halves away from zero),
  scalar/array identity — the DIM/array measurement note kept with
  the project notes.
- Current-build link map (`basic/basic.map`) for the operation
  inventory above.
