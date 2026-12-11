# Character font — image layout, glyph sources, generation rules

Status: specified (2026-12-04). The font build itself is a
separate stage; this sheet is its source of truth. It covers
the one font image the project ships under two names —
`pc98font.bin` for the qemu-pc98 fork and `font.rom` for
NP21W — which are the same bytes under both names (both
loaders read the identical layout; see §3).

## 1. Clean-room rules for the font

The font is program data, and the clean-room discipline of
`AGENTS.md` applies to it unchanged:

- The genuine NEC font ROM may be consulted only at spec
  level: which code points carry a glyph (coverage), never
  the bitmaps. No genuine glyph is copied, traced, or
  paraphrased into the deliverable, in whole or in part.
- Every shipped glyph comes from a public-domain source
  (§2), from geometric generation (§5), from original
  drawing done for this project (§5), or -- for the
  machine-dependent cells whose identity is a Unicode
  code point and which no public-domain source covers --
  from the secondary source of §2.4 (owner decision,
  2026-12-05).
- Code-point coverage is the requirement; glyph *shapes*
  are not. The base font follows its own edition of the
  character set, and shape differences from the genuine ROM
  (for example between JIS X 0208 editions) are expected
  and acceptable.

## 2. Source policy

### 2.1 Base font: Shinonome (東雲フォント), 16-dot family

The base glyphs come from the Shinonome bitmap font family
(/efont/ — the Electronic Font Open Laboratory; original
author Yasuhiko Furukawa), distributed as BDF, in its
16-dot size: the half-width set supplies the 8x16 ANK
glyphs, the full-width set the 16x16 kanji glyphs, and its
JIS X 0201 set the halfwidth katakana.

Licence — verified public domain. The font archive's own
licence statement declares all font data, documents and
scripts in the archive to be public domain (with the note
that, copyright abandonment being legally impossible in
Japan, the statement operates as an unrestricted grant).
The public-domain status is corroborated by the family's
reference summaries. This satisfies the project rule that
the font base be public-domain material.

Shinonome covers JIS X 0201 and JIS X 0208 (levels 1 and 2).
It does not contain the PC-98-specific material of §4.3;
that is generated or drawn, never taken from another font.

### 2.2 What the fork used, and why this project does not

The qemu-pc98 fork's checked-in image is generated from
GNU Unifont Japanese (dual-licensed SIL OFL 1.1 and
GPL-2.0-or-later with the font embedding exception), with
DejaVu Sans Mono (Bitstream licence; the DejaVu changes
are public domain) for the legacy 8x8 ANK set. That is
licence-clean for the fork, but it is not public-domain
material, so it does not meet this project's source rule
for the font base. The fork's generator remains prior art
for the *layout* (§3) and for the geometric ANK graphics
(§5) — techniques and facts, not glyph data.  (For the
machine-dependent cells only, the owner later approved
Unifont as a secondary source in its own right; see
§2.4.)

### 2.3 Provenance

The build records its inputs the way the fork does: the
exact source archive (name, version, and a hash) and the
licences are written into a notice file kept with the
build, not into the image. The image itself carries no
provenance data; there is no header.

### 2.4 Secondary source: GNU Unifont (owner decision, 2026-12-05)

The base font stays Shinonome (§2.1).  For the
machine-dependent cells of §4 — the NEC extension rows
and the populated ANK graphics cells — whose identity
is a Unicode code point and which no public-domain
source covers, the project owner decided on 2026-12-05
that the build takes the glyph from GNU Unifont: if a
character exists in Unicode, its cell is filled from
the Unicode font.  A cell with no Unicode character
(unassigned in the PC-98 character set) is blank,
never a placeholder.

Unifont is dual-licensed SIL OFL 1.1 and GPL-2.0-or-
later with the GNU font embedding exception; it is not
public domain, which is why its use needed this
decision.  The project takes it under GPL-2.0-or-later,
the repository's own licence.  The build uses the
Japanese variant (unifont_jp): its forms of the unified
ideographs are the Japanese ones, and the identities
being filled are the Japanese (CP932 / JIS X 0213) set.
The exact archive, version and hash are recorded in
the font build's NOTICE.md, like the base archive
(§2.3).

