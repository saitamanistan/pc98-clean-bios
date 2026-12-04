# FIX

## Contract

- **Form:** `FIX(<numeric expression>)`.
- **Result:** truncates the fractional part toward zero; e.g. positive and negative inputs move toward zero. This differs from `INT` for negative non-integers.
- **Precision and result type:** UNVERIFIED from the reviewed manual excerpt; ROM behavior requires measurement.
- **ROM status:** Function availability and edge behavior are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, FIX entry, printed p. 74. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_function_edges` covers negative fractional
truncation. Positive fractions, integers, type behavior, and ROM differential
remain outstanding.
