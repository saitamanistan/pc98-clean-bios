# SQR

## Contract

- **Form:** `SQR(<numeric expression>)`.
- **Result:** square root of the argument.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Negative argument:** the manual does not state the error; behaviour is
  UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SQR` entry, printed
  p. 219.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Square of a value is recovered within the precision of the mode used.
- `SQR(0)` is 0; `SQR(1)` is 1.
- UNVERIFIED: negative argument (error or result).
