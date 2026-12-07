# TAN

## Contract

- **Form:** `TAN(<numeric expression>)`.
- **Result:** tangent of the argument, which is in radians.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Range:** the manual does not define behaviour at points where the tangent is
  unbounded; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `TAN` entry, printed
  p. 228.
- **ROM applicability:** the measured `ops_funcs` corpus prints
  `.546302` for `TAN(.5)` on the PC-9821 reference ROM.
- **ROM applicability:** manual contract; the ROM evaluation accuracy is MEASURED (2026-12-07) in [`../numeric-accuracy.md`](../numeric-accuracy.md) — single-precision core, fitted polynomial; a double-precision argument is evaluated at single precision.

## Tests

- `TAN(0)` is 0.
- `tan_half_radian_print` checks the measured single-precision display.
- π/4 gives 1 within the precision of the mode.
- UNVERIFIED: argument at π/2 and overflow handling.
