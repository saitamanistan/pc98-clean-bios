# SPC

## Contract

- **Form:** `SPC(<numeric expression>)`, usable only inside `PRINT`
  (and `LPRINT`) output lists; it is not a string expression.
- **Effect:** outputs the given number of spaces.
- **Range:** −32768 to 32767; a negative value is treated as 0. A value at or
  beyond the current line width is taken modulo that width.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SPC` entry, printed
  p. 218.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `SPC(n)` between two strings inserts n spaces.
- A negative argument inserts none.
- An argument beyond the width wraps by modulo.
- UNVERIFIED: effect at the right edge of the line.
