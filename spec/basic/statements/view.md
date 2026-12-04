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
- **Without `WINDOW`:** world coordinates equal original screen coordinates.
  `VIEW` changes the drawing bounds without transforming existing graphics.
- **LP:** executing `VIEW` moves the last reference point to the viewport's
  upper-left corner.
- **Persistence:** the setting remains until another `VIEW` or `SCREEN`.
- **Errors:** coordinates must satisfy `x1 < x2`, `y1 < y2`, and lie on the
  display; violations raise `Illegal function call`.
- **Evidence:** NEC *N88-日本語BASIC(86)(Ver.6.2) リファレンスマニュアル*,
  `VIEW` entry (1991); the user supplied a transcription of the same entry.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Drawing outside the viewport is clipped.
- The fill palette colours the viewport interior.
- `CLS` leaves the border and clears the interior.
- Degenerate or off-screen coordinates raise `Illegal function call`.
- The initial viewport size depends on the selected graphics mode; until
  `SCREEN` is implemented, the default mode's bounds remain UNVERIFIED.
- UNVERIFIED: exact behavior for a fill or border palette outside 0–7.

## Current implementation scope

The BASIC core stores and queries viewport bounds, updates LP, fills and draws
an optional border, clips `PSET`/`PRESET` and `LINE`, and makes `CLS 2/3`
preserve an explicit border. The `WINDOW` mapping subset is documented in its
own statement sheet. `CIRCLE`, `PAINT`, `DRAW`, and `SCREEN` remain
unimplemented.
