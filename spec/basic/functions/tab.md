# TAB

## Contract

- **Form:** `TAB(<numeric expression>)`, usable only inside `PRINT` (and
  `LPRINT`) output lists; it is not a string expression.
- **Effect:** outputs spaces up to the given column measured from the start of
  the line.
- **Range:** −32768 to 32767; a negative value is treated as 0. A value at or
  beyond the current line width is taken modulo that width.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `TAB` entry, printed
  pp. 227–228.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `TAB(n)` followed by output places the text at column n.
- A negative argument behaves like `TAB(0)`.
- An argument beyond the width wraps by modulo.
- UNVERIFIED: behaviour when the target column is before the current column.
