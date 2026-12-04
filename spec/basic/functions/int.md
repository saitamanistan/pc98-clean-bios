# INT

## Contract

- **Form:** `INT(<numeric expression>)`.
- **Result:** greatest integer less than or equal to the argument (rounds toward negative infinity); for example, `INT(-1.5)` is expected by this definition to be `-2`.
- **Precision/result type:** UNVERIFIED in the reviewed manual excerpt.
- **ROM status:** Function availability and result representation in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, INT entry, printed p. 85. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_function_edges` covers negative fractional
round-down. Positive fractions, exact integers, range/error behavior, and
ROM differential remain outstanding.
