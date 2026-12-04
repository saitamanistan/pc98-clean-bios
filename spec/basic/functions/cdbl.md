# CDBL

## Contract

- **Form:** `CDBL(<numeric expression>)`.
- **Result:** converts an integer or single-real value to double-real representation. Conversion does not restore precision absent from the input; the manual notes integer precision remains integer precision and single-real precision remains about 6 significant digits.
- **ROM status:** Function availability and resulting representation in ROM BASIC are UNVERIFIED. The manual documents this function in the shared language reference.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CDBL entry, printed p. 42. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `numeric_conversion_functions` covers a single-real argument.
Integer input and ROM differential remain outstanding; the current runtime
has single precision only and cannot demonstrate full double precision.
