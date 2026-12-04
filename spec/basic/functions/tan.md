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
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `TAN(0)` is 0.
- π/4 gives 1 within the precision of the mode.
- UNVERIFIED: argument at π/2 and overflow handling.
