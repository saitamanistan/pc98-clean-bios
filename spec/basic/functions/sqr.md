# SQR

## Contract

- **Form:** `SQR(<numeric expression>)`.
- **Result:** square root of the argument.
- **Precision:** single result for non-double arguments; double result for a double argument in DISK mode. Double elementary-function support is documented as DISK-only.
- **Domain behavior:** Negative-input error behavior is not specified here and must be measured.
- **ROM status:** Availability, precision, domain errors, and numerical accuracy in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, SQR entry, printed p. 146; mode/precision note, printed p. 37. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_functions` covers a perfect square. Zero,
non-square values, negative input, and ROM-differential precision remain
outstanding.
