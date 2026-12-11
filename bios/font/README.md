# font/ — the project's own PC-98 font image

Build tooling for the clean-room kanji ROM image specified in
[spec/font/font.md](../spec/font/font.md).  The builder reads
the public-domain Shinonome 16-dot BDFs and the GNU Unifont
BDF (the secondary source of spec section 2.4; see NOTICE.md
for the exact archives, their licences and the per-area glyph
sources), maps them into the ROM layout of spec section 3,
generates or draws the areas of spec section 5, fills unmade
required cells with the section 5.6 placeholder, and writes
the 288,768-byte image.

## Build

    make            # fetch the recorded archives, verify
                    # their SHA-256, and build
    make audit      # spec section 7 self-audit

Outputs (not committed; `build/` is git-ignored, the same
convention as the generated BIOS banks):

    build/font/pc98font.bin   # fork loader name
    build/font/font.rom       # NP21W loader name (identical)
    build/font/manifest.json  # per-area source tallies

The fetched archive lives in `font/vendor/` (git-ignored,
kept out of the repository per the project's source policy);
delete it by hand to force a re-fetch.

## Files

- `build_font.py` — the builder.  Inputs: the two Shinonome
  BDFs and the Unifont BDF.
- `audit_font.py` — the section 7 self-audit: size, required /
  blank-by-design coverage, placeholder accounting (counted as
  unimplemented), the 8x8 derivation check, and an optional
  existence-only comparison against a reference image
  (`--genuine`; bitmaps are never compared).
- `NOTICE.md` — glyph provenance: the base archive and its
  licence, the identity tables used for the machine-dependent
  rows, and what was generated, drawn, reused or left as a
  placeholder.
- `missing-glyphs.md` — the placeholder inventory: every
  cell the image still fills with the section 5.6 placeholder,
  what character each cell is supposed to carry, and what
  each one is waiting on (a glyph source, a drawing, or
  identification).
- `Makefile` — fetch + build + audit.

## Status

The image builds and renders.  Since the owner's decision of
2026-12-05 (spec section 2.4), every identified cell is
filled: rows 89ku..92ku and the 13ku remainder from GNU
Unifont, 88ku blank (unassigned in the character set and
unprogrammed in the genuine ROM).  One placeholder remains:
ANK E7h, whose identity is disputed.  `make audit` reports
the exact counts; it exits non-zero until no required cell
is blank or a placeholder.

The rendering check of spec section 7 lives in
[tools/font-chart/](../tools/font-chart/), alongside the
PC-98 BASIC tool it drives.
