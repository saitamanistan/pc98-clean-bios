# LINE

## Contract

- **Forms:** `LINE [(x1, y1)]-(x2, y2)[, <palette>][, [B|BF][, <style>][, <fill palette>][, <tile>]]`.
- **Effect:** draws a straight line between two world-coordinate points;
  `B` draws the enclosing rectangle and `BF` fills it.
- **Start point:** when (x1, y1) is omitted the last reference point (LP) is
  used; `STEP` gives relative coordinates.
- **Colour:** `<palette>` sets the line colour; omitted uses the current
  graphics foreground colour.
- **Style:** a 16-bit hexadecimal mask (0–&HFFFF) repeated every 16 dots; a bit
  set means the dot is drawn. Not allowed with `BF`.
- **Fill:** with `BF`, `<fill palette>` and `<tile>` choose the fill colour and
  pattern; both omitted fills with the line colour.
- **LP:** set to (x2, y2) after the statement.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LINE` entry, printed
  pp. 135–136.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Two points produce a line whose end points are drawn and whose midpoint on a
  straight run is drawn.
- `STEP` coordinates are relative to the last reference point when the
  statement begins; both endpoint pairs use that same origin.
- `B` draws only the rectangle outline; `BF` fills the interior.
- A line style mask repeats every 16 dots.
- `STEP` coordinates are relative to LP, and LP moves to the end point.
- UNVERIFIED: clipping at the viewport edge.
