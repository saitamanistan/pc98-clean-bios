# COS

## Contract

- **Form:** `COS(<numeric expression>)`.
- **Result:** cosine of the argument, with the argument in radians.
- **Precision:** single result for non-double arguments; double result for a double argument in DISK mode. The manual says double elementary-function support is DISK-only.
- **ROM status:** Availability, result precision, and numerical edge behavior in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, COS entry, printed p. 56; mode/precision note, printed p. 37. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_functions` covers `COS(0)`. Representative angles,
accuracy, and ROM-differential cases remain outstanding.