## 3. Image layout

Total size: exactly 0x46800 bytes (288,768). Both loaders
reject or ignore a file of any other size; exact size is
the packaging contract. There is no checksum (unlike the
BASIC bank, the font image has no sum convention).

| Range | Content |
|---|---|
| 0x00000–0x007FF | ANK 8x8: 256 glyphs x 8 bytes |
| 0x00800–0x017FF | ANK 8x16: 256 glyphs x 16 bytes |
| 0x01800–0x467FF | Kanji 16x16: JIS X 0208 rows 0x21–0x7C |

ANK areas: one byte per pixel row, MSB is the leftmost
pixel. The 8x8 glyph for code `c` is at `c * 8`; the 8x16
glyph at `0x800 + c * 16`. (The loaders read the 8x16 area
as two 128-glyph halves, 0x0800 and 0x1000; that is a
loader detail, not a layout boundary.)

Kanji area: each JIS row reserves 0x60 (96) glyph slots of
32 bytes — a row stride of 0xC00 bytes — for cells
0x20–0x7F. Slots 0 (cell 0x20) and 0x5F (cell 0x7F) are
blank boundary cells; the assigned cells 0x21–0x7E occupy
slots 1–0x5E. The glyph for JIS code (row, cell) is at:

    0x1800 + (row - 0x21) * 0xC00 + (cell - 0x20) * 32

Within a glyph, storage is split by half: bytes 0–15 are
the left half (one byte per row, MSB leftmost), bytes
16–31 the right half. Rows are stored top to bottom.

Rows 0x76 and 0x77 are the user-defined character (gaiji)
area. Their slots are reserved in the image and blank;
neither loader loads them (both loaders copy rows
0x21–0x75 and 0x78–0x7C only), and the machine's CG
window accepts pattern writes for exactly this area — it
is RAM-backed at run time, not ROM content.

Unused and reserved cells are 0x00-filled.

Loader evidence for this layout: the fork's display code
(`font_init` / `kanji_copy`, file size constant 0x46800)
and NP21W's font loader (file size constant 0x46800, the
same offsets and the same kanji row ranges) agree on every
offset above. NP21W groups the kanji rows as a first group
(rows 0x21–0x4F), a second group (0x50–0x75) and a third
group (0x78–0x7C), skipping the gaiji rows.

## 4. Coverage requirements

"Required" below means: the finished image carries a
non-blank glyph at that code point. Blank means blank by
design (unassigned, boundary, reserved).

### 4.1 ANK 8x16 (and the 8x8 set, §5.3)

| Codes | Content | Source |
|---|---|---|
| 0x00 | blank | — |
| 0x01–0x1F | C0 mnemonic symbols | original drawing (§5.4) |
| 0x20–0x7E | ASCII printable | base font |
| 0x7F | blank | — |
| 0x80–0x9F | ANK graphics (block fills, bars, box drawing, arcs) | geometric (§5.1) |
| 0xA0 | blank | — |
| 0xA1–0xDF | halfwidth katakana | base font (JIS X 0201 set) |
| 0xE0–0xEF, 0xF0–0xF7, 0xFC | populated in the genuine ROM (measured, §4.4); the remaining 0xE0–0xFF cells are blank | original drawing (build-stage) |

### 4.2 Kanji area, by JIS row (ku = row − 0x20)

