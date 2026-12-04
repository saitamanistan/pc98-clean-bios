# KNJ$

## Contract

- **Form:** `KNJ$(<string>)`.
- **Result:** the first four characters of the string, read as a hexadecimal
  kanji code, converted to one two-byte Japanese character.
- **Requirements:** the string is at least four characters long, all four are
  hexadecimal digits, and the value lies within the kanji code range;
  otherwise `Illegal function call`. Characters after the fourth are ignored.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KNJ$` entry, printed
  p. 131.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A four-digit code returns one two-byte character.
- `JIS$` of that character returns the same code.
- A short string, a non-hex digit or an out-of-range code raises
  `Illegal function call`.
