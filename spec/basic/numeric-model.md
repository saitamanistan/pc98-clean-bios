# Numeric model — N88-BASIC(86)

This sheet records the language contract in the NEC *N88-BASIC(86) Reference
Manual*. The manual covers both ROM and DISK BASIC; statements explicitly
marked DISK-only are not part of the ROM contract. Direct measurements against
the target ROM are still required before these manual rules become verified
ROM compatibility behavior.

## Numeric types and constants

| Type | Precision/range in the manual | Literal forms |
|---|---|---|
| Integer | −32768…32767 for decimal constants | Decimal; octal `&`/`&O`; hexadecimal `&H`; `%` suffix converts a real constant to integer by rounding |
| Single real | 7 significant digits; approximately ±1.70141E+38 | Decimal real; `!` suffix; `E` exponent |
| Double real | 16 significant digits; approximately ±1.701411834604692D+38 | `#` suffix; `D` exponent; 8 or more significant digits |

The reference ROM prints the single-precision value with MBF bytes
`36 C8 47 82` as `3.12159`. Widening the same value to double prints
`3.121594905853271`. Decimal formatting must distinguish this value from
the rounding boundary at `3.121595`.

Without a declaration, numeric values default to single precision. `%`, `!`,
and `#` identify integer, single-real, and double-real variables. `DEFINT` can
change the default variable type. The OCR transcription of the double range
and some glyphs is imperfect; exact endpoint behavior is not a ROM assertion.

The PC-9821 reference ROM classifies unsigned decimal literals by their
significant-digit count (genuine-diff rig, 2026-12-07): whole numbers of
seven or fewer digits are single (`1000000` prints `1E+06`), whole numbers
of eight or more digits are double (`16777216` is a double constant, so
`16777216 + 1` evaluates exactly to `16777217` and `V# = 16777217` prints
`16777217`). A trailing `#` or the `D` exponent forces double
(`1D6` prints `1000000`, `1D-17` prints `.00000000000000001`); a trailing
`!` forces single (`2.5!` prints `2.5`). Real constants with a decimal
point or `E` exponent are single (`V# = 0.1` stores the single value
widened, printing `.1000000014901161`).

The PC-9821 reference ROM evaluates hexadecimal and octal constants as
signed 16-bit integers. The measured forms include `&HFFFF` and `&177777`
(both -1), `&H8000` and `&O100000` (both -32768), and `&O77` (63).
The octal token is 0Bh followed by the 16-bit word in little-endian order;
LIST canonicalizes both octal prefixes to `&O`.

When a numeric value is assigned to an integer variable, including a `%`
array element, it rounds to the nearest integer, with halves away from zero:
`3.7` to `4`, `2.5` to `3`, `3.5` to `4`, `4.5` to `5`, `-2.5` to `-3`,
`-3.5` to `-4`, and `-3.7` to `-4`. Scalar integer variables convert
identically. This was measured against the genuine ROM on NP2kai's VX
configuration.

When a double value is mixed with single precision, the manual warns that
conversion to single precision can lose significant digits. Assigning a
double value to single precision rounds to 7 significant digits. The full
expression promotion and intermediate precision rules remain UNVERIFIED for
the ROM target.

The manual describes ordinary numeric processing as binary internally, with
decimal conversion on input/output. Its optional MS-DOS `/E:DECCAL` facility
uses a separate packed-decimal representation and is not the default ROM
arithmetic model.

## Arithmetic expressions

Arithmetic operands must be numeric. Parentheses override normal precedence.
The manual gives this precedence from highest to lowest:

1. Parenthesized expression
2. Function
3. Exponentiation `^`
4. Unary minus
5. Multiplication `*` and real division `/`
6. Integer quotient `\\`
7. Remainder `MOD`
8. Addition `+` and subtraction `-`

The manual's table also places relations, `NOT`, `AND`, `OR`, `XOR`, `EQV`,
and `IMP` in the overall expression precedence table; their contracts are in
[`expressions.md`](expressions.md). Associativity for operators of equal
precedence is UNVERIFIED in the ROM target.

