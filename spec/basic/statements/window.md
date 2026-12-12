# WINDOW

## Contract

- **Form:** `WINDOW (x1, y1)-(x2, y2)`.
- **Effect:** defines the world-coordinate rectangle that maps onto the
  viewport.
- **Clipping:** graphics drawn outside the window are not displayed.
- **Scaling:** changing the window size changes the displayed size of the same
  world-coordinate figure.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `WINDOW` entry, printed
  p. 242.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Points at the window corners map to the viewport corners.
- A figure drawn outside the window is clipped.
- Changing the window size scales the same figure.
- UNVERIFIED: interaction with `VIEW` ordering and the default window.

## Verified subset for this implementation stage

- `WINDOW (x1,y1)-(x2,y2)` stores the world-coordinate bounds and maps the
  two corners to the current viewport corners.
- Bounds must be strictly increasing; invalid bounds produce `?FC`.
- PSET/PRESET and LINE use the active mapping. `POINT(x,y)` continues to
  inspect physical screen coordinates; `POINT(0..3)` reports the latest
  world-coordinate point.
- Exact rounding for non-integral interior mappings, clipping at a window
  edge, and WINDOW/VIEW ordering remain UNVERIFIED.