| Rows | Content | Source |
|---|---|---|
| 0x21–0x22 | special characters | base font |
| 0x23 | fullwidth alphanumeric | base font |
| 0x24–0x25 | hiragana, katakana | base font |
| 0x26–0x27 | Greek, Cyrillic | base font |
| 0x28 | keisen (JIS X 0208 line drawing) | base font; geometric fallback (§5.2) |
| 0x29–0x2B | NEC extension block, ku 9–11 (measured, §4.4) | §5.5 |
| 0x2C | NEC extension: ruled-line set | base-font reuse via identity map, then geometric (§5.2) |
| 0x2D | NEC extension: special characters | §5.5 |
| 0x2E–0x2F | unassigned in JIS X 0208 | blank |
| 0x30–0x4F | JIS level 1 kanji | base font |
| 0x50–0x74 | JIS level 2 kanji | base font |
| 0x75 | reserved (new JIS), unused in the genuine ROM | blank (measured, §4.4) |
| 0x78 | ku 88: unassigned in the PC-98 character set; the genuine ROM area is unprogrammed (measured, §4.4) | blank |
| 0x79–0x7C | NEC-selected IBM extension characters, ku 89–92 (measured, §4.4) | Unifont via identity map (§2.4, §5.5); ku 92 tens 79/80 unassigned — blank |
| 0x76–0x77 | user-defined (gaiji) area | reserved, blank (§3) |

(Rows 0x75–0x7C and 0x76–0x77 overlap in the table
because the loaders' copy ranges cross the gaiji rows:
0x75 is loaded, 0x76–0x77 are not, 0x78–0x7C are loaded.)

### 4.3 What the base font lacks

By construction the base font cannot supply: the ANK
graphics (0x80–0x9F, PC-98-specific), the C0 mnemonic
symbols as this machine displays them, the populated
ANK cells at 0xE0–0xFF (§4.1), and the NEC extension
rows 0x29–0x2D and 0x79–0x7C (not part of JIS X 0208;
in the fork's Unifont-based image these rows are
blank; row 0x78 is unassigned and blank by design).
These are covered by §5.

### 4.4 Measured genuine coverage (2026-12-04)

Measured by a coverage-only existence scan of the
genuine font ROM: blank vs non-blank per cell, the one
use of the genuine ROM §1 permits. No bitmap was
compared or copied. Counts below are non-blank cells;
"fork" is the fork's generated image.

- Rows 0x78–0x7C (ku 88–92, the NEC-selected IBM
  extension characters): genuine populates 475 cells
  (per row 96, 95, 95, 96, 93); the fork populates 0.
  A coverage requirement for our build (§4.2).
  Correction (2026-12-05): row 0x78's 96 counted cells
  are the row's uniform 0xFF fill — the erased,
  unprogrammed state of that ROM area — not glyphs; ku
  88 is unassigned in the PC-98 character set, and the
  row is blank by design in our build (§4.2).  The
  coverage requirement stands for rows 0x79–0x7C (379
  genuine-populated cells; the 374 identified cells
  among them are the required ones, §5.5).
- Rows 0x29–0x2B (ku 9–11) belong to the NEC extension
  block ku 9–13, alongside ku 12 (row 0x2C) and ku 13
  (row 0x2D): genuine populates 94, 94 and 93 cells;
  the fork populates 0. A coverage requirement for
  our build (§4.2).
- ANK 0xE0–0xFF: the genuine ROM carries 25 non-blank
  glyphs (0xE0–0xEF, 0xF0–0xF7, 0xFC) in both the 8x8
  and the 8x16 areas; the fork carries 0. This
  corrects the earlier expectation that the range was
  blank (§4.1).
- Row 0x75 (ku 85): genuine 0/96 — blank, settled.
  The row is reserved for the new JIS and unused in
  this ROM.
- Gaiji rows 0x76–0x77: genuine 0/96 and fork 0/96,
  consistent with the RAM-backed reservation of §3.
- C0 control pictures (ANK 0x01–0x1F): genuine 31/32
  and fork 31/32 (0x00 blank in both). The §4.1
  requirement is confirmed, and the geometric /
  original-drawing approach of §5.4 satisfies it.

Side observations from the same scan (fork extras, not
gaps): row 0x22 genuine 14 vs fork 53; row 0x28
genuine 0 vs fork 32; row 0x74 genuine 0 vs fork 6.
Halfwidth katakana in the 8x8 area: genuine 63/64 vs
fork 62/64.

## 5. Generation and drawing rules

The rules here are requirements on the result, stated so
the build is deterministic and reproducible from the
recorded inputs; they describe shapes by their geometry,
never by reference to a genuine glyph.

