# STR$

## Contract

- **Form:** `STR$(<numeric expression>)`.
- **Result:** the numeric value as a string.
- **Sign column:** the first character is a space for a positive value and `-`
  for a negative one.
- **Accepted types:** integer, single-precision and double-precision values.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `STR$` entry, printed
  p. 226.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A positive value produces a leading space, a negative value a leading `-`.
- `VAL(STR$(n))` returns the original value for representable integers.
- The empty string is never produced for a numeric value.
