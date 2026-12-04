# JIS$

## Contract

- **Form:** `JIS$(<string>)`.
- **Result:** the first two bytes of the string as four hexadecimal digits.
  - a leading two-byte Japanese character gives its JIS code;
  - two leading single-byte characters give their two two-digit hexadecimal
    codes concatenated.
- **Error:** a string of two bytes or fewer raises `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `JIS$` entry, printed
  p. 125.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A two-byte character returns four hex digits; `KNJ$` of that string returns
  the character.
- Two single-byte characters return their two hex codes.
- A short string raises `Illegal function call`.
