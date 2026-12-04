# SCREEN

## Contract

- **Form:** `SCREEN [<mode>][, <switch>][, <active page>][, <display page>]`.
- **Modes:** 0 colour 640×200 (4 pages, 16-colour board: 16), 1 monochrome
  640×200 (1 page), 2 high-resolution monochrome 640×400 (6 pages, 8 with the
  board), 3 high-resolution colour 640×400 (2 pages). Some machines halve the
  page counts, and 16-colour mode depends on the board.
- **16-colour display and palette are DISK-mode features** (chapter 1, §2);
  the ROM BASIC draws in the 8-colour palette.
- **Switch:** 0 or 1 shows the graphics screen; 2 or 3 temporarily clears the
  displayed pattern.
- **Active page:** the page written by graphics statements; the value range
  depends on the mode and on the machine's page count.
- **Display page:** the page shown on the display.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SCREEN` entry, printed
  pp. 210–214.
- **ROM applicability:** manual contract; ROM measurement pending; machine
  variants need their own deltas.

## Tests

- Selecting a mode changes the resolution and the valid page range.
- Writing to the active page while displaying a different page keeps them
  separate.
- Switch 2/3 clears the display without discarding the page content.
- UNVERIFIED: exact page counts on machines without the 16-colour board.
