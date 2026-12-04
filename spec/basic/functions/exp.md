# EXP

## Contract

- **Form:** `EXP(<numeric expression>)`.
- **Result:** e raised to the argument.
- **Precision:** single result for non-double arguments; double result for a double argument in DISK mode. Double elementary-function support is documented as DISK-only.
- **ROM status:** Availability, precision, overflow behavior, and numerical accuracy in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, EXP entry, printed p. 72; mode/precision note, printed p. 37. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_function_edges` covers `EXP(0)`. Ordinary nonzero
values, underflow/overflow boundaries, and ROM-differential precision remain
outstanding.
