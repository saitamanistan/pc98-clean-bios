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

### GSCREEN probe used by a disk program

With a local genuine ROM after BASIC boot, `INT A1h` with DS:BX pointing
to words `0000h,0000h` wrote A6=00h and A2=0Dh. With words
`0000h,0100h`, it additionally wrote A4=00h, 68=02h then 09h,
A2=4Bh, A0=01h, A2=70h, and A0=00h,00h,00h,19h. These are
specific observed inputs; the general parameter and error contracts
remain UNVERIFIED.

On the dedicated 400-line path, the title program requests words
`0003h,0100h`. The genuine title state displays 400 lines from
address 0 on graphics page 0 with a one-line character raster.
The clean handler configures the existing BIOS 400-line area for this
request, while `0003h,0000h` uses the page-0 display-enable path.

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

## F9900h entry table (implementation record, 2026-12-19)

The clean ROM publishes the graph-LIO entry table at physical
F9900h (`F990:0000`, bank-7 offset 1900h). The layout follows the
genuine table: byte 0 is the entry count, bytes 1-3 are zero, and
each record is two little-endian words (interrupt-vector ID, handler
offset within segment F990h). The clean table advertises contiguous slots `A0h–ADh` (14 records:
count `0Eh`); `AEh–AFh` and `CEh` remain omitted. Contiguous
ordering is required because DOS callers such as `JW_CAD` v2.22H
install slot `i` directly into `IVT[A0h + i]` by reading offset
`F990:(i*4 + 6)` without matching vector IDs. `A9h–ACh` and `ADh`
(`GPUT2`) currently route to a minimal `AH=00h` (AL preserved)
no-op stub pending verification of their full parameter contracts.

The table and its F990-segment trampolines are assembled in
`bios/src/bios/lio_table.asm`. Each trampoline is a far jump to the
existing F800 entry point (`EA offset F800`), so the table reaches
the same handlers POST installs. `build_ow_bios.py` pads the
main-image code before `LIO_F990` so the table lands exactly at
bank-7 offset 1900h; this requires splitting `graphics.obj`,
`int1a.obj`, `int19.obj` and `fd.obj` into a `CODE_HI` class placed
after the table so the main image remains under 4000h.

DOS callers re-install graph-LIO vectors from this table after
`IO.SYS` clears the high vectors: a program that reads the count
and records and writes `vector -> F990:offset` into the IVT can then
invoke the services without hitting the DOS `Int trap halt` vector.
The BIOS-side A1h handler is the minimal measured GSCREEN form
(`lio_gscreen_entry_`); the BASIC bank still installs its own A1h
vector when it starts.

## Divergence note (reverse audit, 2026-12-06)

This sheet (and `spec/bios/bios-functions.md`) describes the
graph-LIO vectors as installed by the caller once it has set up
the F9900h table. The implementation's POST instead pre-installs
the A8h vector unconditionally (`src/bios/post.c:178` sets
IVT[A8h] = the GCIRCLE entry). Recorded as a divergence between
the sheets and the code; neither side has been changed.

## Session services (implementation record, 2026-12-18)

Implemented in `src/bios/lio.c` (the whole module is linked
into the CODE_LIO section; `src/bios/build_ow_bios.py` places
it at bank-7 offset 6600h, in the slack after the BASIC cold
image, and `src/pack.py` rejects a cold image that reaches
it). POST pre-installs the vectors A0h, A1h, A2h-A8h and
publishes the GINIT defaults in the state cells — an
extension of the divergence recorded below. The BIOS-side
A1h handler is the minimal measured GSCREEN form shared with
the BASIC bank handler; when BASIC boots it installs its own
A1h vector at 9000:xxxx.

Parameter contracts are the ones this sheet's reference
architecture names, evidenced by *PC-9800 Technical Data
Book BIOS* (1992) ch. 6 and *PC-Techknow 9800* (1983) 4-6
(both via Internet Archive). Where the two books differ or
the OCR is ambiguous, the choice taken is recorded inline.

- **State cells** (work area, project-defined at 05D0h;
  `spec/memory-map.md`): foreground palette (def 7),
  background palette (def 0), border colour code (def 0),
  palette mode (def 0), GSCREEN mode / switch / active page
  (def 0/0/0), display page (def 1), viewport X1/Y1/X2/Y2
  (def 0/0/639/399). All drawing services clip to the
  viewport; GCIRCLE's plots are clipped by it too.
- **GINIT (A0h)**: no parameter list. Resets the state cells
  to the defaults, programs the digital identity palette map
  (ports A8h/AAh/ACh/AEh = 37h/15h/26h/04h), border code 0,
  and clears the screen planes with the background palette.
- **GVIEW (A2h)**: +0/+2/+4/+6 X1/Y1/X2/Y2 signed words,
  +8 fill palette (FFh none), +9 frame palette (FFh none).
  An invalid rectangle (outside the screen, or X1>=X2 /
  Y1>=Y2) returns AH=05h and changes nothing.
