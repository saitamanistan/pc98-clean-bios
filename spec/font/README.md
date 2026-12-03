# Character font — specification

Status: not yet specified in detail.

Glyph policy: the base glyphs come from a bitmap font with
no copyright encumbrance (public domain); the glyphs that
base lacks — the model-specific ones, such as the ANK
graphics, the keisen line-drawing set and the NEC special
rows — are generated geometrically from rules, as the
existing generated font in the qemu-pc98 fork already does
for the ANK side.

The font is one image shipped under both names:
`pc98font.bin` for the qemu-pc98 fork and `font.rom` for
NP21W (288,768 bytes in both cases). The exact layout and
generation rules will be specified here.
