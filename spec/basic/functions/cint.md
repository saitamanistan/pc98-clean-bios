# CINT

## Contract

- **Form:** `CINT(<numeric expression>)`.
- **Result:** the argument rounded to an integer.
- **Range:** −32768 to 32767. A result outside the range raises `Overflow`.
- **Rounding:** the manual says the fraction is rounded (四捨五入); the exact
  treatment of an exact half on negative values is UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CINT` entry, printed
  p. 41.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Values with a fraction below one half round down; at or above one half round
  up.
- Range boundaries convert without error; a value beyond them reports
  `Overflow`.
- UNVERIFIED: rounding of −0.5, −1.5 and similar exact halves.
