# LOCATE

## Contract

- **Form:** `LOCATE [<x>][, [<y>]][, <cursor switch>]`.
- **Coordinates:** character coordinates with (0, 0) at the top-left corner.
- **Defaults:** an omitted x is 0; an omitted y keeps the current row.
- **Cursor switch:** 0 hides the cursor, 1 shows it.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LOCATE` entry, printed
  p. 140.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Moving to a position makes the cursor report that column and row through
  `POS` and `CSRLIN`.
- An omitted y leaves the row unchanged.
- Switch 0 hides and 1 shows the cursor.
- UNVERIFIED: coordinates outside the current screen size.
