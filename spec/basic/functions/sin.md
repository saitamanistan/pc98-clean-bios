# SIN

## Contract

- **Form:** `SIN(<numeric expression>)`.
- **Result:** sine of the argument, with the argument in radians.
- **Precision:** single result for non-double arguments; double result for a double argument in DISK mode. Double elementary-function support is documented as DISK-only.
- **ROM status:** Availability, result precision, and numerical edge behavior in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, SIN entry, printed p. 145; mode/precision note, printed p. 37. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_functions` covers `SIN(0)`. Representative angles,
range reduction, accuracy, and ROM differential remain outstanding.
