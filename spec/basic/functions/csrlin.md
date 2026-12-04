# CSRLIN

## Contract

- **Form:** `CSRLIN` (no arguments).
- **Result:** Current text cursor row in character coordinates. In 25-row mode the range is 0–24; in 20-row mode it is 0–19. The top row is 0.
- **Errors:** None are described for this zero-argument function.
- **Mode:** The function entry is not marked DISK-only. Target ROM mode and row-count behavior require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CSRLIN entry, printed p. 57. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test row 0 and the last row in each supported text mode against the reference ROM.
