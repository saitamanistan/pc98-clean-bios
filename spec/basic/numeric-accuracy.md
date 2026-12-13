# Numeric accuracy — N88-BASIC(86)

This sheet records the **measured accuracy contract** of the genuine
ROM's floating point: the transcendental algorithms (SIN/COS/TAN/ATN),
the rounding of the four arithmetic operations at the routine level,
the underflow flush points, and the overflow asymmetry between the
precisions. It is the accuracy companion to
[`numeric-model.md`](numeric-model.md) (types, literals, operators)
and [`numeric-runtime.md`](numeric-runtime.md) (the in-house runtime
contract); the format layout itself is recorded there and in
[`functions/mks-string.md`](functions/mks-string.md) /
[`functions/mkd-string.md`](functions/mkd-string.md).

**Method and status.** MEASURED on the genuine ROM (VX configuration,
the project's genuine-ROM bench) on 2026-12-07 by disassembly of the
BASIC bank plus byte-level result probes on the genuine differential
rig (`DEF SEG`/`VARPTR`/`PEEK` dumps of variable storage), except
where a section is dated 2026-12-08 (PRINT-level probes run while
verifying the cases below). An offline exact-arithmetic model of the
extracted algorithms reproduces every probed genuine result
bit-exactly (16/16 transcendental results, including the near-π
cases). INFERRED marks the few points that rest on the model plus
code structure rather than a dedicated probe. The cases are in
[`../../basic/tests/cases/numeric-accuracy.toml`](../../basic/tests/cases/numeric-accuracy.toml).

## SIN / COS / TAN

The transcendental functions are computed by the BASIC bank's own
software floating-point layer; there is no separate FPU path.
MEASURED.

### SIN

1. Take |x| (the sign is saved and restored at the end; SIN is odd).
2. Range reduction **in double precision**: turns = |x| × (1/(2π)),
   with the double constant 1/(2π) = 0.15915494309189532; the integer
   part of turns is split off and subtracted in double, leaving the
   fractional turn count f ∈ [0, 1).
3. f is converted to **single** precision.
4. Quadrant fold, in single precision:
   - f ≥ 0.75 → g = f − 1
   - 0.25 ≤ f < 0.75 → g = 0.5 − f
   - f < 0.25 → g = f

   so g ∈ [−0.25, 0.25] is the signed distance to the nearest
   multiple of 2π, in turns.
5. Result = g·P(g²), Horner evaluation, highest-degree coefficient
   first, with the 6-coefficient table below (stored values; the
   polynomial approximates sin(2πg)/g on g ∈ [0, 0.25]).

| MBF bytes | decimal |
|---|---|
| `CE3AE584` | −14.32685661315918 |
| `F5FF2786` | 41.99995803833008 |
| `46689987` | −76.70365905761719 |
| `E0352387` | 81.605224609375 |
| `E75DA586` | −41.34170150756836 |
| `DA0F4983` | 6.283185005187988 |

The coefficients are **fitted (minimax-style), not Taylor**: the
Taylor coefficients of sin(2πg)/g are 6.283185307179586,
−41.341702240399755, 81.60524927607504, −76.70585975306136,
42.058693944897634, −15.094642576822984, and the stored values
deviate increasingly toward the high-degree end. Evaluated in exact
arithmetic, the fitted polynomial's maximum |error| against sin(2πg)
on [0, 0.25] is 5.33e-08. Note the constant term is the
6.283185005187988 variant of 2π, one ulp below the 2π constant used
elsewhere (6.283185307179586's stored single).

**Observable consequence of the single-precision fold** (steps 3–4):
near odd multiples of π the result has absolute error up to
≈ 2^-25 × 2π ≈ 1.9e-07, because the turn fraction is quantized to
single precision before folding. MEASURED: SIN of the single just
below π (3.141592502593994), negated, gives −1.87254E-07 (true value
−1.50997E-07); SIN of the single just above π (3.1415927410125732)
gives a zero-exponent result whose stored mantissa bytes are nonzero
debris (a "dirty zero", see Underflow).

### COS

COS(x) = SIN(x + π/2), where the addition is a single-precision add
of the stored π/2 constant (1.5707963705062866), then control enters
the SIN core. MEASURED.

### TAN

TAN(x) = SIN(x) / COS(x), the two single results divided by the
single-precision divider. MEASURED.

## ATN

1. Take |x| (sign saved/restored; ATN is odd).
2. If |x| ≥ 1: replace x by 1.0/x (single-precision division) and
   remember to complement.
3. Result = x·P(x²), Horner evaluation, with the 10-coefficient
   table below (stored values; the polynomial approximates
   atan(x)/x on [0, 1]).
4. If the reciprocal was taken: result = π/2 − result.

| MBF bytes | decimal |
|---|---|
| `9A56DF77` | −0.0017039359081536531 |
| `77CC2B7A` | 0.010485759936273098 |
| `B25EF87B` | −0.030318591743707657 |
| `6390697C` | 0.05702246353030205 |
| `3DE0AA7D` | −0.08343551307916641 |
| `1AD55F7D` | 0.10929317772388458 |
| `AF03927E` | −0.1425921767950058 |
| `7BC74C7E` | 0.19997970759868622 |
| `96AAAA7F` | −0.33333271741867065 |
| `00000081` | 1.0 |

Again a fitted set, not Taylor (Taylor: (−1)^k/(2k+1) = 1, −1/3,
0.2, −1/7, 1/9, …; the top coefficient is −0.00170394 stored against
−1/19 = −0.05263158 Taylor). Maximum |error| of the fitted
polynomial against atan in exact arithmetic: 1.30e-08 on [0, 1].
MEASURED.

## Double-precision arguments to the transcendental functions

**There is no double-precision transcendental evaluation.** A
double argument is converted to single, the single core runs, and
the function returns a **single-precision (`!`)** result. MEASURED
(Unicorn genuine-ROM probes, 2026-12-08): `PRINT SIN(1#)`, `COS(1#)`,
`TAN(1#)`, `ATN(1#)`, `SQR(2#)`, `LOG(10#)`, `EXP(1#)` all print 6
significant digits (`.841471`, `.540302`, `1.55741`, `.785398`,
`1.41421`, `2.30259`, `2.71828`). When assigned to a double variable
(`R# = SIN(1#)`) or combined with a double (`SIN(1#) + 0#`), that
single-precision result is promoted to double with the low 4 bytes
zero. MEASURED (byte probes): for x ∈ {0.5, 1, 2, 10, 100}, `R# = SIN(x#)`
and `R# = ATN(x#)` all have low bytes `00000000` and high 4 bytes identical
to the single result; `R# = SIN(1.0000000001#)` is byte-identical to
`SIN(1)` — the argument itself is rounded to single before
evaluation. This refines the manual's precision wording on the
function sheets ([`functions/sin.md`](functions/sin.md) and
siblings): transcendental functions always return single precision
regardless of argument type.

One PRINT-level observation (MEASURED 2026-12-08): the double
formed by storing SIN(1)'s single result (stored value
0.8414709568023682) prints as `.8414708971977234`, exactly 2^-24
below the stored value, while the same decimal value parsed by
`VAL` (stored as a full double) prints correctly. The double
output conversion is therefore not exact for every stored double;
the mechanism is UNVERIFIED, and the stored bytes — not the printed
form — are the accuracy contract.

## Rounding of + − * /

MEASURED at the routine level with operand pairs whose exact
results land exactly on, just above, or just below a half-ulp
boundary of the result binade (operands built arithmetically;
result bytes recovered by probe):

| Operation | Rounding | Ties |
|---|---|---|
| add / subtract (single) | round-to-nearest | **away from zero** |
| multiply (single) | round-to-nearest | **away from zero** |
| divide (single) | round-to-nearest | exact ties impossible (below) |
| add (double) | round-to-nearest | **away from zero** |

- This is **not** IEEE 754 round-to-nearest-even: at an exact
  half-ulp tie the magnitude always increases, for positive and
  negative results alike (e.g. 1 + 2^-24 → 1 + 2^-23, where
  ties-to-even and truncation would both give 1.0).
- For addition, 1 + (2^-24 + 2^-47)
  rounds up and 1 + (2^-24 − 2^-47) rounds down to 1.0, so the
  sampled positive sums round to nearest. Opposite signs can instead
  produce a tie after alignment to an eight-bit guard field. MEASURED
  (2026-12-13): subtracting MBF32 6900FFFF from 1.5 gives 81400000,
  while subtracting 69010000 gives 813FFFFF. In FFT004's inverse
  transform, 7F47C5C1 minus 67008B02 remains 7F47C5C1. At an exponent
  gap of 25, the smaller input is ignored even at a power of two:
  82800000 plus 6927F344 stays 82800000 (FFT004 sample 56).
- Divide: exact half-ulp ties cannot occur for a quotient of two
  singles (a tie would require an odd factor ≥ 2^24+1 in the
  dividend significand's odd part, which is < 2^24 — INFERRED by
  arithmetic); near-tie probes MEASURED just above and just below
  the boundary confirm the divider resolves the true quotient at
  ≈2^-45 relative granularity.
- Multiply/divide in double precision: tie behaviour not isolated
  by dedicated probes; the SIN model (whose double range reduction
  assumes ties-away) is bit-exact at all 8 SIN test points
  including 100. INFERRED.

This confirms, at the routine level, the language-level summary in
[`numeric-runtime.md`](numeric-runtime.md) ("single-precision
arithmetic rounds to nearest, halves away from zero"), which that
sheet recorded from coarser probes; its "Rounding inside
operations" item — genuine arithmetic rounding not yet measured at
the routine level — is **resolved by this sheet**.

## Underflow

- **Flush to zero; no denormal (subnormal) values exist at either
  precision.** The format floor is the minimum normal 2^-128
  ≈ 2.93874E-39 (exponent byte 0x01, zero mantissa); an exponent
  byte of 0 *is* zero. MEASURED.
- The double format shares the single format's 8-bit exponent
  field, so the floor (and the ceiling, ≈1.70141E+38) is the same
  at both precisions; doubles buy precision, not range. MEASURED.
- **The flush point differs by operation.** MEASURED:
  - add / subtract / multiply flush only when the normalized
    exponent byte would be 0, and do produce minimum-normal
    results: 2^-100 × 2^-28 = 2^-128; 2^-127 − 2^-128 = 2^-128;
    2^-128 × 1.5 is stored (exponent byte 1, mantissa 0x400000);
    2^-128 × 0.5 flushes to zero.
  - **divide flushes early**: the divider checks the
    pre-normalization exponent (exp_a − exp_b + 128) and returns
    zero when it is 0, before normalization could raise the
    exponent into the representable range. Measured consequences:
    2^-100 / 2^28 = 0 although the product form gives 2^-128;
    **minimum-normal / 1 = 0**; the repeated-halving chain
    1, 2^-1, … has 2^-127 as its last nonzero value. Division can
    still return exponent-byte-1 results when the pre-check
    passes (2^-99 / (3·2^27) = 3.91831E-39).
- This **resolves** the UNVERIFIED item in
  [`numeric-runtime.md`](numeric-runtime.md) — whether
  add/subtract/multiply flush at the same point as division near
  the floor: **they do not**. The same mechanism explains that
  sheet's recorded observation that 1E-38/2 is 0 although the
  mathematical result 5E-39 is storable.
- **Dirty zero**: flushed results and out-of-range parses can be
  stored with exponent byte 0 but nonzero mantissa bytes (e.g.
  SIN of the single just above π; `VAL("1D-300")`). Every reader
  treats exponent byte 0 as zero (PRINT shows 0); the mantissa
  bytes are computation debris, not a subnormal encoding.
  MEASURED.

## Overflow: the two precisions differ

- **Single**: not a halting error — the warning `OV` is printed,
  the result saturates to the maximum single value (displayed
  ` 1.70141E+38`), and execution continues. MEASURED
  ([`numeric-runtime.md`](numeric-runtime.md), 2026-12-05).
- **Double**: a halting **`Overflow` error (ERR 6)**, trappable by
  `ON ERROR GOTO`; untrapped, the run stops after the `OV`
  display and no value is produced — there is no saturation.
  MEASURED 2026-12-08 on the genuine rig: `R#=VAL("1D38")*10`
  under a trap reports `TRAP 6` at that line; untrapped, neither
  the value nor any following statement prints. The same holds
  for an out-of-range double parse (`VAL("1D39")`).

## Literal (tokenize-time) conversion

- The program literal `3.1415927` with the single suffix
  tokenizes to the single 3.141592502593994 — **one ulp below**
  the correctly rounded single 3.1415927410125732, which is what
  `VAL("3.1415927")` produces (double parse, then conversion).
  The tokenizer's direct decimal→single conversion is therefore
  not correctly rounded for this input, while the double path is.
  MEASURED (single case; not a general proof about the
  tokenizer).
- The tokenize-time underflow flush boundary inside the 3–5E-39
  decade remains **UNVERIFIED**: the bracket (4.0E-39, 4.1E-39]
  stands. Attempts to pin it further were blocked by the genuine
  LIST respelling of long literals on the bench.

## MBF only — IEEE 754 is not used

The genuine BASIC's floating point is **MBF (Microsoft Binary
Format) only**. Storage, arithmetic and conversions are MBF at
both precisions; IEEE 754 is not used anywhere in the genuine
BASIC. The discriminating properties, all MEASURED above or in
[`numeric-runtime.md`](numeric-runtime.md):

- The exponent is the 8-bit field of the layout recorded in
  [`numeric-runtime.md`](numeric-runtime.md), and **exponent
  byte 0 means zero itself** —
  there is no separate sign-and-magnitude zero encoding to
  consult, and no encoding space reserved for special values.
- **No Inf, no NaN**: the format has no special encodings;
  division by zero and overflow are handled by the warning /
  saturation / error rules above, never by a special value.
- **No denormals**: below 2^-128 the value is zero (see
  Underflow); an IEEE single would keep denormal values down to
  ≈1.4E-45, an IEEE double to ≈4.9E-324.
- **Ties away from zero**, not IEEE ties-to-even (see Rounding).
- **The double shares the single's exponent range**: maximum
  ≈1.70141E+38 and minimum normal ≈2.93874E-39 at both
  precisions, where an IEEE double would reach ≈1.8E+308. A
  double context value beyond ≈1.7E+38 is an MBF Overflow error
  (see Overflow), not a representable number.

**Implementation note (not part of the genuine contract).** The
in-tree `rsf`/`rdf` runtimes compute internally in IEEE 754 and
convert at the MBF boundary; that dual representation is an
implementation artifact of this tree, not the specification, and
this sheet does not propose changing it. Known boundary
divergences, recorded by the 2026-12-06 code→SPEC audit (see the
audit sections of [`numeric-runtime.md`](numeric-runtime.md)):

- the `rsf` MBF→IEEE conversion rounds ties-to-even where the
  genuine conversion rounds away from zero;
- integer→real tie handling in the `rsf` helpers likewise follows
  the IEEE rule, not the measured genuine rule (the case
  `mbf_int_to_single_conversion_tie` pins the genuine side);
- `rdf` division can return NaN for Inf operands — a state the
  genuine value model cannot represent at all;
- `CSNG` never raises `Overflow`;
- `CDBL` does not actually widen a single to a double.

## EXP

MEASURED on the genuine ROM (Unicorn `VARPTR`/`PEEK` byte probes and ROM
confirmation, 2026-12-08, 2,189/2,189 bit-exact points):

1. **Range reduction:** `s = FMUL(x, LOG2E_S)` in single MBF arithmetic, where
   `LOG2E_S` is `0x8138AA3B` (`bytes 3B AA 38 81`, MBF32 nearest to `log2(e)`).
2. **Pre-checks on `s`'s exponent byte `E_s`:**
   - `E_s >= 0x88` (`|s| >= 128`): if `s > 0`, raise Overflow (`ERR 6`);
     if `s < 0`, return `s` with its exponent byte zeroed (`0`).
   - `E_s <= 0x68` (`|s| < 2^-24`): return `1.0` (`0x81000000`).
3. **Floor split:** `n = floor(s)` (`INT(s)` semantics, also for negative `s`).
   If `(uint8_t)(n + 0x81) == 0` (`n == 127`), raise Overflow (`ERR 6`).
   Otherwise `f = s - n` in `[0, 1)`.
4. **Core polynomial:** degree-6 Horner in `f` using single MBF32 `FMUL`/`FADD`
   (ties away from zero) with coefficients (highest degree first):
   `0x7459887C`, `0x772697E0`, `0x7A1E1DC4`, `0x7C63505E`, `0x7E75FE1A`,
   `0x80317218` (`LN2_S`), `0x81000000` (`1.0`).
5. **Scaling:** `FMUL` by pure power of two `2^n` (exponent byte `n + 0x81`,
   mantissa `0`). Double arguments convert to single before evaluation and
   zero-extend the low 4 bytes.
6. **Overflow threshold:** `0x87300F33` (`88.029686`) returns `0xFF7F82A8`;
   `0x87300F34` (`88.029694`) raises Overflow (`ERR 6`).

## LOG and FFT normalization

MEASURED (Unicorn, genuine ROM, 2026-12-13, FFT001 bin 4). With single
`X = 80:10:05:88` (MKS$ byte order), `LOG(X)` gives `B5:81:1C:83`,
`X^2` gives `49:54:0A:8F`, and `SQR(X^2)` gives `7F:10:05:88`.
Both the normalized imaginary component and the spectral power are
`01:00:00:81`. Thus `INT((1-D2)*128)` is -1. See
`accuracy_fft_peak_log_normalization`.

The independent implementation reduces x to m × 2^e with 0.5 ≤ m < 1.
For m below 15/16 it uses center c = 53/64. Otherwise c = 2659/4096.
These dyadic centers were selected by comparing candidate series against
measured BASIC outputs. With z = (m − c)/(m + c), sum the odd terms
z^k/k through k = 21. Divide twice the sum by ln(2), add the rounded
log2(c), add e, and multiply by ln(2), rounding each operation to MBF32.

The [boundary probe](../../bios/basic/examples/log_boundary.bas) writes
three MKS$ values per input pair over COM1. The [65 measured rows](../../bios/basic/examples/log_boundary_genuine.csv)
cover offsets −32 through +32 ULP around both FFT samples. In FFT005 the
first normalization maximum and all 512 integer intensity coordinates
match. The underlying squared intensities differ at 200 points.

## SQR and power (^)

MEASURED on the genuine ROM (Unicorn `MKS$` byte probes, 2026-12-08):

- `SQR(M)` evaluates via `EXP(0.5 * LOG(M))` (identical to `M ^ 0.5`),
  not via an exact Newton-Raphson square root. For `X = -1.9238795`
  (`B0:41:F6:81`) and `M = X * X` (`4F:E2:6C:82`), `SQR(M)`, `M ^ 0.5`,
  and `EXP(0.5 * LOG(M))` all produce `B1:41:76:81` (whereas exact
  square root rounds to `B0:41:76:81`).
- Non-zero power `X ^ Y` (including integer exponents such as `X ^ 2`)
  evaluates via `EXP(Y * LOG(|X|))`, negating the result when `X < 0`
  and `Y` is an odd integer. For `X = -1.9238795` (`B0:41:F6:81`),
  `X ^ 2` produces `50:E2:6C:82` (1 ulp above `X * X = 4F:E2:6C:82`).

## Tests

[`../../basic/tests/cases/numeric-accuracy.toml`](../../basic/tests/cases/numeric-accuracy.toml)
pins this sheet at PRINT precision, using subtraction/amplification
and comparison forms so that one-ulp differences are visible in
printed output: `accuracy_trig_single_values`,
`accuracy_sin_near_pi_fold`,
`accuracy_trig_double_args_use_single_core`,
`accuracy_add_ties_away_and_sticky`,
`accuracy_mul_tie_and_div_nearest`, `accuracy_double_add_tie`,
`accuracy_literal_pi_one_ulp_low`,
`accuracy_division_flushes_before_floor`,
`accuracy_floor_reached_by_add_sub_mul`,
`mbf_int_to_single_conversion_tie`,
`mbf_double_overflow_is_error`, `mbf_double_floor_flushes`.
Byte-exact pins for the transcendental results and the rounding
boundaries are the 2026-12-07 probe set behind this sheet's
MEASURED claims.
