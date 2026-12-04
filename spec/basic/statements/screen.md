# SCREEN

## Contract

- **Form:** `SCREEN [<mode>][, <switch>][, <active page>][, <display page>]`.
- **Modes (the whole range the statement selects):**
  - 0 — colour, 640×200;
  - 1 — monochrome, 640×200;
  - 2 — high-resolution monochrome, 640×400;
  - 3 — high-resolution colour, 640×400.
- **Pages:** the number of graphics pages available in each mode depends on
  the model. For the original PC-9801 and the PC-9801F the counts are:

  | Screen mode | PC-9801 | PC-9801F |
  | --- | --- | --- |
  | 640×200 monochrome | 6 | 12 |
  | 640×400 monochrome | 3 | 6 |
  | 640×200 colour (8 colours) | 2 | 4 |
  | 640×400 colour (8 colours) | 1 | 2 |

- **Switch:** 0 or 1 shows the graphics screen; 2 or 3 temporarily clears the
  displayed pattern.
- **Active page:** the page written by graphics statements; the value range
  follows the page count of the selected mode.
- **Display page:** the page shown on the display.
- **Colour:** 8 colours in digital RGB. 16-colour display needs the optional
  board on models before the 9821 series and is a DISK-mode feature in the
  manual.
- **Outside this tree:** the 256-colour and higher-resolution modes of later
  hardware cannot be selected with `SCREEN` and are not specified here.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SCREEN` entry, printed
  pp. 210–214.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Each of the four modes selects the resolution and monochrome/colour pair
  stated above.
- Writing to the active page while a different page is displayed keeps the
  two separate.
- Switch 2/3 clears the display without discarding the page content.
- A page number beyond the mode's page count is rejected; the error is
  UNVERIFIED.
