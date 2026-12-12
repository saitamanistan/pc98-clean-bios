# Character font — specification

Status: specified in `font.md` (2026-12-04); the font
build itself is a separate stage.

- `font.md` — the image layout, the glyph source policy,
  the coverage requirements, the geometric generation
  rules, the build outline, and the verification method.

Glyph policy, in brief: the base glyphs come from a
public-domain bitmap font (Shinonome, 16-dot family);
the glyphs that base lacks — the model-specific ones,
such as the ANK graphics, the keisen line-drawing set and
the NEC special rows — are generated geometrically from
rules or drawn originally for this project. The genuine
font ROM is consulted for coverage (existence) only,
never for bitmaps.

The font is one image shipped under both names:
`pc98font.bin` for the qemu-pc98 fork and `font.rom` for
NP21W (288,768 bytes in both cases).
