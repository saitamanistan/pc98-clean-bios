# POINT (statement)

## Contract

- **Form:** `POINT (x, y)` or `POINT STEP (x, y)`.
- **Effect:** sets the last reference point (LP) to the given world
  coordinate without drawing anything.
- **Relative form:** `STEP` offsets the coordinate from the previous LP.
- **Use:** the LP is the origin for `STEP` coordinates and for statements that
  default to it (for example the start point of `LINE`).
- **Query:** the value of LP is read with the `POINT` function
  (`functions/point.md`).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `POINT` entry, printed
  p. 187.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Setting LP and then drawing with `STEP` produces the same figure as drawing
  with absolute coordinates.
- `POINT` itself plots nothing.
- The function form reports the coordinates set here.
