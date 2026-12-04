# ABS

## Contract

- **Form:** `ABS(<numeric expression>)`.
- **Result:** absolute value of the argument.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ABS` entry, printed
  p. 30.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Negative argument returns the same magnitude with a positive sign.
- Zero returns zero.
- A double-precision argument keeps double precision; a single-precision
  argument keeps single precision.
