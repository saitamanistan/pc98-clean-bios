# LOG

## Contract

- **Form:** `LOG(<numeric expression>)`.
- **Result:** natural logarithm of the argument.
- **Domain:** The manual describes the mathematical function; exact non-positive argument error behavior is not established here.
- **Precision:** Single for non-double arguments; double for double arguments in DISK mode only, per the general elementary-function note.
- **ROM status:** Availability, domain errors, precision, and numerical accuracy in ROM BASIC are UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, LOG entry, printed p. 100; mode/precision note, printed p. 37. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness case `single_math_function_edges` covers `LOG(1)`. Other positive
values, domain errors, and ROM-differential precision remain outstanding.
