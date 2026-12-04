# OCT$

## Contract

- **Form:** `OCT$(<numeric expression>)`.
- **Result:** the value as an octal string.
- **Range:** −32768 to 32767, or 0 to 65535.
- **Negative values:** represented in 16-bit two's complement; the octal form
  spans `100000` to `177777` for −32768 to −1.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `OCT$` entry, printed
  p. 156.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Positive values produce their octal digits.
- Negative values match the two's-complement octal form.
- Values 32768–65535 produce the unsigned octal form.
- UNVERIFIED: zero padding or leading blanks.
