# PSET

## Contract

- **Form:** `PSET [(x, y)][, <palette>]`, with `STEP` for relative
  coordinates.
- **Effect:** plots one dot at the world coordinate in the given palette colour;
  omitted palette uses the current graphics foreground colour.
- **LP:** set to the plotted point.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PSET` entry, printed
  p. 198.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A plotted dot reads back through the point-query statement with the chosen
  colour.
- A point outside the viewport is not plotted (UNVERIFIED whether it is
  clipped or ignored).
- LP moves to the plotted coordinate.
