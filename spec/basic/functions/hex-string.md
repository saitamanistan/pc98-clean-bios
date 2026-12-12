# HEX$

## Contract

- **Form:** `HEX$(<numeric expression>)`.
- **Result:** the value as a hexadecimal string.
- **Range:** −32768 to 32767, or 0 to 65535.
- **Negative values:** represented in 16-bit two's complement; −1 is `FFFF`
  through −32768 as `8000`.
- **Letter case and padding:** the manual does not state them; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `HEX$` entry, printed
  p. 116.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- 0 and small positive values produce their hexadecimal digits.
- Negative values match the 16-bit two's complement form.
- Values 32768–65535 produce the unsigned hexadecimal form.
- UNVERIFIED: upper/lower case and zero padding/leading blanks.
