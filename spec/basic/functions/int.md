# INT

## Contract

- **Form:** `INT(<numeric expression>)`.
- **Result:** the largest integer that does not exceed the argument (floor).
- **Negative values:** for a negative argument the result is the integer below
  it, which differs from `FIX` (see `fix.md`).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INT` entry, printed
  p. 123.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Positive fraction truncates down to the integer part.
- Negative fraction floors: for example -1.2 gives -2.
- Integer arguments are returned unchanged.
