# PRESET

## Contract

- **Form:** `PRESET [(x, y)][, <palette>]`, with `STEP` for relative
  coordinates.
- **Effect:** clears the dot at the world coordinate, repainting it in the
  current background colour. With a palette number the statement behaves
  exactly like `PSET` and plots that colour.
- **LP:** set to the coordinate, as with `PSET`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PRESET` entry, printed
  p. 191.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Clearing a previously plotted dot returns it to the background colour.
- `PRESET` with a palette number behaves like `PSET` with that colour.
- LP moves to the coordinate.
