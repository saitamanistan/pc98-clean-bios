# TAN

## Contract

- **Form:** `TAN(<numeric expression>)`.
- **Result:** tangent of the argument, with the argument in radians.
- **Precision:** single result for non-double arguments; double result for a double argument in DISK mode. Double elementary-function support is documented as DISK-only.
- **ROM status:** Availability, precision, behavior near poles, and numerical accuracy in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, TAN entry, printed p. 149; mode/precision note, printed p. 37. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_function_edges` covers `TAN(0)`. Other angles,
values near poles, precision, errors, and ROM differential remain outstanding.