### 5.1 ANK graphics (0x80–0x9F)

Pure segment geometry in the 8-wide cell, as in the
fork's generator (prior art): lower block fills growing
from the bottom, left-aligned vertical bars growing in
width, horizontal and vertical rules on the cell's spine
lines, T and corner junctions composed from the spine
segments, and the four diagonal/arc glyphs as fixed
segment sequences. Every code 0x80–0x9F is non-blank.

### 5.2 Keisen

Row 0x28 is JIS X 0208 line drawing and is expected from
the base font; any cell the base lacks is generated by
the same segment method as §5.1 at 16-wide size. Row
0x2C (the NEC ruled-line extension; the fork-side mapping
work records 76 assigned cells, 0x24–0x6F) follows the
mapping-first order (kaz, 2026-12-04), the same order
§5.5 states for the extension rows. First, a cell whose
identity exists in JIS X 0208 row 0x28 reuses the base
font's glyph for that identity, taken through the
identity map. Second, the remaining assigned cells are
generated geometrically: single, double and mixed-weight
lines, corners and junctions composed from segments at
the cell's spine positions, with the geometry calibrated
on the base font's own keisen glyphs. Last, any assigned
cell neither route covers takes the §5.6 placeholder.
As built in c08ff00, 32 cells take the reuse route and
43 the geometric route. (This section originally had
the whole row generated geometrically; the build
inverted that order, and the text now records the
build.)

### 5.3 The 8x8 ANK set

Printable ASCII (`0x20..0x7E`) uses a native 8x8 public-domain
bitmap font (`dhepper/font8x8`, `font8x8_basic.h`, bit-reversed
from LSB-left to the PC-98 MSB-left row layout) so that glyphs
drawn specifically for an 8-row matrix are not degraded by 2:1
vertical OR-merging. All other 8x8 codes (`0x00..0x1F`, `0x7F..0xFF`)
are derived from the finished 8x16 set by merging each pair of pixel
rows (logical OR). (The genuine 8x8 shapes are NEC's and are not a
target.)

### 5.4 C0 mnemonic symbols (0x01–0x1F)

The machine displays mnemonic symbols for the C0 controls
rather than blanks. Ours are original small-canvas label
glyphs drawn for this project (the fork's generator is
prior art: two-letter labels in a 3x5 alphabet, with arrow
glyphs for 0x1C–0x1F; it also records the machine's
conventions that VT is labelled HM and FF is labelled
CL). Every code 0x01–0x1F is non-blank in both ANK areas.

### 5.5 NEC extension rows (0x29–0x2D, 0x79–0x7C)

Not geometric. Where a required shape is identical to a
glyph the base font already supplies at a JIS X 0208 code
point, the build reuses that base glyph (a clean source);
the remaining cells are drawn originally for this
project. The cell inventories of rows 0x29–0x2B and
0x79–0x7C are measured (§4.4); the row 0x2D inventory
itself is UNVERIFIED until the coverage audit of §7
enumerates it (existence only).

