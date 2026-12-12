# CSRLIN

## Contract

- **Form:** `CSRLIN` (no argument).
- **Result:** current cursor row in character coordinates, counted from 0 at
  the top row.
- **Range:** 0–24 in 25-line mode, 0–19 in 20-line mode.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CSRLIN` entry, printed
  p. 90.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After locating the cursor at a known row (see `../statements/` when LOCATE
  is added), `CSRLIN` returns that 0-based row.
- The value follows the screen line mode (25 v. 20 lines).
