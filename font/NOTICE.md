# Font glyph provenance

(c) @saitamanistan — build documentation for `build_font.py`.
This file records where every glyph in the built image comes
from, per the clean-room rule of spec/font/font.md section 1:
shipped glyphs come from public-domain sources, geometric
generation, original drawing, or -- for the machine-dependent
cells of spec section 2.4 -- the secondary source recorded
below.  No glyph bitmap was copied
from, or traced against, any existing ROM image; reference
material was consulted for code-point coverage and identity
only.

## Base font (public domain)

- Archive: `shinonome-0.9.11p1.tar.bz2`
- Source: http://openlab.jp/efont/dist/shinonome/ (the efont
  project's canonical distribution point)
- SHA-256:
  `95663c95c92ba5765f63ccbdf033eb93b707be01812a989c548db943479c838f`
- Licence: public domain.  The archive's own `LICENSE` file
  states that the fonts in the archive are public domain, with
  per-contributor confirmations collected by the project;
  corroborated by the Japanese Wikipedia article on the
  Shinonome font, whose infobox gives the licence as public
  domain.
- Members used:
  - `bdf/shnmk16.bdf` — 16-dot Gothic, JIS X 0208 (6,879
    glyphs); the kanji area's base.
  - `bdf/shnm8x16r.bdf` — 16-dot, JIS X 0201 (ASCII + halfwidth
    katakana); the ANK area's base.

The archive itself is not stored in this repository; the
Makefile fetches it and verifies the hash above.

### Native 8x8 ASCII font (public domain)

- File: `font8x8_basic.h` (from `dhepper/font8x8`)
- Source: https://raw.githubusercontent.com/dhepper/font8x8/master/font8x8_basic.h
- SHA-256:
  `49d8df366296b203ca3211bc0672cf2a762135bf12710735b6292756b19dffd5`
- Licence: public domain (header states "License: Public Domain",
  based on public-domain IBM VGA 8x8 ROM fonts).
- Coverage used: printable ASCII `0x20..0x7E` in the 8x8 ANK area
  (`0x0000..0x07FF`), bit-reversed per row from LSB-left to the
  PC-98 MSB-left convention.

## Secondary source: GNU Unifont (owner decision, 2026-12-05)

Approved by the project owner on 2026-12-05 as the source
for the machine-dependent cells whose identity is a Unicode
code point and which no public-domain source covers (spec
section 2.4): if a character exists in Unicode, its cell is
filled from the Unicode font.

- Archive: `unifont_jp-18.0.02.bdf.gz` (the Japanese variant
  of GNU Unifont 18.0.02; its forms of the unified
  ideographs are the Japanese ones, matching the CP932 /
  JIS X 0213 identities being filled)
- Source: https://ftp.gnu.org/gnu/unifont/unifont-18.0.02/
- SHA-256:
  `5d591bdd0373d95762142bdf29e26935bce750d1ea2db626607f402c1bf2437a`
- Licence: dual-licensed SIL OFL 1.1 and GPL-2.0-or-later
  with the GNU font embedding exception.  NOT public
  domain; the project takes it under GPL-2.0-or-later, the
  repository's own licence.
- Use: only the glyphs the identity tables name (rows
  89ku..92ku, the 13ku remainder, keisen ten 21, ANK FCh).
  16-wide glyphs are placed as-is; glyphs Unifont draws on
  an 8-wide cell are widened by doubling each pixel column
  for the 16-wide cells, and taken as-is for ANK FCh (that
  area's own width is 8).

Like the base archive, the file is fetched by the Makefile
into `font/vendor/` and is not stored in this repository.

## Identity tables used for mapping

Mapping-first (kaz, 2026-12-04): where a cell's identity is
known and the base font already carries a glyph for that
identity, the build reuses the base glyph instead of drawing a
new one.

- Keisen identities: the published box-drawing element tables
  (JIS X 0208 row 0x28 assignments and the Unicode Box Drawing
  block U+2500..U+254B, whose order the PC-98 rows follow).
- Rows 9ku..12ku (two-byte halfwidth alphanumerics, halfwidth
  kana, halfwidth keisen and punctuation, fullwidth keisen):
  the ku-ten -> Unicode tables in qnighy's gist
  "PC-9800 series machine-dependent characters (JIPS-derived),
  ku 9-12" (glyph reference cited there: aotaka's character
  page).  Cross-reference: the N88-Japanese-BASIC(86) code
  tables reproduced at kiwi-us.com/~ohta/pc88/kanji/ (the PC-98
  two-byte halfwidth set differs from the PC-88 one: no
  hiragana, keisen present, katakana arrangement differs).
- Row 13ku (NEC special characters): identities from the
  published Shift_JIS vendor mapping (SJIS 8740h..879Ch), which
  agrees cell-for-cell with the inventory on GlyphWiki's
  "Group:NEC special characters" page (circled numbers
  U+2460..U+2473, roman numerals U+2160..U+2169, unit
  compounds U+3300..U+33A1 range, era names U+337B..U+337E,
  the parenthesised/circled set, math symbols).  The set is
  largely ratified in JIS X 0213, which the base font does not
  cover.
  - GlyphWiki also offers a generated TrueType font of this
    group (gw6283515).  It was NOT used: the site's licence
    statement could not be verified from the build environment
    (the site refused the fetch, HTTP 403), so its public-
    domain status is unverified here.  Candidate for a later
    pass once the licence is verified from the site itself.
