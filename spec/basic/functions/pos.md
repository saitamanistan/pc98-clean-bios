# POS

## Contract

- **Form:** `POS(<dummy>)`.
- **Result:** the current cursor column in character coordinates: 0–79 in
  80-column mode, 0–39 in 40-column mode; 0 is the left edge.
- **Argument:** required but ignored.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `POS` entry, printed
  p. 190.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After printing n characters from the left edge, `POS` returns n.
- After `LOCATE x, y`, `POS` returns x.
- The value never exceeds the current width minus one.
