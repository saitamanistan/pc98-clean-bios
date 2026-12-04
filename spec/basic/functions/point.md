# POINT (function)

## Contract

- **Form:** `POINT(<0–3>)`.
- **Result:** the last reference point (LP).
  - 0 — X in world coordinates;
  - 1 — Y in world coordinates;
  - 2 — X in screen coordinates;
  - 3 — Y in screen coordinates.
- **Relation:** the LP is set by `POINT` (statement) and by graphics statements
  that move it (`LINE`, `PSET`, `PRESET`, `CIRCLE`, `PAINT`, `DRAW`).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `〔1〕POINT` entry,
  printed p. 187.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After drawing a line, the function returns its end point in world and screen
  coordinates as selected by the argument.
- Values change after `POINT` sets LP.
- UNVERIFIED: arguments outside 0–3.
