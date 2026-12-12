# CSNG

## Contract

- **Form:** `CSNG(<numeric expression>)`.
- **Result:** the argument converted to single precision (6 significant
  digits).
- **Overflow:** a result outside −1.70141E+38 to 1.70141E+38 raises an
  `Overflow` error.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CSNG` entry, printed
  p. 90.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- An integer argument converts to a single-precision value with the same
  magnitude.
- A double-precision argument is rounded to 6 significant digits.
- A value beyond the single-precision range reports `Overflow`.

## Divergence note (reverse audit, 2026-12-06)

This sheet states that a CSNG result outside
-1.70141E+38..1.70141E+38 raises an `Overflow` error. The
implementation at main `d54ca4b` performs no range check:
`case 0x16: return x;` (`basic/src/core.c:1180`). Any later
saturation is the `OV`-warning path, not an error. Recorded as a
divergence; neither side has been changed.
