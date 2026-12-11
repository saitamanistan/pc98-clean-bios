# FIX

## Contract

- **Form:** `FIX(<numeric expression>)`.
- **Result:** the argument with its fractional part removed (truncation toward
  zero).
- **Difference from INT:** for negative values `FIX` drops the fraction and
  `INT` floors; the two differ whenever the value is negative and not integral.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `FIX` entry, printed
  p. 109 and the closing note on p. 110.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Positive fraction drops to the integer part.
- Negative fraction drops toward zero: for example -1.2 gives -1.
- `FIX` and `INT` agree for non-negative values and differ for negative
  fractions.
