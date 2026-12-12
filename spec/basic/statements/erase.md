# ERASE

## Contract

- **Form:** `ERASE <array>[, <array>…]`.
- **Effect:** discards the named arrays and releases their memory, so the same
  name can be dimensioned again or used for another array.
- **Names:** the variable name only — no subscripts or parentheses.
- **Related error:** dimensioning an existing array without erasing it raises
  `Duplicate Definition`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ERASE` entry, printed
  p. 105.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After `ERASE A`, `DIM A(n)` succeeds again.
- `DIM` of an existing array without `ERASE` reports `Duplicate Definition`.
- UNVERIFIED: `ERASE` on a name that is not an array.
