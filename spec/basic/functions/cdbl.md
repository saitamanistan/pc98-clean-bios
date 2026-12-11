# CDBL

Reference ROM probe: `PRINT CDBL(16777216)+1` prints `16777217`.
The conversion result participates in arithmetic as a double.

## Contract

- **Form:** `CDBL(<numeric expression>)`.
- **Result:** the argument converted to double precision.
- **Precision:** conversion changes the type only; the number of significant
  digits is unchanged (an integer keeps its integer part, a single-precision
  value keeps its 6 significant digits).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CDBL` entry, printed
  p. 35.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- An integer argument becomes a double holding the same integer value.
- A single-precision argument becomes a double with the same 6 significant
  digits.
- No rounding to additional digits occurs during the conversion.

## Divergence note (reverse audit, 2026-12-06)

This sheet states the result is the argument converted to double
precision. In the implementation at main `d54ca4b`, CDBL in the
single path returns the value unchanged
(`case 0x17: return x; /* CDBL projected to ROM single precision */`,
`basic/src/core.c:1180-1181`), and the double evaluator rejects
function tokens, so `CDBL(...)` falls back to that projection and
the result is not marked double (`core.c:1715-1733`). Recorded as
a divergence; neither side has been changed.
