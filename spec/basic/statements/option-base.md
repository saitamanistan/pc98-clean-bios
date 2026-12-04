# OPTION BASE

## Contract

- **Form:** `OPTION BASE <0 or 1>`.
- **Effect:** sets the lower bound of array subscripts; 0 is the default.
- **Order:** the statement has an effect only before arrays are declared or
  used. It cannot be changed afterwards: setting it again raises
  `Duplicate Definition`.
- **Reset:** `RUN` or `CLEAR` restores the choice.
- **Subscript 0:** with `OPTION BASE 1`, using subscript 0 raises
  `Subscript out of range`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `OPTION BASE` entry,
  printed p. 168.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- With `OPTION BASE 1`, `DIM A(3)` accepts subscripts 1–3 and rejects 0.
- Setting the base twice reports `Duplicate Definition`.
- `RUN` or `CLEAR` allows a different base afterwards.
- UNVERIFIED: the error when the statement appears after an array is used.
