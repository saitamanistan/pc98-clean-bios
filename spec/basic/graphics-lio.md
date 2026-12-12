# Graphics statement implementation layers

## Reference architecture

The genuine ROM's graphics path has three distinct layers:

1. **Graph LIO:** resident graphics library called by BASIC drawing
   statements. Its entry table is at F9900h. Each table entry contains
   an interrupt-vector ID and an entry offset in segment F990h. Before
   use, the caller installs the entry offsets in the corresponding
   interrupt vectors. A command is invoked through its software
   interrupt, with a parameter list at DS:BX and the LIO stack at SS:SP.
   The measured statement mapping is:

   | Vector | Name | Role | BASIC statement |
   |---|---|---|---|
   | A0h | GINIT | LIO initialization | no direct statement mapping |
   | A1h | GSCREEN | Screen mode and page | `SCREEN` |
   | A2h | GVIEW | Graphics area / viewport | `SCREEN` |
   | A3h | GCOLOR1 | Foreground, background, border and palette mode | `COLOR` |
   | A4h | GCOLOR2 | Palette number to display color | `COLOR` |
   | A5h | GCLS | Clear graphics area | `CLS` |
   | A6h | GPSET | Write a dot | `PSET`, `PRESET` |
   | A7h | GLINE | Line and rectangle | `LINE` |
   | A8h | GCIRCLE | Circle and ellipse | `CIRCLE` |
   | A9h | GPAINT1 | Boundary fill by color | `PAINT` |
   | AAh | GPAINT2 | Tile-pattern fill | `PAINT` |
   | ABh | GGET | Save screen image | `GET@` (inferred) |
   | ACh | GPUT1 | Restore saved image | `PUT@` (inferred) |
   | ADh | GPUT2 | Restore second image form | `PUT@` (inferred) |
   | AEh | GROLL | Move/scroll screen image | `ROLL` |
   | AFh | GPOINT2 | Read dot palette number | unconfirmed |
   | CEh | GCOPY | Enlarge/copy screen image | no BASIC statement mapping |

   The vector identities, operation names, and measured statement
   mappings above are from the owner's ROM analysis, cross-checked against
   *PC-9800 Technical Data Book BIOS*, chapter 6. `GET@`/`PUT@` mappings
   are inferences; `GPOINT2`'s BASIC caller remains unconfirmed.
2. **BIOS resident services:** the five direct BIOS entries found in
   BASIC's drawing cluster are shared interpreter services, not drawing
   routines. Four are identified as expression evaluation (AB9Eh),
   variable/array name lookup (A3C7h), array-element address calculation
   (A62Bh), and device/file-name scanning (AAD7h). The fifth entry
   (9642h) remains unidentified. Their use from drawing statements is
   for evaluating/parsing arguments; actual drawing goes to graph LIO.
3. **INT 18h graphics functions (AH=40h–4Dh):** UCW-based services
   exposed for DOS applications. The genuine BASIC does not call any of
   them. AH=40h–4Ah cover graphics display, mode/area, palette/border,
   dots, vectors, arcs, character tiles and drawing mode; 4Bh–4Ch and
   4Eh–4Fh are unprovided return stubs; 4Dh controls the 9821 PEGC
   256-colour mode.

These facts are from the current static/reference analysis and the
project owner's investigation. The interface and table format are
described in *PC-9800 Technical Data Book BIOS*, chapter 6 (printed
pp. 134–138 and the per-command entries). No implementation code is
reproduced here.

## Contract still being established

The following details remain **UNVERIFIED** pending the ongoing routine
analysis:

- Per-entry parameter-list layout, required fields, register/flag effects,
  and return/error behavior for A0h–AFh and CEh.
- Argument structures, coordinate units, clipping, error returns and
  work-area side effects for each graph LIO operation.
- Full contracts of the five BIOS resident interpreter services used
  while parsing drawing statements.
- Which entry points and BIOS services are required for each supported
  BASIC graphics statement and mode.
- Compatibility of the F9900h table and the 96 KiB image layout across
  the intended PC-98 generations and emulators.

