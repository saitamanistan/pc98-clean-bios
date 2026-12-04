# CIRCLE

## Contract

- **Form:** `CIRCLE [(x, y)], <radius>[, <palette>][, <start>][, <end>][, <ratio>][, F[, <fill palette>][, <tile>]]`.
- **Effect:** draws a circle or arc centred on (x, y) in world coordinates;
  `STEP` gives relative coordinates.
- **Angles:** `<start>` and `<end>` in radians, −2π to 2π, default 0 and 2π.
  Negative values use their absolute value and add a radius line from the
  centre, producing a sector.
- **Aspect:** `<ratio>` is the vertical radius divided by the horizontal
  radius; default 1.0 in 640×400 modes and 0.5 in 640×200 modes (where the
  ratio is given as the on-screen proportion).
- **Radius:** with a ratio other than the default, the radius applies to the
  larger of the two axes.
- **Fill:** `F` fills the interior with `<fill palette>` or `<tile>`; both
  omitted fills with the drawing colour.
- **LP:** set to the centre after the statement.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CIRCLE` entry, printed
  pp. 42–44.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A full circle plots the four extreme points at the radius distance.
- Start/end angles draw only the arc in that range.
- A negative angle produces the radius line that makes a sector.
- `F` fills the interior.
- UNVERIFIED: clipping at the viewport and exact pixel rounding.