`/` performs real division. `\\` and `MOD` first round each real operand to
the nearest integer, then calculate the integer quotient or remainder. The
manual's examples include `23.75\\5 = 4` and `13.3 MOD 4 = 1`.

The manual documents division by zero and numeric overflow as runtime errors
with recovery/saturation behavior. Exact ROM error codes, displayed text,
returned values, and continuation behavior are UNVERIFIED. The optional
DISK decimal-calculation mode is excluded.

## PRINT of numeric expressions

`PRINT` evaluates each expression and outputs its value. An omitted expression
list prints a newline. Each numeric value has a sign column: positive values
have a leading blank, negative values have `-`, and a trailing blank follows
the number. Commas advance to the next 14-character print zone; semicolons
and adjacent quoted strings continue immediately after the previous output.
A trailing comma or semicolon suppresses the newline. These are manual
language rules; exact ROM screen wrapping and control-character effects still
need measurement.

Single values are displayed in fixed notation when this can preserve up to 6
digits; double values similarly use fixed notation up to 16 digits. Otherwise
the manual describes exponent notation. The measured numeric-overflow output
uses an uppercase `E` exponent marker (see [`numeric-runtime.md`](numeric-runtime.md)).

The single-precision literal flush is MEASURED on the reference ROM
(2026-12-07, refined 2026-12-11): the flush happens at tokenize time
(the stored constant is the zero record, so `LIST` shows `0!`), and
depends on the decimal spelling / digit-exponent scaling:
- `2.9E-39`, `3E-39`, `3.0E-39`, `3.5E-39`, `3.9E-39`, `4E-39`, and
  4-digit `3.935E-39`–`3.940E-39` flush to `0`.
- `3.90E-39`–`3.95E-39`, `4.0E-39`, `4.00E-39`–`4.1E-39` survive.
- The flush of double literals (`1D-17` and smaller survive as doubles)
  is UNVERIFIED.

Two points of the number spelling are now MEASURED on the genuine ROM
(genuine-diff rig capture, 2026-12-05):

- **The exponent is written with at least two digits, zero-padded**:
  `3.6288E+06` (for 3628800), `3E+08` (for 30000×10000), `5E-39`. An
  exponent that already has two digits is unchanged (`1E+10`).
- **A value whose magnitude is below 1 prints no leading zero before the
  decimal point**: `.333333` (for 1/3), `-.75`, `.666667`,
  `.6666666666666667`.

The fixed/exponent switch points are MEASURED on the reference ROM
(2026-12-07, window probes). A single value prints fixed while its decimal
exponent is −7 or greater and smaller than +6 (`1E-7` → `.0000001`,
`1E-8` → `1E-08`, `1E6` → `1E+06`, `1E-6` → `.000001`). A double value
prints fixed while its decimal exponent is −17 or greater and smaller than
+16 (`1D-17` → `.00000000000000001`, `1D-18` → `1D-18`,
`1D+15` → `1000000000000000`, `1D16` → `1D+16`), and the double exponent
marker is `D` with the same sign column and two-digit rule
(`-1D+16` for a negative value). Doubles print 16 significant digits with
round-half-up of the stored value (`.12345678901234567#` prints
`.1234567890123457`).

Exact exponent switching thresholds beyond these windows and rounding edge
cases remain UNVERIFIED. If a number will not fit before the line ends, PRINT
starts it on the next line.

`PRINT USING`, `TAB`, `SPC`, file output, and printer output are not specified
by this initial console PRINT contract.

## ROM implementation status

The in-tree evaluator now evaluates MBF single and double literal records,
retains double precision through arithmetic and relations, and stores scalar
`#` variables as double values. Integer-token conversion is exact. Expressions
outside the double evaluator's supported arithmetic, relation, parenthesis,
and numeric-variable subset fall back to the single evaluator; double-valued
function and array expressions remain UNVERIFIED. Runtime arithmetic range,
exceptional values, and numerical agreement beyond the active measured cases
remain UNVERIFIED. The software elementary functions are approximations and
are not treated as bit-exact NEC ROM results. PRINT emits up to 6 significant
decimal digits for singles and 16 for doubles, follows the sign-column and
trailing-blank rule, and switches to exponent notation at the measured
windows above.

