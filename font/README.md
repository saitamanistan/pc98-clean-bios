# font/ — the project's own PC-98 font image

Build tooling for the clean-room kanji ROM image specified in
[spec/font/font.md](../spec/font/font.md).  The builder reads
the public-domain Shinonome 16-dot BDFs (see NOTICE.md for the
exact archive, its licence and the per-area glyph sources),
maps them into the ROM layout of spec section 3, generates or
draws the areas of spec section 5, fills unmade required cells
with the section 5.6 placeholder, and writes the 288,768-byte
image.

## Build

    make            # fetch the recorded archive, verify its
                    # SHA-256, and build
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

- `build_font.py` — the builder.  Inputs: the two BDFs only.
- `audit_font.py` — the section 7 self-audit: size, required /
  blank-by-design coverage, placeholder accounting (counted as
  unimplemented), the 8x8 derivation check, and an optional
  existence-only comparison against a reference image
  (`--genuine`; bitmaps are never compared).
- `NOTICE.md` — glyph provenance: the base archive and its
  licence, the identity tables used for the machine-dependent
  rows, and what was generated, drawn, reused or left as a
  placeholder.
- `Makefile` — fetch + build + audit.

## Status

The image builds and renders, but it is not finished: 88ku is
unidentified and 89ku..92ku (NEC-selected IBM extension
characters) have identities but no public-domain glyph source,
so all five rows are section 5.6 placeholders; part of 13ku is
placeholders or first-pass original drawings; ANK E7h is
disputed and FCh unidentified (placeholders).  `make audit`
reports the exact counts; it exits non-zero until no required
cell is blank or a placeholder.

The rendering check of spec section 7 lives in
[tools/font-chart/](../tools/font-chart/), alongside the
Unicorn demo tool it drives.
