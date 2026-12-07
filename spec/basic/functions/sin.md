# SIN

## Contract

- **Form:** `SIN(<numeric expression>)`.
- **Result:** sine of the argument, which is in radians.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SIN` entry, printed
  p. 218.
- **ROM applicability:** manual contract; the ROM evaluation accuracy is MEASURED (2026-12-07) in [`../numeric-accuracy.md`](../numeric-accuracy.md) — single-precision core, fitted polynomial; a double-precision argument is evaluated at single precision.

## Tests

- `SIN(0)` is 0.
- Values at π/2 and −π/2 give +1 and −1 within the precision of the mode.
- A double-precision argument yields a double-precision result.