- **GCOLOR1 (A3h)**: +1 background, +2 border, +3 foreground
  (FFh keeps), +5 palette mode (the TDB offset; the byte at
  +4 is unused). Palette mode 1/2 also sets the analog
  palette bit of port 6Ah.
- **GCOLOR2 (A4h)**: palette mode 0 takes the original
  layout (+0 number, +1 colour code byte) and rewrites the
  matching digital palette register nibble (AE: 0/4,
  AA: 1/5, AC: 2/6, A8: 3/7; the lower number of a pair
  takes the high nibble). Modes 1/2 take the TDB layout
  (+0 number, +2 colour code word 0x0GRB) and program the
  analog registers (A8h index; ACh R, AAh G, AEh B).
- **GCLS (A5h)**: no parameter list; fills the viewport
  with the background palette.
- **GPSET (A6h)**: entry AH selects the omitted-colour
  default (1 foreground / 2 background); +0 X, +2 Y signed
  words, +4 palette (FFh = the AH default).
- **GLINE (A7h)**: +0..+6 endpoints, +8 palette (FFh =
  foreground), +9 draw code (0 line / 1 box outline /
  2 box fill; other values return AH=05h), +0A style switch,
  +0B/+0C style Lo/Hi (the pattern's first dot is the MSB of
  the 16-bit pattern). Box-fill is clipped to the viewport.
- **GCIRCLE (A8h)**: the FFh colour now resolves to the
  saved foreground palette (the 2026-12-06 record above
  described the earlier fixed 7).

Verified 2026-12-18 by a Unicorn probe over the built banks
(POST IVT registration, state defaults, GCOLOR1/GPSET/GLINE/
GVIEW/GCLS/GINIT behaviour and the GCIRCLE FFh resolution
all pass). GCOLOR2's register writes are code-reviewed only.
GPAINT1/2, GGET, GPUT1/2, GROLL, GPOINT2, GCOPY remain
unimplemented: their parameter contracts are UNVERIFIED in
this sheet.

## GSCREEN generalisation (implementation record, 2026-12-18)

The BASIC bank's INT A1h handler (bios/basic/src/
entry_boot.asm) now parses the four parameter bytes
(mode / switch / active page / display page) with FFh =
keep, resolved against the graph-LIO state cells above.
The two genuine-observed port sequences are preserved byte
for byte: the all-zero state takes the short form (draw
page 0 + START), and (0,0,0,1) takes the full form recorded
in the probe section. Generalised from the TDB contract:
switch 2/3 (hide) issues STOP instead of START, the active
page drives the draw bank (A6h, value AND 1), colour modes
(0/3) write the 68h pair, mono modes (1/2) skip it, the
400-line modes take the CSRFORM/SCROLL parameters of the
BIOS's INT 18h AH=42h 400-line route, and a mode byte above
3 returns AH=05h with no processing. The display page is
recorded in its state cell only: the observed full form
writes display bank 0 for page 1, and how the genuine
handler applies the page beyond that is UNVERIFIED.
Verified 2026-12-18 by a Unicorn probe over the built banks
(both observed sequences reproduced exactly; keep / hide /
active / invalid / 400-line cases pass). BASIC's COLOR
statement now also reaches the LIO foreground cell: the
ROM backend mdl_gfx_set_foreground calls GCOLOR1 with
only the foreground field set (probe-verified through
COLOR ,,,n).

## Remaining Graph-LIO vectors & GPUT2 (implementation record, 2026-12-31)

- `LIO_F990` (`F990:0000`) now advertises all 16 entries (`A0h`-`AFh`, count `10h`), and POST installs `IVT[A0h..AFh]`.
- **GPUT2 (`ADh`)**: draws ANK 8x16 (`00xxh`), ANK 8x8 (`01xxh`, row-OR of `2*row` and `2*row+1` from 8x16 CGROM), and JIS 16x16 (`>=2121h`) through ports `A1h`/`A3h`/`A5h`/`A9h`. Switches port `68h` to `0Bh` (dot access) before ANK reads and restores `0Ah` afterward so `pc98-gui` and NP21/W read the same 8x16 font table.
- **GPAINT1 (`A9h`)**: bounded scanline boundary fill within the viewport (`+0 X, +2 Y, +4 fill, +5 border`, `FFh` = foreground). Exact stack/seed limits and error codes remain `UNVERIFIED`.
- **GPAINT2 (`AAh`)**: registered entry returning `AH=00h`; tile-pointer parameter layout remains `UNVERIFIED`.
- **GGET (`ABh`) / GPUT1 (`ACh`)**: registered entries validating screen bounds (returning `AH=05h` when out of bounds, `AH=00h` otherwise); far-buffer transfer layout remains `UNVERIFIED` (no memory transfer performed).
- **GROLL (`AEh`)**: vertical viewport scroll (`+0 dy`) filling exposed rows with background palette. Full multi-axis/direction layout remains `UNVERIFIED`.
- **GPOINT2 (`AFh`)**: reads palette number `0..7` at `(+0 X, +2 Y)` into `AL` (`FFh` if outside viewport), `AH=00h`.
- `CODE_LIO` sits at bank-7 offset `6180h` (ahead of `CODE_FD` at `7500h`).
