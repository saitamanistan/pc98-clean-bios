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
- An aspect ratio of 0.4 with radius 5 gives horizontal and vertical extrema
  at 5 and 2 dots respectively; the next vertical dot is outside the ellipse.
- An aspect ratio of 2.0 with radius 5 gives horizontal and vertical extrema
  at 3 and 5 dots respectively; the next horizontal dot is outside the ellipse.
- A negative start angle draws the center-to-start radius. The tested arc from
  −π/2 to π includes the upper-left quarter and excludes the lower interior.
- A negative angle produces the radius line that makes a sector.
- `F` fills the interior.
- UNVERIFIED: clipping at the viewport and exact pixel rounding.

## Current implementation status

- A full outline circle with explicit center, integer radius, and optional
  palette plots the four axis extreme points and sets LP to the center.
- `F` fills the strict interior of a full circle; an optional palette selects
  the fill colour, which defaults to the outline colour.
- Start and end angles are converted to endpoint coordinates and dispatched
  through graph-LIO `GCIRCLE` (INT A8h). Quarter-arc and both aspect-ratio
  cases run through the CPU harness and packaged-ROM suite.
- Midpoint rasterization is used for intermediate pixels; exact equivalence to
  N88-BASIC pixel selection is UNVERIFIED.
- The implementation quantizes positive ratios from 1/256 up to (but not
  including) 256 in 1/256 increments. The two tested values cover
  horizontal-major and vertical-major ellipses. Error behavior outside that
  range, rounding outside those points, other display modes, and the target's
  actual ratio bounds remain UNVERIFIED. Tile fill is not implemented.
- The negative-start radius line and tested upper-left arc are covered. Other
  sign combinations, sector-fill behavior, viewport clipping, and exact pixel
  selection remain UNVERIFIED.