- ANK E0h..FFh identities: the classic PC-98 ANK code table
  (relayed by the project owner, 2026-12-04), ohta's PC-9801
  ANK table, and the NEC graphic-character table in the
  Japanese Wikipedia article on the graph key, as collated by
  the identity investigation (2026-12-04).  The PC-98 sources
  take precedence where they differ from the PC-8001 table:
  - E1h/E2h belong to the double-horizontal-arm family
    (E1h = U+255F, E2h = U+256B); the PC-8001 table's
    vertical-double readings (U+255E/U+256A) are not followed.
  - E9h/EAh: heart (E9h) then diamond (EAh), the PC-98 order.
  - EEh/EFh: diagonal lines U+2571/U+2572 (pixel-verified
    against the published PC-98 chart by the investigation).
  - E7h: DISPUTED (U+25E4 per the PC-8001 table; a different
    silhouette in the PC-98 charts).  Placeholder until a
    primary source settles it.
  - FCh: populated in the genuine ROM (measured) but blank in
    the PC-98 charts; identified at identity level on
    2026-12-05 as U+2572 and filled from Unifont.

## Per-area sources in the built image

- ANK ASCII (20h..7Eh) and halfwidth kana (A1h..DFh): base
  glyphs (JIS X 0201 set).
- ANK C0 mnemonics (01h..1Bh) and arrows (1Ch..1Fh): original
  drawings — two-letter labels in an original 3x5 alphabet
  (VT labelled HM, FF labelled CL, per spec 5.4), arrows drawn
  geometrically.
- ANK graphics (80h..9Fh): pure segment geometry (spec 5.1).
- ANK E0h..F7h: E0h..E3h double-line pieces generated
  geometrically (E1h/E2h in the PC-98 double-arm family);
  E4h..E6h half-triangles and E8h..EBh suits drawn as
  original continuous shapes; E7h placeholder (disputed);
  ECh/EDh and F1h..F7h reuse the base glyph of the same
  identity, narrowed; EEh/EFh diagonal lines; F0h a
  geometric diagonal cross; FCh the Unifont glyph of
  U+2572, taken as drawn (8-wide).
- ANK 8x8 area: derived from the finished 8x16 area by
  OR-merging row pairs (spec 5.3); never an independent source.
- Kanji rows 0x21..0x28 and 0x30..0x74: base glyphs at their
  JIS X 0208 code points.  (Row 0x28 is shipped from the base
  font although the measured genuine ROM leaves it blank; the
  loaders load the full JIS set.)
- Rows 11ku/12ku keisen alignment (corrected by the identity
  investigation): the run is ten 4..79 = U+2500..U+254B in
  order; the published tables skip ten 21, but the
  2026-12-05 re-check identified the ten-21 cell itself as
  U+2511, and it is filled from Unifont (narrowed in 11ku
  like the rest of the run).  (Tables built on the naive
  sequence, including the gist's own 12ku listing, are
  offset from ten 22 on.)  Row 12ku ten 1..3
  and 80..94 are blank in the genuine ROM and are left blank;
  the audit's genuine comparison verifies the existence
  picture (existence only) on every run.
- Row 12ku (fullwidth keisen): mapping-first — the 32
  identities that exist in JIS X 0208 row 0x28 reuse the base
  glyph; the remaining 43 are generated from the Unicode
  box-drawing names with geometry calibrated on the base
  font's own keisen glyphs (light spine at index 7, heavy =
  indices 7..8).
  NOTE for the spec: this inverts the order spec 5.2 states
  (geometric generation for the whole row).  A spec edit to
  record the mapping-first order is warranted.
- Row 11ku: ten 1 is a space (blank).  Ten 2..3 (double-quote
  forms) drawn originally as parallel diagonal strokes.  Ten
  4..79: the row-12ku glyph of the same identity, narrowed to
  the left half.  Ten 80..94 (punctuation): the base glyph of
  the same identity (all exist in JIS X 0208 row 0x21),
  narrowed.
- Row 9ku: the JIS X 0201 halfwidth glyph of the ASCII
  identity in the left half; ten 2, 3, 7 (curly quotes, sharp)
  reuse the narrowed JIS X 0208 glyph of their identity.
- Row 10ku: ten 1..63 are the JIS X 0201 kana in the left
  half; ten 64..94 (extra kana) reuse the narrowed fullwidth
  base glyph of the same identity.
- Row 13ku: 9 cells reuse the base glyph of their identity
  (math symbols in JIS X 0208 row 0x22); circled numbers,
  roman numerals, the No./TEL signs, the fullwidth quote
  forms and the circled-kanji set are original constructions
  (an original 3x5 alphabet and a geometric circle; circled
  kanji use the base kanji scaled inside the circle); the
  remaining cells — chiefly the unit-compound ligatures and
  era names — are filled from Unifont (owner decision,
  2026-12-05).  Ten 31 and 55..62
  have no assigned character in the published mapping and
  are blank in the measured genuine ROM: left blank.  (Ten
  64 is unmapped in the published table but carries ink in
  the genuine ROM, so it takes a placeholder.)
- Row 88ku: blank.  The row is unassigned in the PC-98
  character set and its genuine ROM area is unprogrammed
  (0xFF throughout; established by the 2026-12-05
  re-check), so there is no character to fill.
- Rows 89ku..92ku: filled from Unifont, per the identity
  investigation's table (font/missing-glyphs.md) and the
  owner's decision of 2026-12-05 recorded above.  92ku
  tens 79/80 are unassigned in the mapping and blank in
  the genuine ROM: blank.
- Rows 0x2E, 0x2F, 0x75: blank.  Rows 0x76..0x77 (gaiji):
  blank in the image, RAM-backed at run time (spec 3).

Placeholder cells follow spec 5.6 (a visible cross in the
cell's own width).  They do not satisfy coverage; the audit
counts them as unimplemented.
