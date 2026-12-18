# SCREEN

## Contract

- **Form:** `SCREEN [<mode>][, <switch>][, <active page>][, <display page>]`.
- **Modes (the whole range the statement selects):**
  - 0 — colour, 640×200;
  - 1 — monochrome, 640×200;
  - 2 — high-resolution monochrome, 640×400;
  - 3 — high-resolution colour, 640×400.
- **Pages:** the reference's SCREEN table gives 4 pages for mode 0, 12 for
  mode 1, 6 for mode 2 and 2 for mode 3, with the 16-colour figures (16 and 8)
  for modes 1 and 2. The manual also notes that some machines halve the page
  count of every mode. Because the reference is the MS-DOS edition, the page
  counts of the ROM BASIC on a given model are UNVERIFIED; the mode and page
  relationship is per machine.
- **Switch:** 0 or 1 shows the graphics screen; 2 or 3 temporarily clears the
  displayed pattern.
- **Active page:** the page written by graphics statements. In the 8-colour
  palette the accepted values are 0–3, 0–11, 0–5 and 0–1 for modes 0–3, which
  map to page numbers 1–4, 1–12, 1–6 and 1–2.
- **Display page:** selects which pages are shown. The value carries one bit
  per page in groups of three pages: 0, 8, 16 and 24 show nothing; 1–7 select
  combinations of pages 1–3; 9–15 combinations of pages 4–6; 17–23 of pages
  7–9; and so on to 63 for pages 13–16.
- **Reset:** executing `SCREEN` returns the window, the viewport and the last
  reference point to their initial state; the initial LP is (0, 0) in both
  world and screen coordinates.
- **Colour:** 8 colours in digital RGB. 16-colour display needs the optional
  board on models before the 9821 series and is a DISK-mode feature in the
  manual; its page values differ from the 8-colour ones.
- **Outside this tree:** the 256-colour and higher-resolution modes of later
  hardware cannot be selected with `SCREEN` and are not specified here.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SCREEN` entry, printed
  pp. 210–214. The display-page encoding and the reset rule are also recorded
  in a secondary source taken from the N88-日本語BASIC(86) Ver. 6.2 reference
  manual (NEC, 1991); see `../README.md` references.
- **ROM applicability:** manual contract; ROM measurement pending.
- **In-tree status:** the four mode bounds, monochrome `POINT` result and
  window/viewport/LP reset are exercised in the CPU harness. Active/display
  page selection is not implemented because the graph-LIO `GSCREEN` page
  parameter contract is still UNVERIFIED. The four mode bounds, monochrome
  `POINT` result and state reset pass in both the CPU harness and packaged-ROM
  suite. The clipped drawing fallback executes from the auxiliary code in
  BIOS bank 6.
- **ROM observation:** with `SCREEN 0,0,0,0` in the genuine-ROM test rig,
  the observed graphics-controller command was `0Dh` (display enabled).
  This measured ROM behavior differs from the manual's page-mask description
  above; its applicability to other models remains UNVERIFIED. The clean-room
  implementation accepts zero for both pages; nonzero page values remain
  unsupported pending their graphics-memory and display mapping.

## Tests

- Each of the four modes selects the resolution and monochrome/colour pair
  stated above.
- Active page values above the mode's range are rejected; the error is
  UNVERIFIED.
- Display page 1 shows page 1 only; 3 shows pages 1 and 2 combined; 0 shows
  nothing.
- Writing to the active page while a different page is displayed keeps the
  two separate.
- After `SCREEN`, a drawing statement that relies on the default window,
  viewport or LP behaves as if none had been set, with LP at (0, 0).
- In 200-line modes the default viewport ends at Y=199; in 400-line modes it
  ends at Y=399. A point on that last row is drawable and the next row is
  outside the viewport.
- `POINT(x,y)` returns 1 for a set pixel in monochrome modes, while colour
  modes preserve the three-bit palette value.
