# ATN

## Contract

- **Form:** `ATN(<numeric expression>)`.
- **Result:** arctangent of the argument, in radians, in the range −π/2 to π/2.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ATN` entry, printed
  p. 31.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `ATN(0)` is 0.
- Large positive and negative arguments approach ±π/2 and stay inside the
  stated range.
- A double-precision argument yields a double-precision result.
