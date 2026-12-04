# SGN

## Contract

- **Form:** `SGN(<numeric expression>)`.
- **Result:** `1` for positive input, `0` for zero, and `-1` for negative input.
- **ROM status:** Availability and interactions with integer/real types require direct ROM confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, SGN entry, printed p. 145. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

Harness cases `single_math_function_edges` cover a negative argument. Zero,
positive values, type behavior, and ROM differential remain outstanding.
