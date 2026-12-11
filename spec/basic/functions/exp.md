# EXP

## Contract

- **Form:** `EXP(<numeric expression>)`.
- **Result:** e raised to the argument.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Overflow:** the manual does not state the error; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `EXP` entry, printed
  p. 106.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `EXP(0)` is 1.
- `EXP(1)` equals e within the precision of the mode.
- UNVERIFIED: overflow for large arguments.