One precision boundary is structurally unresolved: the reference ROM keeps a
55-bit MBF double mantissa while the in-tree pipeline stores IEEE 53-bit
doubles. Non-dyadic double division can round differently in the last
printed digit (`1.5/2.25` prints `.6666666666666667` on the ROM and
`.6666666666666666` in-tree), and a double literal whose value sits exactly
on the lower fixed-window edge can cross it during the 55→53-bit load
(`1D-17`). These follow from the storage width, not from a fixable
rounding step; the affected corpus programs stay on the tracked-mismatch
list.
Token recognition and LIST serialization remain separate from runtime support.

## Genuine ROM code placement

The genuine ROM's expression-evaluation entry is BIOS-resident: it parses or
dispatches expression work and provides shared interpreter services. The MBF
arithmetic engine for ordinary operations (arithmetic, comparisons, and type
conversion) is in the BASIC bank. The BIOS also contains an optional 8087
kernel for selected elementary functions; that acceleration does not make the
BIOS the owner of ordinary numeric arithmetic. Transcendental functions can
use the BASIC software implementation, the 8087 kernel, or resident INT C6h
services depending on the function and configuration. Exact per-function
dispatch and 8087 availability remain UNVERIFIED here.

This placement summary comes from static analysis of the genuine ROM's call
paths. The BIOS entry is an evaluator/dispatcher, not the arithmetic engine.

## Evidence

Primary source: [NEC N88-BASIC(86) Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

- §5.2–5.6, printed pp. 12–14: integer, single, double constants and literal forms.
- §6.2 and §9, printed pp. 15–18: variable type suffixes, default types, conversions.
- §10.1–10.6, printed pp. 19–25: arithmetic, relations, logical operations,
  string comparisons, functions, and precedence.
- PRINT entry, printed pp. 124–125: console output and number formatting.
- §1 ROM/DISK distinction and function reference, printed p. 37: double-precision elementary functions are DISK-only.

See [`expressions.md`](expressions.md), [`statements/print.md`](statements/print.md), and
[`inventory.md`](inventory.md) for detailed contracts and evidence status.

## Implementation records (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b`; design
records of THIS implementation, not genuine measurements.

- **Double-evaluator trigger and bail set.** The extension-bank
  evaluator attempts double evaluation when a pre-scan of the
  token stream sees any 0x1F token, any `#`, or any 0xFF function
  token at all, or when any of the first 64 variables is
  `#`-typed (`basic/src/gfx_ext.c:718-740`). It then bails to the
  single evaluator for functions, arrays, string variables, `\`,
  MOD, logicals and chained relations (`gfx_ext.c:561-620,
  689-709, 744-753`). The "ROM implementation status" above says
  only that out-of-subset expressions fall back; the trigger set
  and bail conditions were not specified.
- **Double-path power restriction.** In the double evaluator,
  `^` accepts only integer exponents 0..127, computed by repeated
  multiplication; negative, fractional or >127 exponents set
  `error = -1` and silently fall back to the single-precision
  software power path (`gfx_ext.c:624-641`).
- **Formatter mode split.** The single PRINT format uses 6
  significant digits with the fixed/exponent switch at
  `exp10 >= -4 && exp10 < 6`, but STR$ passes a distinct mode
  (`is_double == 2`) that moves the low threshold to -7
  (`gfx_ext.c:276-340`; caller `core.c:725-740`). The MBF (LIST)
  format uses precision 7 (single) / 15 (double) with
  decimal-digit half-up rounding (`gfx_ext.c:189-275`). Neither
  the STR$ mode nor the 15-digit double LIST precision was
  recorded here or in `statements/print.md` / `statements/list.md`.

## Divergence note (reverse audit, 2026-12-06)

- **LIST exponent case for MBF literals.** The MBF formatter
  emits a lowercase `e` for the exponent (`gfx_ext.c:189-275`,
  final block). The measured record above writes the exponent
  marker uppercase (`3.6288E+06`), as does the manual and the
  PRINT formatter in the same file (`gfx_ext.c:330-339`). The
  LIST/MBF path diverges. Recorded; neither side changed.