Until these contracts are recorded and tested, the in-tree graphics
implementation is not reference-conformant: its hardware MDL currently
uses INT 18h AH=45h/46h and computes line/shape pixels itself. Those
paths are implementation behavior, not evidence for the genuine ROM's
architecture. The CPU harness mirrors that implementation boundary and
does not verify graph LIO compatibility.

## GCIRCLE (A8h) parameter contract

For the original PC-9801-compatible GCIRCLE list, DS names the graph-LIO
work area, SS:SP names its stack, and BX points to this list:

| Offset | Field | Meaning |
|---:|---|---|
| +0 | CX | center X |
| +2 | CY | center Y |
| +4 | RX | horizontal radius |
| +6 | RY | vertical radius |
| +8 | palette | 00h–07h, or FFh for foreground |
| +9 | flags | start/end/radial behavior |
| +10 | SX | start point X |
| +12 | SY | start point Y |
| +14 | EX | end point X |
| +16 | EY | end point Y |

Flag bits 0–4 are: start point present, start radius line present, end
point present, end radius line present, and draw only the coincident
start/end point. Without start/end points, the entire ellipse is drawn;
with points, drawing proceeds from start to end around the left side. The
start/end points must lie on the ellipse. If the two points coincide and
the draw-one-point flag is clear, the entire ellipse is drawn. The LIO
clips to the active viewport and returns AH=00h on success. Other values
are unverified for the original PC-9801 baseline.

On later models the same list adds flag bit 5 for fill and bit 6 for tile
fill, followed by fill color/tile data beginning at +18. For an arc with
fill enabled, the result is a filled sector. This extended layout is
outside the original-PC-9801 contract.

**Evidence:** *PC-9800 Technical Data Book BIOS*, 1992, chapter 6,
GCIRCLE entry, printed pp. 156–157. The clean BIOS implementation will
use this parameter layout for its A8h service.

## Tests

- **Planned:** exercise the BASIC graphics statements through the
  graph-LIO entry points and BIOS resident services after their register
  contracts and test setup are specified.
- Existing `gfx_*` tests cover the current in-tree behavior only; they
  do not establish compatibility with the genuine LIO interface.

## Code-derived records (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b`
(`src/bios/lio.c`). These describe THIS implementation; genuine
behaviour is UNVERIFIED for each item.

- **Fill is implemented.** The GCIRCLE section above places the
  flag-bit-5 fill and the +18 fill colour outside the
  original-PC-9801 contract (a later-model extension). The in-tree
  service implements it: flags bit 5 triggers a scanline ellipse
  fill using the +18 fill colour (not the outline colour), rows
  clipped to y in [0,399], columns to x in [0,639], each pixel
  gated by the arc-containment test (`lio.c:104-125`). Under the
  project's generation policy (AGENTS.md rule 9, VM/VX era in
  scope) this is a deliberate later-generation inclusion, recorded
  here because the contract section above does not carry it.
- **Error and colour defaults.** A palette value of FFh is
  replaced by 7; a negative radius returns AH=06h with AL
  preserved and draws nothing; success returns AH=00h
  (`lio.c:98-102, 153`). The contract above fixes AH=00h on
  success and leaves other values unverified.
- **Mechanisms.** Arc containment uses a cross-product test on
  the start/end vectors, with the bit-4 special case (start == end
  contains only that single point); flags bit 1 draws a Bresenham
  line centre-to-start and bit 3 centre-to-end, both in the
  outline colour (`lio.c:29-45, 151-152`). The outline is a
  midpoint-circle walk over the major radius with per-point aspect
  scaling (truncating division), plotted through the REPLACE
  plane operation (`lio.c:47-59, 127-150`).

## Divergence note (reverse audit, 2026-12-06)

This sheet (and `spec/bios/bios-functions.md`) describes the
graph-LIO vectors as installed by the caller once it has set up
the F9900h table. The implementation's POST instead pre-installs
the A8h vector unconditionally (`src/bios/post.c:178` sets
IVT[A8h] = the GCIRCLE entry). Recorded as a divergence between
the sheets and the code; neither side has been changed.
