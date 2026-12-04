# SCREEN

## Contract

- **Form:** `SCREEN [<mode>][, <switch>][, <active page>][, <display page>]`.
- **Modes:** 0 colour 640×200, 1 monochrome 640×200, 2 high-resolution
  monochrome 640×400, 3 high-resolution colour 640×400. Page counts per mode
  depend on the generation and on whether the extended graphics board is
  present.
- **Colour depth:** the original PC-9801 draws 8 colours in digital RGB;
  4096-colour palette selection and 16-colour display belong to later
  generations and are marked DISK mode only in chapter 1, §2. The ROM BASIC
  baseline of this tree is therefore 8 colours.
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
