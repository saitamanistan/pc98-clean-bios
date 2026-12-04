# SWAP

## Contract

- **Form:** `SWAP <variable>, <variable>`.
- **Effect:** exchanges the values of the two variables.
- **Types:** integer, single precision, double precision and string are all
  accepted, but both variables must have the same type; otherwise
  `Type mismatch` is reported.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SWAP` entry, printed
  p. 227.
- **ROM applicability:** manual contract; ROM measurement pending.

## In-tree status

- The current implementation exchanges unsuffixed numeric scalar variables.
  String variables, type-mismatch checks, and distinct `%`, `!`, and `#`
  storage remain unimplemented because the interpreter does not retain type
  information.

## Tests

- Two unsuffixed numeric scalar variables exchange values.
- Two string variables exchange values.
- Mixing a numeric and a string variable reports `Type mismatch`.
- UNVERIFIED: swapping array elements (the manual describes variables only).
