# CINT

## Contract

- **Form:** `CINT(<numeric expression>)`.
- **Result:** rounds the fractional part to an integer value.
- **Range/error:** if the result is outside −32768…32767, the manual documents an `Overflow` error.
- **Rounding ties:** The manual says “round” but the OCR does not establish tie direction; ROM behavior is UNVERIFIED.
- **ROM status:** Availability, exact error behavior, and tie handling in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CINT entry, printed p. 44. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `numeric_conversion_functions` covers a positive non-tie
fraction. Negative values, half-way cases, range boundaries, and ROM
differential remain outstanding.
