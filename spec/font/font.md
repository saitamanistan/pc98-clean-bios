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
  (§2), from geometric generation (§5), or from original
  drawing done for this project (§5).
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
(§5) — techniques and facts, not glyph data.

### 2.3 Provenance

The build records its inputs the way the fork does: the
exact source archive (name, version, and a hash) and the
licences are written into a notice file kept with the
build, not into the image. The image itself carries no
provenance data; there is no header.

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
| 0xE0–0xFF | blank | — |

### 4.2 Kanji area, by JIS row (ku = row − 0x20)

| Rows | Content | Source |
|---|---|---|
| 0x21–0x22 | special characters | base font |
| 0x23 | fullwidth alphanumeric | base font |
| 0x24–0x25 | hiragana, katakana | base font |
| 0x26–0x27 | Greek, Cyrillic | base font |
| 0x28 | keisen (JIS X 0208 line drawing) | base font; geometric fallback (§5.2) |
| 0x29–0x2B | unassigned in JIS X 0208 | blank |
| 0x2C | NEC extension: ruled-line set | geometric (§5.2) |
| 0x2D | NEC extension: special characters | §5.5 |
| 0x2E–0x2F | unassigned in JIS X 0208 | blank |
| 0x30–0x4F | JIS level 1 kanji | base font |
| 0x50–0x74 | JIS level 2 kanji | base font |
| 0x75–0x7C | outside JIS X 0208 | UNVERIFIED inventory (§8) |
| 0x76–0x77 | user-defined (gaiji) area | reserved, blank (§3) |

(Rows 0x75–0x7C and 0x76–0x77 overlap in the table
because the loaders' copy ranges cross the gaiji rows:
0x75 is loaded, 0x76–0x77 are not, 0x78–0x7C are loaded.)

### 4.3 What the base font lacks

By construction the base font cannot supply: the ANK
graphics (0x80–0x9F, PC-98-specific), the C0 mnemonic
symbols as this machine displays them, and the NEC
extension rows 0x2C and 0x2D (not part of JIS X 0208; in
the fork's Unifont-based image these rows are blank).
These are covered by §5.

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
work records 76 assigned cells, 0x24–0x6F) is generated
geometrically in full: single, double and mixed-weight
lines, corners and junctions composed from segments at
the cell's spine positions.

### 5.3 The 8x8 ANK set

Derived from the finished 8x16 set by merging each pair
of pixel rows (logical OR), so the 8x8 set has exactly one
source of truth and the build needs no rasteriser. (The
fork rasterised its 8x8 Latin set and merged row pairs
for the graphics; this project fixes the merging rule for
all codes as a design decision. The genuine 8x8 shapes
are NEC's and are not a target.)

### 5.4 C0 mnemonic symbols (0x01–0x1F)

The machine displays mnemonic symbols for the C0 controls
rather than blanks. Ours are original small-canvas label
glyphs drawn for this project (the fork's generator is
prior art: two-letter labels in a 3x5 alphabet, with arrow
glyphs for 0x1C–0x1F; it also records the machine's
conventions that VT is labelled HM and FF is labelled
CL). Every code 0x01–0x1F is non-blank in both ANK areas.

### 5.5 NEC special characters (row 0x2D)

Not geometric. Where a required shape is identical to a
glyph the base font already supplies at a JIS X 0208 code
point, the build reuses that base glyph (a clean source);
the remaining cells are drawn originally for this
project. The cell inventory itself is UNVERIFIED until
the coverage audit of §7 enumerates it (existence only).

## 6. Build outline

1. Inputs: the recorded Shinonome 16-dot BDF files
   (half-width and full-width sets), per §2.3.
2. Mapping: glyphs are taken by their JIS X 0201 /
   JIS X 0208 codes directly into the §3 layout (ANK
   areas by code, kanji area by the §3 formula).
3. Generation: §5.1, §5.2 and §5.4 glyphs are produced
   by the generation rules; §5.3 derives the 8x8 set;
   §5.5 fills row 0x2D.
4. Assembly: the image is assembled at exactly 0x46800
   bytes, 0x00-filled wherever no glyph is placed, and
   the build fails on any size mismatch.
5. Output: one image, installed under both names
   (`pc98font.bin`, `font.rom`).

## 7. Verification

- **Size and acceptance.** The image is exactly 0x46800
  bytes and is accepted by both loaders (the fork's
  `pc98font.bin` and NP21W's `font.rom`).
- **Coverage audit (self).** Every code point §4 marks
  required is non-blank in the built image; every code
  point §4 marks blank is blank.
- **Coverage comparison (genuine).** Blank/non-blank per
  cell is compared against the genuine ROM image —
  existence only, the one use of the genuine ROM the
  clean-room rules permit here. A cell that is non-blank
  in the genuine ROM and blank in ours is a coverage
  failure; bitmap comparison is prohibited.
- **Rendering check.** The Unicorn demo tool's text view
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
- Rows 0x75 and 0x78–0x7C: loaded by both loaders but
  outside JIS X 0208; their genuine classification and
  inventory are UNVERIFIED. The coverage comparison
  enumerates the non-blank cells; filling them needs a
  clean source per cell and is a build-stage decision.
- Whether the base font's row 0x28 (keisen) set is
  complete; the §5.2 geometric fallback covers any gap
  the coverage audit finds.
- The genuine C0 mnemonic glyph shapes and label set
  (existence is checkable by the coverage comparison;
  ours are original designs per §5.4).
- The genuine state of ANK 0xE0–0xFF (blank in the
  fork's image; expected blank, confirmed by the
  coverage comparison).
- The fill value of unused cells in the genuine ROM
  (ours are 0x00 per §3; not observable through the
  loaders and not needed).
