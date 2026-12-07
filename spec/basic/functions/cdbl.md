# CDBL

Reference ROM probe: `PRINT CDBL(16777216)+1` prints `16777217`.
The conversion result participates in arithmetic as a double.

## Contract

- **Form:** `CDBL(<numeric expression>)`.
- **Result:** the argument converted to double precision.
- **Precision:** conversion changes the type only; the number of significant
  digits is unchanged (an integer keeps its integer part, a single-precision
  value keeps its 6 significant digits).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CDBL` entry, printed
  p. 35.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- An integer argument becomes a double holding the same integer value.
- A single-precision argument becomes a double with the same 6 significant
  digits.
- No rounding to additional digits occurs during the conversion.
