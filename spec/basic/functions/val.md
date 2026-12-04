# VAL

## Contract

- **Form:** `VAL(<string expression>)`.
- **Result:** the numeric value expressed by the string.
- **Accepted notations:** decimal integer, octal (`&O` or leading `&`), hex
  (`&H`), and real forms (fixed point and exponent).
- **Parsing:** if the first character is not `+`, `-`, `&` or a digit the result
  is 0. Parsing stops at the first character that cannot belong to the number;
  the remainder is ignored. Spaces in the string are ignored.
- **Digits:** `A`–`F` count as digits in hex; `8` and `9` do not in octal.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `VAL` entry, printed
  p. 230.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Decimal integers, signed numbers, fixed-point and exponent forms convert.
- A leading non-numeric character yields 0.
- Trailing non-numeric text stops the conversion.
- Hex and octal prefixes convert; `VAL` of a string with spaces ignores them.
- UNVERIFIED: overflow of an out-of-range literal.
