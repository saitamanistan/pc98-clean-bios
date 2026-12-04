# VIEW

## Contract

- **Form:** `VIEW (x1, y1)-(x2, y2)[, <fill palette>][, <border palette>]`.
- **Effect:** sets the viewport — a rectangle in original screen coordinates
  (physical dots, unaffected by `WINDOW`/`VIEW`) into which world coordinates
  are mapped.
- **Fill:** a palette number fills the viewport.
- **Border:** a palette number draws a border; `CLS` clears only inside the
  border and leaves the border itself.
- **Scope:** the viewport limits all graphics output; points outside it cannot
  be displayed. Changing the viewport does not move existing contents.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `VIEW` entry, printed
  pp. 232–233.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Drawing outside the viewport is clipped.
- The fill palette colours the viewport interior.
- `CLS` leaves the border and clears the interior.
- UNVERIFIED: nested or repeated `VIEW` calls and the default viewport.
