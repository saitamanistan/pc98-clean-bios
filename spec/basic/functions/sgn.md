# SGN

## Contract

- **Form:** `SGN(<numeric expression>)`.
- **Result:** 1 for a positive value, 0 for zero, -1 for a negative value.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SGN` entry, printed
  p. 217.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Positive, zero and negative arguments return 1, 0 and -1.
- Small positive and small negative values (for example 0.001) follow the same
  three-way rule.
