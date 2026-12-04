# COS

## Contract

- **Form:** `COS(<numeric expression>)`.
- **Result:** cosine of the argument, which is in radians.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `COS` entry, printed
  p. 89.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `COS(0)` is 1.
- `COS(π)` is −1 within the precision of the mode.
- A double-precision argument yields a double-precision result.
