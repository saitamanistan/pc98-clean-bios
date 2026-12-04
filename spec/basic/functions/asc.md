# ASC

## Contract

- **Form:** `ASC(<string expression>)`.
- **Result:** the character code, in decimal, of the first character of the
  string.
- **Empty string:** the manual does not state the result; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ASC` entry, printed
  p. 30.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- An ordinary single-byte character returns its code.
- Only the first character counts; trailing characters do not change the
  result.
- UNVERIFIED: empty string.