Where a cell's identity is a Unicode code point and
neither the base font nor an original drawing covers
it, the build takes the GNU Unifont glyph of that code
point (§2.4, the owner's rule of 2026-12-05).  As
built, this route fills rows 0x79–0x7C wholesale (per
the identity map), the row 0x2D cells the reuse and
drawing routes do not reach, the keisen ten-21 cell
(U+2511, in the §5.2 run) and ANK FCh (U+2572).

### 5.6 Placeholders for not-yet-made glyphs

A code point §4 marks required whose glyph is not yet
made — no base-font glyph, and no rule in §5.1–§5.5 has
produced one yet — is filled with a visible placeholder
glyph, a ×-like mark (two diagonal strokes spanning the
cell, in the cell's own width), instead of being left
blank. The placeholder exists so unimplemented coverage
is visible at a glance while debugging, for example in
the character chart of §7's rendering check, where a
placeholder cell cannot be mistaken for a blank-by-design
cell. Cells that are blank by design (unassigned,
boundary, reserved) stay blank; the placeholder never
goes there.

The placeholder is a build state, not a glyph: it does
not satisfy the §4 requirement. The §7 coverage audit
recognises the placeholder pattern, reports every cell
still carrying it as unimplemented, and a finished image
is expected to carry none in required cells.

The owner's rule (2026-12-05) bounds the placeholder's
use from the other side: a required cell whose identity
is a known Unicode code point takes the Unicode glyph
(§2.4) instead of waiting as a placeholder, and a cell
with no character (unassigned) is blank by design, so
the placeholder never goes there either.  (The
wholesale placeholder fill of rows 0x78–0x7C predated
the rule; row 0x78 is unassigned and has been blank
since the rule landed.)

## 6. Build outline

1. Inputs: the recorded Shinonome 16-dot BDF files
   (half-width and full-width sets) and `font8x8_basic.h`
   (public-domain native 8x8 ASCII), per §2.3 and §5.3,
   and the recorded GNU Unifont BDF (Japanese variant),
   per §2.4.
2. Mapping: glyphs are taken by their JIS X 0201 /
   JIS X 0208 codes directly into the §3 layout (ANK
   areas by code, kanji area by the §3 formula).
3. Generation: §5.1, §5.2 and §5.4 glyphs are produced
   by the generation rules; §5.3 derives the 8x8 set;
   §5.5 fills row 0x2D.
4. Assembly: the image is assembled at exactly 0x46800
   bytes, 0x00-filled wherever no glyph is placed (with
   the §5.6 placeholder in required cells whose glyph
   is not yet made), and the build fails on any size
   mismatch.
5. Output: one image, installed under both names
   (`pc98font.bin`, `font.rom`).

## 7. Verification

- **Size and acceptance.** The image is exactly 0x46800
  bytes and is accepted by both loaders (the fork's
  `pc98font.bin` and NP21W's `font.rom`).
- **Coverage audit (self).** Every code point §4 marks
  required is non-blank in the built image and is not
  the §5.6 placeholder; cells still carrying the
  placeholder are reported as unimplemented. Every code
  point §4 marks blank is blank.
- **Coverage comparison (genuine).** Blank/non-blank per
  cell is compared against the genuine ROM image —
  existence only, the one use of the genuine ROM the
  clean-room rules permit here. A cell that is non-blank
  in the genuine ROM and blank — or placeholder-only —
  in ours is a coverage failure; bitmap comparison is
  prohibited.
- **Rendering check.** The PC-98 BASIC tool's text view
  renders a character chart from the built image —
  ASCII, ANK graphics, halfwidth kana, keisen, the NEC
  rows, and level 1 / level 2 kanji — and the chart is
  inspected cell by cell. This catches offset-mapping
  errors that blank checks cannot (the method was first
  exercised on 2026-12-04 against the fork's image).
- **Boot check.** A boot to the BASIC prompt with the
  built font on both emulators, with kanji text displayed.

## 8. UNVERIFIED

- The exact Shinonome archive members that carry the
  8x16 half-width set and the JIS X 0201 halfwidth
  katakana at the 16-dot size; to be confirmed from the
  archive at build time. (The licence status is verified;
  see §2.1.)
- The row 0x2D inventory: which cells the genuine ROM
  fills. Settled by the §7 coverage comparison
  (existence only) at build time.
- Clean sources for the measured NEC extension rows
  (§4.4) and the populated ANK 0xE0–0xFF cells.
  SETTLED 2026-12-05: the secondary source of §2.4
  covers every identified cell these areas still
  lacked.  ANK E7h alone remains open — its identity
  is disputed, not its source.
- Whether the base font's row 0x28 (keisen) set is
  complete; the §5.2 geometric fallback covers any gap
  the coverage audit finds.
- The genuine C0 mnemonic glyph shapes and label set.
  Existence is measured (§4.4: all 31 cells populated);
  the shapes are NEC's and not a target — ours are
  original designs per §5.4.
- The fill value of unused cells in the genuine ROM
  (ours are 0x00 per §3; not observable through the
  loaders and not needed).
