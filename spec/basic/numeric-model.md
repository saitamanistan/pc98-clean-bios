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

Without a declaration, numeric values default to single precision. `%`, `!`,
and `#` identify integer, single-real, and double-real variables. `DEFINT` can
change the default variable type. The OCR transcription of the double range
and some glyphs is imperfect; exact endpoint behavior is not a ROM assertion.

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
and `IMP` in the overall expression precedence table; their details are
outside this arithmetic sheet. Associativity for operators of equal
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
the manual describes exponent notation. Exact exponent switching thresholds,
rounding edge cases, and the ROM's numeric output for all magnitudes remain
UNVERIFIED. If a number will not fit before the line ends, PRINT starts it on
the next line.

`PRINT USING`, `TAB`, `SPC`, file output, and printer output are not specified
by this initial console PRINT contract.

## ROM implementation status

The in-tree evaluator now parses MBF single and double literal records, but
evaluates values using the compiler's 32-bit `float`; double literals are
therefore reduced to single precision. It implements `+`, `-`, `*`, `/`,
integer powers, variables, parentheses, and the numeric functions listed in
the test suite. Runtime arithmetic range, exact MBF rounding, type suffix
storage/conversion, exceptional values, and numerical agreement with the ROM
remain UNVERIFIED. The software elementary functions are approximations and
are not treated as bit-exact NEC ROM results. PRINT currently emits up to
6 significant decimal digits and follows the sign-column/trailing-blank rule.
Token recognition and LIST serialization remain separate from runtime support.

## Evidence

Primary source: [NEC N88-BASIC(86) Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

- §5.2–5.6, printed pp. 12–14: integer, single, double constants and literal forms.
- §6.2 and §9, printed pp. 15–18: variable type suffixes, default types, conversions.
- §10.1 and §10.6, printed pp. 19 and 24: arithmetic, integer division/remainder, precedence.
- PRINT entry, printed pp. 124–125: console output and number formatting.
- §1 ROM/DISK distinction and function reference, printed p. 37: double-precision elementary functions are DISK-only.

See [`expressions.md`](expressions.md), [`print.md`](print.md), and the
[individual numeric function sheets](functions/README.md) for detailed
contracts and evidence status.
