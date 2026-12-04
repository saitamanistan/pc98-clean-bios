# DIM

## Contract

- **Form:** `DIM <array>(<max>[, <max>…])[, <array>(<max>…)…]`.
- **Effect:** declares the maximum subscripts of each array and allocates it.
- **Lower bound:** 0 by default; `OPTION BASE 1` makes it 1. The number of
  elements is the maximum plus one with base 0, and the maximum with base 1.
- **Initial values:** every element is set to 0 (numeric) or the null string
  (string) when `DIM` executes.
- **Dimensions:** any number that fits on a 255-byte line; total elements are
  limited by memory (`Out of memory`).
- **Element limits per array:** integer 32767, single precision 16383, double
  precision 8191.
- **Undeclared arrays:** usable with a maximum subscript of 10 whether or not
  `OPTION BASE` was set.
- **Errors:** an index larger than the declared maximum raises
  `Subscript out of range`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DIM` entry, printed
  pp. 95–96.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A new array reads back 0 or the null string before any assignment.
- Declared maximum accepts that index and rejects one above it.
- `OPTION BASE 1` changes the element count for the same maximum.
- An undeclared array accepts subscript 10 and rejects a larger one.
- UNVERIFIED: exact memory threshold for `Out of memory`.
