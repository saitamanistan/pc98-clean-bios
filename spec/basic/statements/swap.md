# SWAP

## Contract

- **Form:** `SWAP <variable>, <variable>`.
- **Effect:** exchanges the values of the two variables.
- **Types:** integer, single precision, double precision and string are all
  accepted, but both variables must have the same type; otherwise
  `Type mismatch` is reported.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SWAP` entry, printed
  p. 227.
- **ROM observations:** `SWAP A%,B!` reports `Type mismatch in 10`
  on line 10. Swapping double scalars preserves their precision, including
  `16777217#` and the stored result of `1/3#`.

## Tests

- Two unsuffixed numeric scalar variables exchange values.
- Two string variables exchange values.
- Mixing a numeric and a string variable reports `Type mismatch`.
- UNVERIFIED: swapping array elements (the manual describes variables only).
