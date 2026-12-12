# CHR$

## Contract

- **Form:** `CHR$(<numeric expression>)`.
- **Result:** a one-character string whose code is the argument.
- **Range:** 0–255. A value outside the range raises `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CHR$` entry, printed
  p. 41.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Codes in range produce the corresponding character; `ASC(CHR$(n))` returns
  `n` for 0–255.
- A negative argument and an argument above 255 report `Illegal function call`.
