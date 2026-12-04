# CSNG

## Contract

- **Form:** `CSNG(<numeric expression>)`.
- **Result:** converts an integer or double-real value to single-real representation, rounded to single precision. The manual describes approximately 6 significant digits for the conversion result.
- **Range/error:** values outside approximately ±1.70141E+38 produce an `Overflow` error according to the manual.
- **ROM status:** Availability, exact rounding, overflow boundary, and error recovery in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CSNG entry, printed p. 57. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `numeric_conversion_functions` covers a single-real argument.
Rounding, range boundaries, overflow behavior, and ROM differential remain
outstanding.
