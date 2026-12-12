# LOG

## Contract

- **Form:** `LOG(<numeric expression>)`.
- **Result:** natural logarithm (base e) of the argument.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Domain:** the manual does not state behaviour for zero or negative
  arguments; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LOG` entry, printed
  p. 141.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `LOG(1)` is 0.
- `LOG(EXP(1))` returns 1 within the precision of the mode.
- UNVERIFIED: zero and negative arguments.
