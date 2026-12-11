# Missing glyphs — the placeholder inventory

(c) @saitamanistan — inventory for `build_font.py`.  This
file lists every cell the built font image filled with the
section 5.6 placeholder (a visible cross) at the 2026-12-05
scan, and what character each of those cells is supposed to
carry.  It was the work list for finishing the font; the
fill landed the same day (see the Fill source below), so
the tables now record each cell's disposition.  One cell
still carries the placeholder: ANK E7h (identity disputed).

Sources:

- Placeholder cells: a scan of the image built from this
  tree (2026-12-05), using the placeholder test of
  `audit_font.py`.  `make audit` reports the same total:
  510 cells.
- Identities: the machine-dependent character investigation
  of 2026-12-04 (identity and Unicode code point per cell,
  from published mapping tables only — Microsoft CP932 and
  the WHATWG index for rows 13ku and 89ku..92ku, the
  published PC-9800 machine-dependent character tables for
  rows 9ku..12ku, the PC-98 ANK tables for the single-byte
  graphics).  Genuine ROM bitmaps were never consulted for
  identity; only glyph existence was measured, per the
  clean-room rule of spec/font/font.md section 1.
- Re-check of the unidentified cells, 2026-12-05 (this
  revision): published PC-98 character-set descriptions
  (WDIC, "Shift_JIS"; the Shift_JIS family survey at
  tools.m-bsys.com) for ku 88, and — at the owner's
  direction — identity-level comparison of the genuine
  ROM's glyph shapes against the Unicode Box Drawing
  identities for the three cells the published tables
  leave blank (11ku/12ku ten 21, ANK FCh), plus a
  byte-level examination of the ku 88 row.  The comparison
  established identities only; no genuine bitmap and no
  font artwork was copied into this project.
- Build behaviour: `build_font.py` and NOTICE.md in this
  directory.
- Fill, 2026-12-05: the project owner approved GNU Unifont
  as the secondary source (spec/font/font.md section 2.4)
  — every identified cell below is filled from Unifont
  18.0.02 (Japanese variant), and every unassigned cell is
  blank.  The post-fill audit reports exactly 1 placeholder
  cell (ANK E7h).  Provenance: NOTICE.md.

## Summary

| Area | At scan | Filled from Unifont | Blank | Still placeholder |
|---|---|---|---|---|
| ANK (single-byte) | 2 | 1 | 0 | 1 (E7h, disputed) |
| 11ku (row 2Bh) | 1 | 1 | 0 | 0 |
| 12ku (row 2Ch) | 1 | 1 | 0 | 0 |
| 13ku (row 2Dh) | 36 | 36 | 0 | 0 |
| 88ku (row 78h) | 94 | 0 | 94 | 0 |
| 89ku (row 79h) | 94 | 94 | 0 | 0 |
| 90ku (row 7Ah) | 94 | 94 | 0 | 0 |
| 91ku (row 7Bh) | 94 | 94 | 0 | 0 |
| 92ku (row 7Ch) | 94 | 92 | 2 | 0 |
| **Total** | 510 | 413 | 96 | 1 |

No cell remains unidentified after the 2026-12-05
re-check, and the source question is settled the same
day: the owner approved GNU Unifont as the secondary
source (spec section 2.4), so all 413 identified cells
are filled from it.  The 96 blank cells are not missing
characters: ku 88 is unassigned in the PC-98 character set
and its genuine ROM area is unprogrammed (see the 88ku
section), and 92ku tens 79/80 are blank in the genuine ROM
and unassigned in the published mapping.  Their end state
is blank, not a glyph, and the build now leaves them
blank.

## 88ku (row 78h) — not a character row

Re-checked 2026-12-05.  This row holds no characters, and
its 94 placeholders are a build artefact:

- Every published description of the PC-98 character set
  leaves ku 88 unassigned.  NEC's extensions are ku 9–13
  (NEC special characters) and ku 89–92 (the NEC-selected
  IBM extension characters, adopted into JIS X 0213 as a
  374-character set); published Shift_JIS descriptions
  agree (rows 87–88 are unassigned).  CP932, the WHATWG
  index, JIS X 0208 and JIS X 0212 are likewise empty for
  ku 88.
- The genuine ROM's row carries no glyphs at all: all 96
  slots, boundary slots included, are one uniform run of
  0xFF bytes (3,104 bytes, continuing into the next row's
  boundary slot) — the erased / unprogrammed state of
  that ROM area.  There are no distinct glyphs, so there
  is no identity to recover; a solid 0xFF cell is not a
  character and matches nothing in a Unicode font.  The
  2026-12-04 coverage scan counted the row as populated
  because its non-blank test was "not 0x00"; the 0xFF fill
  registered as ink.
- The earlier hypotheses (registered gaiji carried in the
  scanned dump; a scan addressing offset) are resolved:
  neither is needed.  The row is unassigned in the
  character set and unprogrammed in the ROM.

Disposition: blank, as for the other unassigned rows —
not a placeholder and not a glyph.  The build's coverage
requirement was changed with the owner's decision of
2026-12-05 (spec/font/font.md sections 2.4, 4.2 and 5.6),
and the build leaves the row blank since then.

| Cell | JIS | SJIS | Character | Unicode | Name | Status |
|---|---|---|---|---|---|---|
| 88-1 .. 88-94 | 7821–787E | — | (none) | — | — | Not a character — ku 88 is unassigned in the PC-98 character set and the genuine ROM area is unprogrammed (0xFF); now blank in the build (2026-12-05) |

## 89ku (row 79h) — NEC-selected IBM extension characters

Identities from the CP932 table cross-checked with the
WHATWG index (the two agree on every cell): IBM
extension kanji re-placed by NEC in the same order.
Shinonome has none of these code points; Unifont has
all of them, and the builder fills the whole row from
Unifont since 2026-12-05.

| Cell | JIS | SJIS | Character | Unicode | Name | Status |
|---|---|---|---|---|---|---|
| 89-1 | 7921 | ED40 | 纊 | U+7E8A | CJK UNIFIED IDEOGRAPH-7E8A | Filled from GNU Unifont (2026-12-05) |
| 89-2 | 7922 | ED41 | 褜 | U+891C | CJK UNIFIED IDEOGRAPH-891C | Filled from GNU Unifont (2026-12-05) |
| 89-3 | 7923 | ED42 | 鍈 | U+9348 | CJK UNIFIED IDEOGRAPH-9348 | Filled from GNU Unifont (2026-12-05) |
| 89-4 | 7924 | ED43 | 銈 | U+9288 | CJK UNIFIED IDEOGRAPH-9288 | Filled from GNU Unifont (2026-12-05) |
| 89-5 | 7925 | ED44 | 蓜 | U+84DC | CJK UNIFIED IDEOGRAPH-84DC | Filled from GNU Unifont (2026-12-05) |
| 89-6 | 7926 | ED45 | 俉 | U+4FC9 | CJK UNIFIED IDEOGRAPH-4FC9 | Filled from GNU Unifont (2026-12-05) |
| 89-7 | 7927 | ED46 | 炻 | U+70BB | CJK UNIFIED IDEOGRAPH-70BB | Filled from GNU Unifont (2026-12-05) |
| 89-8 | 7928 | ED47 | 昱 | U+6631 | CJK UNIFIED IDEOGRAPH-6631 | Filled from GNU Unifont (2026-12-05) |
| 89-9 | 7929 | ED48 | 棈 | U+68C8 | CJK UNIFIED IDEOGRAPH-68C8 | Filled from GNU Unifont (2026-12-05) |
| 89-10 | 792A | ED49 | 鋹 | U+92F9 | CJK UNIFIED IDEOGRAPH-92F9 | Filled from GNU Unifont (2026-12-05) |
| 89-11 | 792B | ED4A | 曻 | U+66FB | CJK UNIFIED IDEOGRAPH-66FB | Filled from GNU Unifont (2026-12-05) |
| 89-12 | 792C | ED4B | 彅 | U+5F45 | CJK UNIFIED IDEOGRAPH-5F45 | Filled from GNU Unifont (2026-12-05) |
| 89-13 | 792D | ED4C | 丨 | U+4E28 | CJK UNIFIED IDEOGRAPH-4E28 | Filled from GNU Unifont (2026-12-05) |
| 89-14 | 792E | ED4D | 仡 | U+4EE1 | CJK UNIFIED IDEOGRAPH-4EE1 | Filled from GNU Unifont (2026-12-05) |
| 89-15 | 792F | ED4E | 仼 | U+4EFC | CJK UNIFIED IDEOGRAPH-4EFC | Filled from GNU Unifont (2026-12-05) |
| 89-16 | 7930 | ED4F | 伀 | U+4F00 | CJK UNIFIED IDEOGRAPH-4F00 | Filled from GNU Unifont (2026-12-05) |
| 89-17 | 7931 | ED50 | 伃 | U+4F03 | CJK UNIFIED IDEOGRAPH-4F03 | Filled from GNU Unifont (2026-12-05) |
| 89-18 | 7932 | ED51 | 伹 | U+4F39 | CJK UNIFIED IDEOGRAPH-4F39 | Filled from GNU Unifont (2026-12-05) |
| 89-19 | 7933 | ED52 | 佖 | U+4F56 | CJK UNIFIED IDEOGRAPH-4F56 | Filled from GNU Unifont (2026-12-05) |
| 89-20 | 7934 | ED53 | 侒 | U+4F92 | CJK UNIFIED IDEOGRAPH-4F92 | Filled from GNU Unifont (2026-12-05) |
| 89-21 | 7935 | ED54 | 侊 | U+4F8A | CJK UNIFIED IDEOGRAPH-4F8A | Filled from GNU Unifont (2026-12-05) |
| 89-22 | 7936 | ED55 | 侚 | U+4F9A | CJK UNIFIED IDEOGRAPH-4F9A | Filled from GNU Unifont (2026-12-05) |
| 89-23 | 7937 | ED56 | 侔 | U+4F94 | CJK UNIFIED IDEOGRAPH-4F94 | Filled from GNU Unifont (2026-12-05) |
| 89-24 | 7938 | ED57 | 俍 | U+4FCD | CJK UNIFIED IDEOGRAPH-4FCD | Filled from GNU Unifont (2026-12-05) |
| 89-25 | 7939 | ED58 | 偀 | U+5040 | CJK UNIFIED IDEOGRAPH-5040 | Filled from GNU Unifont (2026-12-05) |
| 89-26 | 793A | ED59 | 倢 | U+5022 | CJK UNIFIED IDEOGRAPH-5022 | Filled from GNU Unifont (2026-12-05) |
| 89-27 | 793B | ED5A | 俿 | U+4FFF | CJK UNIFIED IDEOGRAPH-4FFF | Filled from GNU Unifont (2026-12-05) |
| 89-28 | 793C | ED5B | 倞 | U+501E | CJK UNIFIED IDEOGRAPH-501E | Filled from GNU Unifont (2026-12-05) |
| 89-29 | 793D | ED5C | 偆 | U+5046 | CJK UNIFIED IDEOGRAPH-5046 | Filled from GNU Unifont (2026-12-05) |
| 89-30 | 793E | ED5D | 偰 | U+5070 | CJK UNIFIED IDEOGRAPH-5070 | Filled from GNU Unifont (2026-12-05) |
| 89-31 | 793F | ED5E | 偂 | U+5042 | CJK UNIFIED IDEOGRAPH-5042 | Filled from GNU Unifont (2026-12-05) |
| 89-32 | 7940 | ED5F | 傔 | U+5094 | CJK UNIFIED IDEOGRAPH-5094 | Filled from GNU Unifont (2026-12-05) |
| 89-33 | 7941 | ED60 | 僴 | U+50F4 | CJK UNIFIED IDEOGRAPH-50F4 | Filled from GNU Unifont (2026-12-05) |
| 89-34 | 7942 | ED61 | 僘 | U+50D8 | CJK UNIFIED IDEOGRAPH-50D8 | Filled from GNU Unifont (2026-12-05) |
| 89-35 | 7943 | ED62 | 兊 | U+514A | CJK UNIFIED IDEOGRAPH-514A | Filled from GNU Unifont (2026-12-05) |
| 89-36 | 7944 | ED63 | 兤 | U+5164 | CJK UNIFIED IDEOGRAPH-5164 | Filled from GNU Unifont (2026-12-05) |
| 89-37 | 7945 | ED64 | 冝 | U+519D | CJK UNIFIED IDEOGRAPH-519D | Filled from GNU Unifont (2026-12-05) |
| 89-38 | 7946 | ED65 | 冾 | U+51BE | CJK UNIFIED IDEOGRAPH-51BE | Filled from GNU Unifont (2026-12-05) |
| 89-39 | 7947 | ED66 | 凬 | U+51EC | CJK UNIFIED IDEOGRAPH-51EC | Filled from GNU Unifont (2026-12-05) |
| 89-40 | 7948 | ED67 | 刕 | U+5215 | CJK UNIFIED IDEOGRAPH-5215 | Filled from GNU Unifont (2026-12-05) |
| 89-41 | 7949 | ED68 | 劜 | U+529C | CJK UNIFIED IDEOGRAPH-529C | Filled from GNU Unifont (2026-12-05) |
| 89-42 | 794A | ED69 | 劦 | U+52A6 | CJK UNIFIED IDEOGRAPH-52A6 | Filled from GNU Unifont (2026-12-05) |
| 89-43 | 794B | ED6A | 勀 | U+52C0 | CJK UNIFIED IDEOGRAPH-52C0 | Filled from GNU Unifont (2026-12-05) |
| 89-44 | 794C | ED6B | 勛 | U+52DB | CJK UNIFIED IDEOGRAPH-52DB | Filled from GNU Unifont (2026-12-05) |
| 89-45 | 794D | ED6C | 匀 | U+5300 | CJK UNIFIED IDEOGRAPH-5300 | Filled from GNU Unifont (2026-12-05) |
| 89-46 | 794E | ED6D | 匇 | U+5307 | CJK UNIFIED IDEOGRAPH-5307 | Filled from GNU Unifont (2026-12-05) |
| 89-47 | 794F | ED6E | 匤 | U+5324 | CJK UNIFIED IDEOGRAPH-5324 | Filled from GNU Unifont (2026-12-05) |
| 89-48 | 7950 | ED6F | 卲 | U+5372 | CJK UNIFIED IDEOGRAPH-5372 | Filled from GNU Unifont (2026-12-05) |
| 89-49 | 7951 | ED70 | 厓 | U+5393 | CJK UNIFIED IDEOGRAPH-5393 | Filled from GNU Unifont (2026-12-05) |
| 89-50 | 7952 | ED71 | 厲 | U+53B2 | CJK UNIFIED IDEOGRAPH-53B2 | Filled from GNU Unifont (2026-12-05) |
| 89-51 | 7953 | ED72 | 叝 | U+53DD | CJK UNIFIED IDEOGRAPH-53DD | Filled from GNU Unifont (2026-12-05) |
| 89-52 | 7954 | ED73 | 﨎 | U+FA0E | CJK COMPATIBILITY IDEOGRAPH-FA0E | Filled from GNU Unifont (2026-12-05) |
| 89-53 | 7955 | ED74 | 咜 | U+549C | CJK UNIFIED IDEOGRAPH-549C | Filled from GNU Unifont (2026-12-05) |
| 89-54 | 7956 | ED75 | 咊 | U+548A | CJK UNIFIED IDEOGRAPH-548A | Filled from GNU Unifont (2026-12-05) |
| 89-55 | 7957 | ED76 | 咩 | U+54A9 | CJK UNIFIED IDEOGRAPH-54A9 | Filled from GNU Unifont (2026-12-05) |
| 89-56 | 7958 | ED77 | 哿 | U+54FF | CJK UNIFIED IDEOGRAPH-54FF | Filled from GNU Unifont (2026-12-05) |
| 89-57 | 7959 | ED78 | 喆 | U+5586 | CJK UNIFIED IDEOGRAPH-5586 | Filled from GNU Unifont (2026-12-05) |
| 89-58 | 795A | ED79 | 坙 | U+5759 | CJK UNIFIED IDEOGRAPH-5759 | Filled from GNU Unifont (2026-12-05) |
| 89-59 | 795B | ED7A | 坥 | U+5765 | CJK UNIFIED IDEOGRAPH-5765 | Filled from GNU Unifont (2026-12-05) |
| 89-60 | 795C | ED7B | 垬 | U+57AC | CJK UNIFIED IDEOGRAPH-57AC | Filled from GNU Unifont (2026-12-05) |
| 89-61 | 795D | ED7C | 埈 | U+57C8 | CJK UNIFIED IDEOGRAPH-57C8 | Filled from GNU Unifont (2026-12-05) |
| 89-62 | 795E | ED7D | 埇 | U+57C7 | CJK UNIFIED IDEOGRAPH-57C7 | Filled from GNU Unifont (2026-12-05) |
| 89-63 | 795F | ED7E | 﨏 | U+FA0F | CJK COMPATIBILITY IDEOGRAPH-FA0F | Filled from GNU Unifont (2026-12-05) |
| 89-64 | 7960 | ED80 | 塚 | U+FA10 | CJK COMPATIBILITY IDEOGRAPH-FA10 | Filled from GNU Unifont (2026-12-05) |
| 89-65 | 7961 | ED81 | 增 | U+589E | CJK UNIFIED IDEOGRAPH-589E | Filled from GNU Unifont (2026-12-05) |
| 89-66 | 7962 | ED82 | 墲 | U+58B2 | CJK UNIFIED IDEOGRAPH-58B2 | Filled from GNU Unifont (2026-12-05) |
| 89-67 | 7963 | ED83 | 夋 | U+590B | CJK UNIFIED IDEOGRAPH-590B | Filled from GNU Unifont (2026-12-05) |
| 89-68 | 7964 | ED84 | 奓 | U+5953 | CJK UNIFIED IDEOGRAPH-5953 | Filled from GNU Unifont (2026-12-05) |
| 89-69 | 7965 | ED85 | 奛 | U+595B | CJK UNIFIED IDEOGRAPH-595B | Filled from GNU Unifont (2026-12-05) |
| 89-70 | 7966 | ED86 | 奝 | U+595D | CJK UNIFIED IDEOGRAPH-595D | Filled from GNU Unifont (2026-12-05) |
| 89-71 | 7967 | ED87 | 奣 | U+5963 | CJK UNIFIED IDEOGRAPH-5963 | Filled from GNU Unifont (2026-12-05) |
| 89-72 | 7968 | ED88 | 妤 | U+59A4 | CJK UNIFIED IDEOGRAPH-59A4 | Filled from GNU Unifont (2026-12-05) |
| 89-73 | 7969 | ED89 | 妺 | U+59BA | CJK UNIFIED IDEOGRAPH-59BA | Filled from GNU Unifont (2026-12-05) |
| 89-74 | 796A | ED8A | 孖 | U+5B56 | CJK UNIFIED IDEOGRAPH-5B56 | Filled from GNU Unifont (2026-12-05) |
| 89-75 | 796B | ED8B | 寀 | U+5BC0 | CJK UNIFIED IDEOGRAPH-5BC0 | Filled from GNU Unifont (2026-12-05) |
| 89-76 | 796C | ED8C | 甯 | U+752F | CJK UNIFIED IDEOGRAPH-752F | Filled from GNU Unifont (2026-12-05) |
| 89-77 | 796D | ED8D | 寘 | U+5BD8 | CJK UNIFIED IDEOGRAPH-5BD8 | Filled from GNU Unifont (2026-12-05) |
| 89-78 | 796E | ED8E | 寬 | U+5BEC | CJK UNIFIED IDEOGRAPH-5BEC | Filled from GNU Unifont (2026-12-05) |
| 89-79 | 796F | ED8F | 尞 | U+5C1E | CJK UNIFIED IDEOGRAPH-5C1E | Filled from GNU Unifont (2026-12-05) |
| 89-80 | 7970 | ED90 | 岦 | U+5CA6 | CJK UNIFIED IDEOGRAPH-5CA6 | Filled from GNU Unifont (2026-12-05) |
| 89-81 | 7971 | ED91 | 岺 | U+5CBA | CJK UNIFIED IDEOGRAPH-5CBA | Filled from GNU Unifont (2026-12-05) |
| 89-82 | 7972 | ED92 | 峵 | U+5CF5 | CJK UNIFIED IDEOGRAPH-5CF5 | Filled from GNU Unifont (2026-12-05) |
| 89-83 | 7973 | ED93 | 崧 | U+5D27 | CJK UNIFIED IDEOGRAPH-5D27 | Filled from GNU Unifont (2026-12-05) |
| 89-84 | 7974 | ED94 | 嵓 | U+5D53 | CJK UNIFIED IDEOGRAPH-5D53 | Filled from GNU Unifont (2026-12-05) |
| 89-85 | 7975 | ED95 | 﨑 | U+FA11 | CJK COMPATIBILITY IDEOGRAPH-FA11 | Filled from GNU Unifont (2026-12-05) |
| 89-86 | 7976 | ED96 | 嵂 | U+5D42 | CJK UNIFIED IDEOGRAPH-5D42 | Filled from GNU Unifont (2026-12-05) |
| 89-87 | 7977 | ED97 | 嵭 | U+5D6D | CJK UNIFIED IDEOGRAPH-5D6D | Filled from GNU Unifont (2026-12-05) |
| 89-88 | 7978 | ED98 | 嶸 | U+5DB8 | CJK UNIFIED IDEOGRAPH-5DB8 | Filled from GNU Unifont (2026-12-05) |
| 89-89 | 7979 | ED99 | 嶹 | U+5DB9 | CJK UNIFIED IDEOGRAPH-5DB9 | Filled from GNU Unifont (2026-12-05) |
| 89-90 | 797A | ED9A | 巐 | U+5DD0 | CJK UNIFIED IDEOGRAPH-5DD0 | Filled from GNU Unifont (2026-12-05) |
| 89-91 | 797B | ED9B | 弡 | U+5F21 | CJK UNIFIED IDEOGRAPH-5F21 | Filled from GNU Unifont (2026-12-05) |
| 89-92 | 797C | ED9C | 弴 | U+5F34 | CJK UNIFIED IDEOGRAPH-5F34 | Filled from GNU Unifont (2026-12-05) |
| 89-93 | 797D | ED9D | 彧 | U+5F67 | CJK UNIFIED IDEOGRAPH-5F67 | Filled from GNU Unifont (2026-12-05) |
| 89-94 | 797E | ED9E | 德 | U+5FB7 | CJK UNIFIED IDEOGRAPH-5FB7 | Filled from GNU Unifont (2026-12-05) |

## 90ku (row 7Ah) — NEC-selected IBM extension characters

| Cell | JIS | SJIS | Character | Unicode | Name | Status |
|---|---|---|---|---|---|---|
| 90-1 | 7A21 | ED9F | 忞 | U+5FDE | CJK UNIFIED IDEOGRAPH-5FDE | Filled from GNU Unifont (2026-12-05) |
| 90-2 | 7A22 | EDA0 | 恝 | U+605D | CJK UNIFIED IDEOGRAPH-605D | Filled from GNU Unifont (2026-12-05) |
| 90-3 | 7A23 | EDA1 | 悅 | U+6085 | CJK UNIFIED IDEOGRAPH-6085 | Filled from GNU Unifont (2026-12-05) |
| 90-4 | 7A24 | EDA2 | 悊 | U+608A | CJK UNIFIED IDEOGRAPH-608A | Filled from GNU Unifont (2026-12-05) |
| 90-5 | 7A25 | EDA3 | 惞 | U+60DE | CJK UNIFIED IDEOGRAPH-60DE | Filled from GNU Unifont (2026-12-05) |
| 90-6 | 7A26 | EDA4 | 惕 | U+60D5 | CJK UNIFIED IDEOGRAPH-60D5 | Filled from GNU Unifont (2026-12-05) |
| 90-7 | 7A27 | EDA5 | 愠 | U+6120 | CJK UNIFIED IDEOGRAPH-6120 | Filled from GNU Unifont (2026-12-05) |
| 90-8 | 7A28 | EDA6 | 惲 | U+60F2 | CJK UNIFIED IDEOGRAPH-60F2 | Filled from GNU Unifont (2026-12-05) |
| 90-9 | 7A29 | EDA7 | 愑 | U+6111 | CJK UNIFIED IDEOGRAPH-6111 | Filled from GNU Unifont (2026-12-05) |
| 90-10 | 7A2A | EDA8 | 愷 | U+6137 | CJK UNIFIED IDEOGRAPH-6137 | Filled from GNU Unifont (2026-12-05) |
| 90-11 | 7A2B | EDA9 | 愰 | U+6130 | CJK UNIFIED IDEOGRAPH-6130 | Filled from GNU Unifont (2026-12-05) |
| 90-12 | 7A2C | EDAA | 憘 | U+6198 | CJK UNIFIED IDEOGRAPH-6198 | Filled from GNU Unifont (2026-12-05) |
| 90-13 | 7A2D | EDAB | 戓 | U+6213 | CJK UNIFIED IDEOGRAPH-6213 | Filled from GNU Unifont (2026-12-05) |
| 90-14 | 7A2E | EDAC | 抦 | U+62A6 | CJK UNIFIED IDEOGRAPH-62A6 | Filled from GNU Unifont (2026-12-05) |
| 90-15 | 7A2F | EDAD | 揵 | U+63F5 | CJK UNIFIED IDEOGRAPH-63F5 | Filled from GNU Unifont (2026-12-05) |
| 90-16 | 7A30 | EDAE | 摠 | U+6460 | CJK UNIFIED IDEOGRAPH-6460 | Filled from GNU Unifont (2026-12-05) |
| 90-17 | 7A31 | EDAF | 撝 | U+649D | CJK UNIFIED IDEOGRAPH-649D | Filled from GNU Unifont (2026-12-05) |
| 90-18 | 7A32 | EDB0 | 擎 | U+64CE | CJK UNIFIED IDEOGRAPH-64CE | Filled from GNU Unifont (2026-12-05) |
| 90-19 | 7A33 | EDB1 | 敎 | U+654E | CJK UNIFIED IDEOGRAPH-654E | Filled from GNU Unifont (2026-12-05) |
| 90-20 | 7A34 | EDB2 | 昀 | U+6600 | CJK UNIFIED IDEOGRAPH-6600 | Filled from GNU Unifont (2026-12-05) |
| 90-21 | 7A35 | EDB3 | 昕 | U+6615 | CJK UNIFIED IDEOGRAPH-6615 | Filled from GNU Unifont (2026-12-05) |
| 90-22 | 7A36 | EDB4 | 昻 | U+663B | CJK UNIFIED IDEOGRAPH-663B | Filled from GNU Unifont (2026-12-05) |
| 90-23 | 7A37 | EDB5 | 昉 | U+6609 | CJK UNIFIED IDEOGRAPH-6609 | Filled from GNU Unifont (2026-12-05) |
| 90-24 | 7A38 | EDB6 | 昮 | U+662E | CJK UNIFIED IDEOGRAPH-662E | Filled from GNU Unifont (2026-12-05) |
| 90-25 | 7A39 | EDB7 | 昞 | U+661E | CJK UNIFIED IDEOGRAPH-661E | Filled from GNU Unifont (2026-12-05) |
| 90-26 | 7A3A | EDB8 | 昤 | U+6624 | CJK UNIFIED IDEOGRAPH-6624 | Filled from GNU Unifont (2026-12-05) |
| 90-27 | 7A3B | EDB9 | 晥 | U+6665 | CJK UNIFIED IDEOGRAPH-6665 | Filled from GNU Unifont (2026-12-05) |
| 90-28 | 7A3C | EDBA | 晗 | U+6657 | CJK UNIFIED IDEOGRAPH-6657 | Filled from GNU Unifont (2026-12-05) |
| 90-29 | 7A3D | EDBB | 晙 | U+6659 | CJK UNIFIED IDEOGRAPH-6659 | Filled from GNU Unifont (2026-12-05) |
| 90-30 | 7A3E | EDBC | 晴 | U+FA12 | CJK COMPATIBILITY IDEOGRAPH-FA12 | Filled from GNU Unifont (2026-12-05) |
| 90-31 | 7A3F | EDBD | 晳 | U+6673 | CJK UNIFIED IDEOGRAPH-6673 | Filled from GNU Unifont (2026-12-05) |
| 90-32 | 7A40 | EDBE | 暙 | U+6699 | CJK UNIFIED IDEOGRAPH-6699 | Filled from GNU Unifont (2026-12-05) |
| 90-33 | 7A41 | EDBF | 暠 | U+66A0 | CJK UNIFIED IDEOGRAPH-66A0 | Filled from GNU Unifont (2026-12-05) |
| 90-34 | 7A42 | EDC0 | 暲 | U+66B2 | CJK UNIFIED IDEOGRAPH-66B2 | Filled from GNU Unifont (2026-12-05) |
| 90-35 | 7A43 | EDC1 | 暿 | U+66BF | CJK UNIFIED IDEOGRAPH-66BF | Filled from GNU Unifont (2026-12-05) |
| 90-36 | 7A44 | EDC2 | 曺 | U+66FA | CJK UNIFIED IDEOGRAPH-66FA | Filled from GNU Unifont (2026-12-05) |
| 90-37 | 7A45 | EDC3 | 朎 | U+670E | CJK UNIFIED IDEOGRAPH-670E | Filled from GNU Unifont (2026-12-05) |
| 90-38 | 7A46 | EDC4 | 朗 | U+F929 | CJK COMPATIBILITY IDEOGRAPH-F929 | Filled from GNU Unifont (2026-12-05) |
| 90-39 | 7A47 | EDC5 | 杦 | U+6766 | CJK UNIFIED IDEOGRAPH-6766 | Filled from GNU Unifont (2026-12-05) |
| 90-40 | 7A48 | EDC6 | 枻 | U+67BB | CJK UNIFIED IDEOGRAPH-67BB | Filled from GNU Unifont (2026-12-05) |
| 90-41 | 7A49 | EDC7 | 桒 | U+6852 | CJK UNIFIED IDEOGRAPH-6852 | Filled from GNU Unifont (2026-12-05) |
| 90-42 | 7A4A | EDC8 | 柀 | U+67C0 | CJK UNIFIED IDEOGRAPH-67C0 | Filled from GNU Unifont (2026-12-05) |
| 90-43 | 7A4B | EDC9 | 栁 | U+6801 | CJK UNIFIED IDEOGRAPH-6801 | Filled from GNU Unifont (2026-12-05) |
| 90-44 | 7A4C | EDCA | 桄 | U+6844 | CJK UNIFIED IDEOGRAPH-6844 | Filled from GNU Unifont (2026-12-05) |
| 90-45 | 7A4D | EDCB | 棏 | U+68CF | CJK UNIFIED IDEOGRAPH-68CF | Filled from GNU Unifont (2026-12-05) |
| 90-46 | 7A4E | EDCC | 﨓 | U+FA13 | CJK COMPATIBILITY IDEOGRAPH-FA13 | Filled from GNU Unifont (2026-12-05) |
| 90-47 | 7A4F | EDCD | 楨 | U+6968 | CJK UNIFIED IDEOGRAPH-6968 | Filled from GNU Unifont (2026-12-05) |
| 90-48 | 7A50 | EDCE | 﨔 | U+FA14 | CJK COMPATIBILITY IDEOGRAPH-FA14 | Filled from GNU Unifont (2026-12-05) |
| 90-49 | 7A51 | EDCF | 榘 | U+6998 | CJK UNIFIED IDEOGRAPH-6998 | Filled from GNU Unifont (2026-12-05) |
| 90-50 | 7A52 | EDD0 | 槢 | U+69E2 | CJK UNIFIED IDEOGRAPH-69E2 | Filled from GNU Unifont (2026-12-05) |
| 90-51 | 7A53 | EDD1 | 樰 | U+6A30 | CJK UNIFIED IDEOGRAPH-6A30 | Filled from GNU Unifont (2026-12-05) |
| 90-52 | 7A54 | EDD2 | 橫 | U+6A6B | CJK UNIFIED IDEOGRAPH-6A6B | Filled from GNU Unifont (2026-12-05) |
| 90-53 | 7A55 | EDD3 | 橆 | U+6A46 | CJK UNIFIED IDEOGRAPH-6A46 | Filled from GNU Unifont (2026-12-05) |
| 90-54 | 7A56 | EDD4 | 橳 | U+6A73 | CJK UNIFIED IDEOGRAPH-6A73 | Filled from GNU Unifont (2026-12-05) |
| 90-55 | 7A57 | EDD5 | 橾 | U+6A7E | CJK UNIFIED IDEOGRAPH-6A7E | Filled from GNU Unifont (2026-12-05) |
| 90-56 | 7A58 | EDD6 | 櫢 | U+6AE2 | CJK UNIFIED IDEOGRAPH-6AE2 | Filled from GNU Unifont (2026-12-05) |
| 90-57 | 7A59 | EDD7 | 櫤 | U+6AE4 | CJK UNIFIED IDEOGRAPH-6AE4 | Filled from GNU Unifont (2026-12-05) |
| 90-58 | 7A5A | EDD8 | 毖 | U+6BD6 | CJK UNIFIED IDEOGRAPH-6BD6 | Filled from GNU Unifont (2026-12-05) |
| 90-59 | 7A5B | EDD9 | 氿 | U+6C3F | CJK UNIFIED IDEOGRAPH-6C3F | Filled from GNU Unifont (2026-12-05) |
| 90-60 | 7A5C | EDDA | 汜 | U+6C5C | CJK UNIFIED IDEOGRAPH-6C5C | Filled from GNU Unifont (2026-12-05) |
| 90-61 | 7A5D | EDDB | 沆 | U+6C86 | CJK UNIFIED IDEOGRAPH-6C86 | Filled from GNU Unifont (2026-12-05) |
| 90-62 | 7A5E | EDDC | 汯 | U+6C6F | CJK UNIFIED IDEOGRAPH-6C6F | Filled from GNU Unifont (2026-12-05) |
| 90-63 | 7A5F | EDDD | 泚 | U+6CDA | CJK UNIFIED IDEOGRAPH-6CDA | Filled from GNU Unifont (2026-12-05) |
| 90-64 | 7A60 | EDDE | 洄 | U+6D04 | CJK UNIFIED IDEOGRAPH-6D04 | Filled from GNU Unifont (2026-12-05) |
| 90-65 | 7A61 | EDDF | 涇 | U+6D87 | CJK UNIFIED IDEOGRAPH-6D87 | Filled from GNU Unifont (2026-12-05) |
| 90-66 | 7A62 | EDE0 | 浯 | U+6D6F | CJK UNIFIED IDEOGRAPH-6D6F | Filled from GNU Unifont (2026-12-05) |
| 90-67 | 7A63 | EDE1 | 涖 | U+6D96 | CJK UNIFIED IDEOGRAPH-6D96 | Filled from GNU Unifont (2026-12-05) |
| 90-68 | 7A64 | EDE2 | 涬 | U+6DAC | CJK UNIFIED IDEOGRAPH-6DAC | Filled from GNU Unifont (2026-12-05) |
| 90-69 | 7A65 | EDE3 | 淏 | U+6DCF | CJK UNIFIED IDEOGRAPH-6DCF | Filled from GNU Unifont (2026-12-05) |
| 90-70 | 7A66 | EDE4 | 淸 | U+6DF8 | CJK UNIFIED IDEOGRAPH-6DF8 | Filled from GNU Unifont (2026-12-05) |
| 90-71 | 7A67 | EDE5 | 淲 | U+6DF2 | CJK UNIFIED IDEOGRAPH-6DF2 | Filled from GNU Unifont (2026-12-05) |
| 90-72 | 7A68 | EDE6 | 淼 | U+6DFC | CJK UNIFIED IDEOGRAPH-6DFC | Filled from GNU Unifont (2026-12-05) |
| 90-73 | 7A69 | EDE7 | 渹 | U+6E39 | CJK UNIFIED IDEOGRAPH-6E39 | Filled from GNU Unifont (2026-12-05) |
| 90-74 | 7A6A | EDE8 | 湜 | U+6E5C | CJK UNIFIED IDEOGRAPH-6E5C | Filled from GNU Unifont (2026-12-05) |
| 90-75 | 7A6B | EDE9 | 渧 | U+6E27 | CJK UNIFIED IDEOGRAPH-6E27 | Filled from GNU Unifont (2026-12-05) |
| 90-76 | 7A6C | EDEA | 渼 | U+6E3C | CJK UNIFIED IDEOGRAPH-6E3C | Filled from GNU Unifont (2026-12-05) |
| 90-77 | 7A6D | EDEB | 溿 | U+6EBF | CJK UNIFIED IDEOGRAPH-6EBF | Filled from GNU Unifont (2026-12-05) |
| 90-78 | 7A6E | EDEC | 澈 | U+6F88 | CJK UNIFIED IDEOGRAPH-6F88 | Filled from GNU Unifont (2026-12-05) |
| 90-79 | 7A6F | EDED | 澵 | U+6FB5 | CJK UNIFIED IDEOGRAPH-6FB5 | Filled from GNU Unifont (2026-12-05) |
| 90-80 | 7A70 | EDEE | 濵 | U+6FF5 | CJK UNIFIED IDEOGRAPH-6FF5 | Filled from GNU Unifont (2026-12-05) |
| 90-81 | 7A71 | EDEF | 瀅 | U+7005 | CJK UNIFIED IDEOGRAPH-7005 | Filled from GNU Unifont (2026-12-05) |
| 90-82 | 7A72 | EDF0 | 瀇 | U+7007 | CJK UNIFIED IDEOGRAPH-7007 | Filled from GNU Unifont (2026-12-05) |
| 90-83 | 7A73 | EDF1 | 瀨 | U+7028 | CJK UNIFIED IDEOGRAPH-7028 | Filled from GNU Unifont (2026-12-05) |
| 90-84 | 7A74 | EDF2 | 炅 | U+7085 | CJK UNIFIED IDEOGRAPH-7085 | Filled from GNU Unifont (2026-12-05) |
| 90-85 | 7A75 | EDF3 | 炫 | U+70AB | CJK UNIFIED IDEOGRAPH-70AB | Filled from GNU Unifont (2026-12-05) |
| 90-86 | 7A76 | EDF4 | 焏 | U+710F | CJK UNIFIED IDEOGRAPH-710F | Filled from GNU Unifont (2026-12-05) |
| 90-87 | 7A77 | EDF5 | 焄 | U+7104 | CJK UNIFIED IDEOGRAPH-7104 | Filled from GNU Unifont (2026-12-05) |
| 90-88 | 7A78 | EDF6 | 煜 | U+715C | CJK UNIFIED IDEOGRAPH-715C | Filled from GNU Unifont (2026-12-05) |
| 90-89 | 7A79 | EDF7 | 煆 | U+7146 | CJK UNIFIED IDEOGRAPH-7146 | Filled from GNU Unifont (2026-12-05) |
| 90-90 | 7A7A | EDF8 | 煇 | U+7147 | CJK UNIFIED IDEOGRAPH-7147 | Filled from GNU Unifont (2026-12-05) |
| 90-91 | 7A7B | EDF9 | 凞 | U+FA15 | CJK COMPATIBILITY IDEOGRAPH-FA15 | Filled from GNU Unifont (2026-12-05) |
| 90-92 | 7A7C | EDFA | 燁 | U+71C1 | CJK UNIFIED IDEOGRAPH-71C1 | Filled from GNU Unifont (2026-12-05) |
| 90-93 | 7A7D | EDFB | 燾 | U+71FE | CJK UNIFIED IDEOGRAPH-71FE | Filled from GNU Unifont (2026-12-05) |
| 90-94 | 7A7E | EDFC | 犱 | U+72B1 | CJK UNIFIED IDEOGRAPH-72B1 | Filled from GNU Unifont (2026-12-05) |

## 91ku (row 7Bh) — NEC-selected IBM extension characters

| Cell | JIS | SJIS | Character | Unicode | Name | Status |
|---|---|---|---|---|---|---|
| 91-1 | 7B21 | EE40 | 犾 | U+72BE | CJK UNIFIED IDEOGRAPH-72BE | Filled from GNU Unifont (2026-12-05) |
| 91-2 | 7B22 | EE41 | 猤 | U+7324 | CJK UNIFIED IDEOGRAPH-7324 | Filled from GNU Unifont (2026-12-05) |
| 91-3 | 7B23 | EE42 | 猪 | U+FA16 | CJK COMPATIBILITY IDEOGRAPH-FA16 | Filled from GNU Unifont (2026-12-05) |
| 91-4 | 7B24 | EE43 | 獷 | U+7377 | CJK UNIFIED IDEOGRAPH-7377 | Filled from GNU Unifont (2026-12-05) |
| 91-5 | 7B25 | EE44 | 玽 | U+73BD | CJK UNIFIED IDEOGRAPH-73BD | Filled from GNU Unifont (2026-12-05) |
| 91-6 | 7B26 | EE45 | 珉 | U+73C9 | CJK UNIFIED IDEOGRAPH-73C9 | Filled from GNU Unifont (2026-12-05) |
| 91-7 | 7B27 | EE46 | 珖 | U+73D6 | CJK UNIFIED IDEOGRAPH-73D6 | Filled from GNU Unifont (2026-12-05) |
| 91-8 | 7B28 | EE47 | 珣 | U+73E3 | CJK UNIFIED IDEOGRAPH-73E3 | Filled from GNU Unifont (2026-12-05) |
| 91-9 | 7B29 | EE48 | 珒 | U+73D2 | CJK UNIFIED IDEOGRAPH-73D2 | Filled from GNU Unifont (2026-12-05) |
| 91-10 | 7B2A | EE49 | 琇 | U+7407 | CJK UNIFIED IDEOGRAPH-7407 | Filled from GNU Unifont (2026-12-05) |
| 91-11 | 7B2B | EE4A | 珵 | U+73F5 | CJK UNIFIED IDEOGRAPH-73F5 | Filled from GNU Unifont (2026-12-05) |
| 91-12 | 7B2C | EE4B | 琦 | U+7426 | CJK UNIFIED IDEOGRAPH-7426 | Filled from GNU Unifont (2026-12-05) |
| 91-13 | 7B2D | EE4C | 琪 | U+742A | CJK UNIFIED IDEOGRAPH-742A | Filled from GNU Unifont (2026-12-05) |
| 91-14 | 7B2E | EE4D | 琩 | U+7429 | CJK UNIFIED IDEOGRAPH-7429 | Filled from GNU Unifont (2026-12-05) |
| 91-15 | 7B2F | EE4E | 琮 | U+742E | CJK UNIFIED IDEOGRAPH-742E | Filled from GNU Unifont (2026-12-05) |
| 91-16 | 7B30 | EE4F | 瑢 | U+7462 | CJK UNIFIED IDEOGRAPH-7462 | Filled from GNU Unifont (2026-12-05) |
| 91-17 | 7B31 | EE50 | 璉 | U+7489 | CJK UNIFIED IDEOGRAPH-7489 | Filled from GNU Unifont (2026-12-05) |
| 91-18 | 7B32 | EE51 | 璟 | U+749F | CJK UNIFIED IDEOGRAPH-749F | Filled from GNU Unifont (2026-12-05) |
| 91-19 | 7B33 | EE52 | 甁 | U+7501 | CJK UNIFIED IDEOGRAPH-7501 | Filled from GNU Unifont (2026-12-05) |
| 91-20 | 7B34 | EE53 | 畯 | U+756F | CJK UNIFIED IDEOGRAPH-756F | Filled from GNU Unifont (2026-12-05) |
| 91-21 | 7B35 | EE54 | 皂 | U+7682 | CJK UNIFIED IDEOGRAPH-7682 | Filled from GNU Unifont (2026-12-05) |
| 91-22 | 7B36 | EE55 | 皜 | U+769C | CJK UNIFIED IDEOGRAPH-769C | Filled from GNU Unifont (2026-12-05) |
| 91-23 | 7B37 | EE56 | 皞 | U+769E | CJK UNIFIED IDEOGRAPH-769E | Filled from GNU Unifont (2026-12-05) |
| 91-24 | 7B38 | EE57 | 皛 | U+769B | CJK UNIFIED IDEOGRAPH-769B | Filled from GNU Unifont (2026-12-05) |
| 91-25 | 7B39 | EE58 | 皦 | U+76A6 | CJK UNIFIED IDEOGRAPH-76A6 | Filled from GNU Unifont (2026-12-05) |
| 91-26 | 7B3A | EE59 | 益 | U+FA17 | CJK COMPATIBILITY IDEOGRAPH-FA17 | Filled from GNU Unifont (2026-12-05) |
| 91-27 | 7B3B | EE5A | 睆 | U+7746 | CJK UNIFIED IDEOGRAPH-7746 | Filled from GNU Unifont (2026-12-05) |
| 91-28 | 7B3C | EE5B | 劯 | U+52AF | CJK UNIFIED IDEOGRAPH-52AF | Filled from GNU Unifont (2026-12-05) |
| 91-29 | 7B3D | EE5C | 砡 | U+7821 | CJK UNIFIED IDEOGRAPH-7821 | Filled from GNU Unifont (2026-12-05) |
| 91-30 | 7B3E | EE5D | 硎 | U+784E | CJK UNIFIED IDEOGRAPH-784E | Filled from GNU Unifont (2026-12-05) |
| 91-31 | 7B3F | EE5E | 硤 | U+7864 | CJK UNIFIED IDEOGRAPH-7864 | Filled from GNU Unifont (2026-12-05) |
| 91-32 | 7B40 | EE5F | 硺 | U+787A | CJK UNIFIED IDEOGRAPH-787A | Filled from GNU Unifont (2026-12-05) |
| 91-33 | 7B41 | EE60 | 礰 | U+7930 | CJK UNIFIED IDEOGRAPH-7930 | Filled from GNU Unifont (2026-12-05) |
| 91-34 | 7B42 | EE61 | 礼 | U+FA18 | CJK COMPATIBILITY IDEOGRAPH-FA18 | Filled from GNU Unifont (2026-12-05) |
| 91-35 | 7B43 | EE62 | 神 | U+FA19 | CJK COMPATIBILITY IDEOGRAPH-FA19 | Filled from GNU Unifont (2026-12-05) |
| 91-36 | 7B44 | EE63 | 祥 | U+FA1A | CJK COMPATIBILITY IDEOGRAPH-FA1A | Filled from GNU Unifont (2026-12-05) |
| 91-37 | 7B45 | EE64 | 禔 | U+7994 | CJK UNIFIED IDEOGRAPH-7994 | Filled from GNU Unifont (2026-12-05) |
| 91-38 | 7B46 | EE65 | 福 | U+FA1B | CJK COMPATIBILITY IDEOGRAPH-FA1B | Filled from GNU Unifont (2026-12-05) |
| 91-39 | 7B47 | EE66 | 禛 | U+799B | CJK UNIFIED IDEOGRAPH-799B | Filled from GNU Unifont (2026-12-05) |
| 91-40 | 7B48 | EE67 | 竑 | U+7AD1 | CJK UNIFIED IDEOGRAPH-7AD1 | Filled from GNU Unifont (2026-12-05) |
| 91-41 | 7B49 | EE68 | 竧 | U+7AE7 | CJK UNIFIED IDEOGRAPH-7AE7 | Filled from GNU Unifont (2026-12-05) |
| 91-42 | 7B4A | EE69 | 靖 | U+FA1C | CJK COMPATIBILITY IDEOGRAPH-FA1C | Filled from GNU Unifont (2026-12-05) |
| 91-43 | 7B4B | EE6A | 竫 | U+7AEB | CJK UNIFIED IDEOGRAPH-7AEB | Filled from GNU Unifont (2026-12-05) |
| 91-44 | 7B4C | EE6B | 箞 | U+7B9E | CJK UNIFIED IDEOGRAPH-7B9E | Filled from GNU Unifont (2026-12-05) |
| 91-45 | 7B4D | EE6C | 精 | U+FA1D | CJK COMPATIBILITY IDEOGRAPH-FA1D | Filled from GNU Unifont (2026-12-05) |
| 91-46 | 7B4E | EE6D | 絈 | U+7D48 | CJK UNIFIED IDEOGRAPH-7D48 | Filled from GNU Unifont (2026-12-05) |
| 91-47 | 7B4F | EE6E | 絜 | U+7D5C | CJK UNIFIED IDEOGRAPH-7D5C | Filled from GNU Unifont (2026-12-05) |
| 91-48 | 7B50 | EE6F | 綷 | U+7DB7 | CJK UNIFIED IDEOGRAPH-7DB7 | Filled from GNU Unifont (2026-12-05) |
| 91-49 | 7B51 | EE70 | 綠 | U+7DA0 | CJK UNIFIED IDEOGRAPH-7DA0 | Filled from GNU Unifont (2026-12-05) |
| 91-50 | 7B52 | EE71 | 緖 | U+7DD6 | CJK UNIFIED IDEOGRAPH-7DD6 | Filled from GNU Unifont (2026-12-05) |
| 91-51 | 7B53 | EE72 | 繒 | U+7E52 | CJK UNIFIED IDEOGRAPH-7E52 | Filled from GNU Unifont (2026-12-05) |
| 91-52 | 7B54 | EE73 | 罇 | U+7F47 | CJK UNIFIED IDEOGRAPH-7F47 | Filled from GNU Unifont (2026-12-05) |
| 91-53 | 7B55 | EE74 | 羡 | U+7FA1 | CJK UNIFIED IDEOGRAPH-7FA1 | Filled from GNU Unifont (2026-12-05) |
| 91-54 | 7B56 | EE75 | 羽 | U+FA1E | CJK COMPATIBILITY IDEOGRAPH-FA1E | Filled from GNU Unifont (2026-12-05) |
| 91-55 | 7B57 | EE76 | 茁 | U+8301 | CJK UNIFIED IDEOGRAPH-8301 | Filled from GNU Unifont (2026-12-05) |
| 91-56 | 7B58 | EE77 | 荢 | U+8362 | CJK UNIFIED IDEOGRAPH-8362 | Filled from GNU Unifont (2026-12-05) |
| 91-57 | 7B59 | EE78 | 荿 | U+837F | CJK UNIFIED IDEOGRAPH-837F | Filled from GNU Unifont (2026-12-05) |
| 91-58 | 7B5A | EE79 | 菇 | U+83C7 | CJK UNIFIED IDEOGRAPH-83C7 | Filled from GNU Unifont (2026-12-05) |
| 91-59 | 7B5B | EE7A | 菶 | U+83F6 | CJK UNIFIED IDEOGRAPH-83F6 | Filled from GNU Unifont (2026-12-05) |
| 91-60 | 7B5C | EE7B | 葈 | U+8448 | CJK UNIFIED IDEOGRAPH-8448 | Filled from GNU Unifont (2026-12-05) |
| 91-61 | 7B5D | EE7C | 蒴 | U+84B4 | CJK UNIFIED IDEOGRAPH-84B4 | Filled from GNU Unifont (2026-12-05) |
| 91-62 | 7B5E | EE7D | 蕓 | U+8553 | CJK UNIFIED IDEOGRAPH-8553 | Filled from GNU Unifont (2026-12-05) |
| 91-63 | 7B5F | EE7E | 蕙 | U+8559 | CJK UNIFIED IDEOGRAPH-8559 | Filled from GNU Unifont (2026-12-05) |
| 91-64 | 7B60 | EE80 | 蕫 | U+856B | CJK UNIFIED IDEOGRAPH-856B | Filled from GNU Unifont (2026-12-05) |
| 91-65 | 7B61 | EE81 | 﨟 | U+FA1F | CJK COMPATIBILITY IDEOGRAPH-FA1F | Filled from GNU Unifont (2026-12-05) |
| 91-66 | 7B62 | EE82 | 薰 | U+85B0 | CJK UNIFIED IDEOGRAPH-85B0 | Filled from GNU Unifont (2026-12-05) |
| 91-67 | 7B63 | EE83 | 蘒 | U+FA20 | CJK COMPATIBILITY IDEOGRAPH-FA20 | Filled from GNU Unifont (2026-12-05) |
| 91-68 | 7B64 | EE84 | 﨡 | U+FA21 | CJK COMPATIBILITY IDEOGRAPH-FA21 | Filled from GNU Unifont (2026-12-05) |
| 91-69 | 7B65 | EE85 | 蠇 | U+8807 | CJK UNIFIED IDEOGRAPH-8807 | Filled from GNU Unifont (2026-12-05) |
| 91-70 | 7B66 | EE86 | 裵 | U+88F5 | CJK UNIFIED IDEOGRAPH-88F5 | Filled from GNU Unifont (2026-12-05) |
| 91-71 | 7B67 | EE87 | 訒 | U+8A12 | CJK UNIFIED IDEOGRAPH-8A12 | Filled from GNU Unifont (2026-12-05) |
| 91-72 | 7B68 | EE88 | 訷 | U+8A37 | CJK UNIFIED IDEOGRAPH-8A37 | Filled from GNU Unifont (2026-12-05) |
| 91-73 | 7B69 | EE89 | 詹 | U+8A79 | CJK UNIFIED IDEOGRAPH-8A79 | Filled from GNU Unifont (2026-12-05) |
| 91-74 | 7B6A | EE8A | 誧 | U+8AA7 | CJK UNIFIED IDEOGRAPH-8AA7 | Filled from GNU Unifont (2026-12-05) |
| 91-75 | 7B6B | EE8B | 誾 | U+8ABE | CJK UNIFIED IDEOGRAPH-8ABE | Filled from GNU Unifont (2026-12-05) |
| 91-76 | 7B6C | EE8C | 諟 | U+8ADF | CJK UNIFIED IDEOGRAPH-8ADF | Filled from GNU Unifont (2026-12-05) |
| 91-77 | 7B6D | EE8D | 諸 | U+FA22 | CJK COMPATIBILITY IDEOGRAPH-FA22 | Filled from GNU Unifont (2026-12-05) |
| 91-78 | 7B6E | EE8E | 諶 | U+8AF6 | CJK UNIFIED IDEOGRAPH-8AF6 | Filled from GNU Unifont (2026-12-05) |
| 91-79 | 7B6F | EE8F | 譓 | U+8B53 | CJK UNIFIED IDEOGRAPH-8B53 | Filled from GNU Unifont (2026-12-05) |
| 91-80 | 7B70 | EE90 | 譿 | U+8B7F | CJK UNIFIED IDEOGRAPH-8B7F | Filled from GNU Unifont (2026-12-05) |
| 91-81 | 7B71 | EE91 | 賰 | U+8CF0 | CJK UNIFIED IDEOGRAPH-8CF0 | Filled from GNU Unifont (2026-12-05) |
| 91-82 | 7B72 | EE92 | 賴 | U+8CF4 | CJK UNIFIED IDEOGRAPH-8CF4 | Filled from GNU Unifont (2026-12-05) |
| 91-83 | 7B73 | EE93 | 贒 | U+8D12 | CJK UNIFIED IDEOGRAPH-8D12 | Filled from GNU Unifont (2026-12-05) |
| 91-84 | 7B74 | EE94 | 赶 | U+8D76 | CJK UNIFIED IDEOGRAPH-8D76 | Filled from GNU Unifont (2026-12-05) |
| 91-85 | 7B75 | EE95 | 﨣 | U+FA23 | CJK COMPATIBILITY IDEOGRAPH-FA23 | Filled from GNU Unifont (2026-12-05) |
| 91-86 | 7B76 | EE96 | 軏 | U+8ECF | CJK UNIFIED IDEOGRAPH-8ECF | Filled from GNU Unifont (2026-12-05) |
| 91-87 | 7B77 | EE97 | 﨤 | U+FA24 | CJK COMPATIBILITY IDEOGRAPH-FA24 | Filled from GNU Unifont (2026-12-05) |
| 91-88 | 7B78 | EE98 | 逸 | U+FA25 | CJK COMPATIBILITY IDEOGRAPH-FA25 | Filled from GNU Unifont (2026-12-05) |
| 91-89 | 7B79 | EE99 | 遧 | U+9067 | CJK UNIFIED IDEOGRAPH-9067 | Filled from GNU Unifont (2026-12-05) |
| 91-90 | 7B7A | EE9A | 郞 | U+90DE | CJK UNIFIED IDEOGRAPH-90DE | Filled from GNU Unifont (2026-12-05) |
| 91-91 | 7B7B | EE9B | 都 | U+FA26 | CJK COMPATIBILITY IDEOGRAPH-FA26 | Filled from GNU Unifont (2026-12-05) |
| 91-92 | 7B7C | EE9C | 鄕 | U+9115 | CJK UNIFIED IDEOGRAPH-9115 | Filled from GNU Unifont (2026-12-05) |
| 91-93 | 7B7D | EE9D | 鄧 | U+9127 | CJK UNIFIED IDEOGRAPH-9127 | Filled from GNU Unifont (2026-12-05) |
| 91-94 | 7B7E | EE9E | 釚 | U+91DA | CJK UNIFIED IDEOGRAPH-91DA | Filled from GNU Unifont (2026-12-05) |

## 92ku (row 7Ch) — NEC-selected IBM extension characters

Tens 79 and 80 are the exception in this row: they are
absent from the CP932/WHATWG mapping and the measured
genuine ROM is blank there.  They are unassigned cells
whose end state is blank, like the 88ku row, and the
build leaves them blank since 2026-12-05 (they carried
placeholders while rows 88ku..92ku were filled
wholesale).

| Cell | JIS | SJIS | Character | Unicode | Name | Status |
|---|---|---|---|---|---|---|
| 92-1 | 7C21 | EE9F | 釗 | U+91D7 | CJK UNIFIED IDEOGRAPH-91D7 | Filled from GNU Unifont (2026-12-05) |
| 92-2 | 7C22 | EEA0 | 釞 | U+91DE | CJK UNIFIED IDEOGRAPH-91DE | Filled from GNU Unifont (2026-12-05) |
| 92-3 | 7C23 | EEA1 | 釭 | U+91ED | CJK UNIFIED IDEOGRAPH-91ED | Filled from GNU Unifont (2026-12-05) |
| 92-4 | 7C24 | EEA2 | 釮 | U+91EE | CJK UNIFIED IDEOGRAPH-91EE | Filled from GNU Unifont (2026-12-05) |
| 92-5 | 7C25 | EEA3 | 釤 | U+91E4 | CJK UNIFIED IDEOGRAPH-91E4 | Filled from GNU Unifont (2026-12-05) |
| 92-6 | 7C26 | EEA4 | 釥 | U+91E5 | CJK UNIFIED IDEOGRAPH-91E5 | Filled from GNU Unifont (2026-12-05) |
| 92-7 | 7C27 | EEA5 | 鈆 | U+9206 | CJK UNIFIED IDEOGRAPH-9206 | Filled from GNU Unifont (2026-12-05) |
| 92-8 | 7C28 | EEA6 | 鈐 | U+9210 | CJK UNIFIED IDEOGRAPH-9210 | Filled from GNU Unifont (2026-12-05) |
| 92-9 | 7C29 | EEA7 | 鈊 | U+920A | CJK UNIFIED IDEOGRAPH-920A | Filled from GNU Unifont (2026-12-05) |
| 92-10 | 7C2A | EEA8 | 鈺 | U+923A | CJK UNIFIED IDEOGRAPH-923A | Filled from GNU Unifont (2026-12-05) |
| 92-11 | 7C2B | EEA9 | 鉀 | U+9240 | CJK UNIFIED IDEOGRAPH-9240 | Filled from GNU Unifont (2026-12-05) |
| 92-12 | 7C2C | EEAA | 鈼 | U+923C | CJK UNIFIED IDEOGRAPH-923C | Filled from GNU Unifont (2026-12-05) |
| 92-13 | 7C2D | EEAB | 鉎 | U+924E | CJK UNIFIED IDEOGRAPH-924E | Filled from GNU Unifont (2026-12-05) |
| 92-14 | 7C2E | EEAC | 鉙 | U+9259 | CJK UNIFIED IDEOGRAPH-9259 | Filled from GNU Unifont (2026-12-05) |
| 92-15 | 7C2F | EEAD | 鉑 | U+9251 | CJK UNIFIED IDEOGRAPH-9251 | Filled from GNU Unifont (2026-12-05) |
| 92-16 | 7C30 | EEAE | 鈹 | U+9239 | CJK UNIFIED IDEOGRAPH-9239 | Filled from GNU Unifont (2026-12-05) |
| 92-17 | 7C31 | EEAF | 鉧 | U+9267 | CJK UNIFIED IDEOGRAPH-9267 | Filled from GNU Unifont (2026-12-05) |
| 92-18 | 7C32 | EEB0 | 銧 | U+92A7 | CJK UNIFIED IDEOGRAPH-92A7 | Filled from GNU Unifont (2026-12-05) |
| 92-19 | 7C33 | EEB1 | 鉷 | U+9277 | CJK UNIFIED IDEOGRAPH-9277 | Filled from GNU Unifont (2026-12-05) |
| 92-20 | 7C34 | EEB2 | 鉸 | U+9278 | CJK UNIFIED IDEOGRAPH-9278 | Filled from GNU Unifont (2026-12-05) |
| 92-21 | 7C35 | EEB3 | 鋧 | U+92E7 | CJK UNIFIED IDEOGRAPH-92E7 | Filled from GNU Unifont (2026-12-05) |
| 92-22 | 7C36 | EEB4 | 鋗 | U+92D7 | CJK UNIFIED IDEOGRAPH-92D7 | Filled from GNU Unifont (2026-12-05) |
| 92-23 | 7C37 | EEB5 | 鋙 | U+92D9 | CJK UNIFIED IDEOGRAPH-92D9 | Filled from GNU Unifont (2026-12-05) |
| 92-24 | 7C38 | EEB6 | 鋐 | U+92D0 | CJK UNIFIED IDEOGRAPH-92D0 | Filled from GNU Unifont (2026-12-05) |
| 92-25 | 7C39 | EEB7 | 﨧 | U+FA27 | CJK COMPATIBILITY IDEOGRAPH-FA27 | Filled from GNU Unifont (2026-12-05) |
| 92-26 | 7C3A | EEB8 | 鋕 | U+92D5 | CJK UNIFIED IDEOGRAPH-92D5 | Filled from GNU Unifont (2026-12-05) |
| 92-27 | 7C3B | EEB9 | 鋠 | U+92E0 | CJK UNIFIED IDEOGRAPH-92E0 | Filled from GNU Unifont (2026-12-05) |
| 92-28 | 7C3C | EEBA | 鋓 | U+92D3 | CJK UNIFIED IDEOGRAPH-92D3 | Filled from GNU Unifont (2026-12-05) |
| 92-29 | 7C3D | EEBB | 錥 | U+9325 | CJK UNIFIED IDEOGRAPH-9325 | Filled from GNU Unifont (2026-12-05) |
| 92-30 | 7C3E | EEBC | 錡 | U+9321 | CJK UNIFIED IDEOGRAPH-9321 | Filled from GNU Unifont (2026-12-05) |
| 92-31 | 7C3F | EEBD | 鋻 | U+92FB | CJK UNIFIED IDEOGRAPH-92FB | Filled from GNU Unifont (2026-12-05) |
| 92-32 | 7C40 | EEBE | 﨨 | U+FA28 | CJK COMPATIBILITY IDEOGRAPH-FA28 | Filled from GNU Unifont (2026-12-05) |
| 92-33 | 7C41 | EEBF | 錞 | U+931E | CJK UNIFIED IDEOGRAPH-931E | Filled from GNU Unifont (2026-12-05) |
| 92-34 | 7C42 | EEC0 | 鋿 | U+92FF | CJK UNIFIED IDEOGRAPH-92FF | Filled from GNU Unifont (2026-12-05) |
| 92-35 | 7C43 | EEC1 | 錝 | U+931D | CJK UNIFIED IDEOGRAPH-931D | Filled from GNU Unifont (2026-12-05) |
| 92-36 | 7C44 | EEC2 | 錂 | U+9302 | CJK UNIFIED IDEOGRAPH-9302 | Filled from GNU Unifont (2026-12-05) |
| 92-37 | 7C45 | EEC3 | 鍰 | U+9370 | CJK UNIFIED IDEOGRAPH-9370 | Filled from GNU Unifont (2026-12-05) |
| 92-38 | 7C46 | EEC4 | 鍗 | U+9357 | CJK UNIFIED IDEOGRAPH-9357 | Filled from GNU Unifont (2026-12-05) |
| 92-39 | 7C47 | EEC5 | 鎤 | U+93A4 | CJK UNIFIED IDEOGRAPH-93A4 | Filled from GNU Unifont (2026-12-05) |
| 92-40 | 7C48 | EEC6 | 鏆 | U+93C6 | CJK UNIFIED IDEOGRAPH-93C6 | Filled from GNU Unifont (2026-12-05) |
| 92-41 | 7C49 | EEC7 | 鏞 | U+93DE | CJK UNIFIED IDEOGRAPH-93DE | Filled from GNU Unifont (2026-12-05) |
| 92-42 | 7C4A | EEC8 | 鏸 | U+93F8 | CJK UNIFIED IDEOGRAPH-93F8 | Filled from GNU Unifont (2026-12-05) |
| 92-43 | 7C4B | EEC9 | 鐱 | U+9431 | CJK UNIFIED IDEOGRAPH-9431 | Filled from GNU Unifont (2026-12-05) |
| 92-44 | 7C4C | EECA | 鑅 | U+9445 | CJK UNIFIED IDEOGRAPH-9445 | Filled from GNU Unifont (2026-12-05) |
| 92-45 | 7C4D | EECB | 鑈 | U+9448 | CJK UNIFIED IDEOGRAPH-9448 | Filled from GNU Unifont (2026-12-05) |
| 92-46 | 7C4E | EECC | 閒 | U+9592 | CJK UNIFIED IDEOGRAPH-9592 | Filled from GNU Unifont (2026-12-05) |
| 92-47 | 7C4F | EECD | 隆 | U+F9DC | CJK COMPATIBILITY IDEOGRAPH-F9DC | Filled from GNU Unifont (2026-12-05) |
| 92-48 | 7C50 | EECE | 﨩 | U+FA29 | CJK COMPATIBILITY IDEOGRAPH-FA29 | Filled from GNU Unifont (2026-12-05) |
| 92-49 | 7C51 | EECF | 隝 | U+969D | CJK UNIFIED IDEOGRAPH-969D | Filled from GNU Unifont (2026-12-05) |
| 92-50 | 7C52 | EED0 | 隯 | U+96AF | CJK UNIFIED IDEOGRAPH-96AF | Filled from GNU Unifont (2026-12-05) |
| 92-51 | 7C53 | EED1 | 霳 | U+9733 | CJK UNIFIED IDEOGRAPH-9733 | Filled from GNU Unifont (2026-12-05) |
| 92-52 | 7C54 | EED2 | 霻 | U+973B | CJK UNIFIED IDEOGRAPH-973B | Filled from GNU Unifont (2026-12-05) |
| 92-53 | 7C55 | EED3 | 靃 | U+9743 | CJK UNIFIED IDEOGRAPH-9743 | Filled from GNU Unifont (2026-12-05) |
| 92-54 | 7C56 | EED4 | 靍 | U+974D | CJK UNIFIED IDEOGRAPH-974D | Filled from GNU Unifont (2026-12-05) |
| 92-55 | 7C57 | EED5 | 靏 | U+974F | CJK UNIFIED IDEOGRAPH-974F | Filled from GNU Unifont (2026-12-05) |
| 92-56 | 7C58 | EED6 | 靑 | U+9751 | CJK UNIFIED IDEOGRAPH-9751 | Filled from GNU Unifont (2026-12-05) |
| 92-57 | 7C59 | EED7 | 靕 | U+9755 | CJK UNIFIED IDEOGRAPH-9755 | Filled from GNU Unifont (2026-12-05) |
| 92-58 | 7C5A | EED8 | 顗 | U+9857 | CJK UNIFIED IDEOGRAPH-9857 | Filled from GNU Unifont (2026-12-05) |
| 92-59 | 7C5B | EED9 | 顥 | U+9865 | CJK UNIFIED IDEOGRAPH-9865 | Filled from GNU Unifont (2026-12-05) |
| 92-60 | 7C5C | EEDA | 飯 | U+FA2A | CJK COMPATIBILITY IDEOGRAPH-FA2A | Filled from GNU Unifont (2026-12-05) |
| 92-61 | 7C5D | EEDB | 飼 | U+FA2B | CJK COMPATIBILITY IDEOGRAPH-FA2B | Filled from GNU Unifont (2026-12-05) |
| 92-62 | 7C5E | EEDC | 餧 | U+9927 | CJK UNIFIED IDEOGRAPH-9927 | Filled from GNU Unifont (2026-12-05) |
| 92-63 | 7C5F | EEDD | 館 | U+FA2C | CJK COMPATIBILITY IDEOGRAPH-FA2C | Filled from GNU Unifont (2026-12-05) |
| 92-64 | 7C60 | EEDE | 馞 | U+999E | CJK UNIFIED IDEOGRAPH-999E | Filled from GNU Unifont (2026-12-05) |
| 92-65 | 7C61 | EEDF | 驎 | U+9A4E | CJK UNIFIED IDEOGRAPH-9A4E | Filled from GNU Unifont (2026-12-05) |
| 92-66 | 7C62 | EEE0 | 髙 | U+9AD9 | CJK UNIFIED IDEOGRAPH-9AD9 | Filled from GNU Unifont (2026-12-05) |
| 92-67 | 7C63 | EEE1 | 髜 | U+9ADC | CJK UNIFIED IDEOGRAPH-9ADC | Filled from GNU Unifont (2026-12-05) |
| 92-68 | 7C64 | EEE2 | 魵 | U+9B75 | CJK UNIFIED IDEOGRAPH-9B75 | Filled from GNU Unifont (2026-12-05) |
| 92-69 | 7C65 | EEE3 | 魲 | U+9B72 | CJK UNIFIED IDEOGRAPH-9B72 | Filled from GNU Unifont (2026-12-05) |
| 92-70 | 7C66 | EEE4 | 鮏 | U+9B8F | CJK UNIFIED IDEOGRAPH-9B8F | Filled from GNU Unifont (2026-12-05) |
| 92-71 | 7C67 | EEE5 | 鮱 | U+9BB1 | CJK UNIFIED IDEOGRAPH-9BB1 | Filled from GNU Unifont (2026-12-05) |
| 92-72 | 7C68 | EEE6 | 鮻 | U+9BBB | CJK UNIFIED IDEOGRAPH-9BBB | Filled from GNU Unifont (2026-12-05) |
| 92-73 | 7C69 | EEE7 | 鰀 | U+9C00 | CJK UNIFIED IDEOGRAPH-9C00 | Filled from GNU Unifont (2026-12-05) |
| 92-74 | 7C6A | EEE8 | 鵰 | U+9D70 | CJK UNIFIED IDEOGRAPH-9D70 | Filled from GNU Unifont (2026-12-05) |
| 92-75 | 7C6B | EEE9 | 鵫 | U+9D6B | CJK UNIFIED IDEOGRAPH-9D6B | Filled from GNU Unifont (2026-12-05) |
| 92-76 | 7C6C | EEEA | 鶴 | U+FA2D | CJK COMPATIBILITY IDEOGRAPH-FA2D | Filled from GNU Unifont (2026-12-05) |
| 92-77 | 7C6D | EEEB | 鸙 | U+9E19 | CJK UNIFIED IDEOGRAPH-9E19 | Filled from GNU Unifont (2026-12-05) |
| 92-78 | 7C6E | EEEC | 黑 | U+9ED1 | CJK UNIFIED IDEOGRAPH-9ED1 | Filled from GNU Unifont (2026-12-05) |
| 92-79 | 7C6F | — | (blank) | — | — | Blank by design — unassigned in the published mapping, blank in the genuine ROM; blank in the build since 2026-12-05 |
| 92-80 | 7C70 | — | (blank) | — | — | Blank by design — unassigned in the published mapping, blank in the genuine ROM; blank in the build since 2026-12-05 |
| 92-81 | 7C71 | EEEF | ⅰ | U+2170 | SMALL ROMAN NUMERAL ONE | Filled from GNU Unifont (2026-12-05) |
| 92-82 | 7C72 | EEF0 | ⅱ | U+2171 | SMALL ROMAN NUMERAL TWO | Filled from GNU Unifont (2026-12-05) |
| 92-83 | 7C73 | EEF1 | ⅲ | U+2172 | SMALL ROMAN NUMERAL THREE | Filled from GNU Unifont (2026-12-05) |
| 92-84 | 7C74 | EEF2 | ⅳ | U+2173 | SMALL ROMAN NUMERAL FOUR | Filled from GNU Unifont (2026-12-05) |
| 92-85 | 7C75 | EEF3 | ⅴ | U+2174 | SMALL ROMAN NUMERAL FIVE | Filled from GNU Unifont (2026-12-05) |
| 92-86 | 7C76 | EEF4 | ⅵ | U+2175 | SMALL ROMAN NUMERAL SIX | Filled from GNU Unifont (2026-12-05) |
| 92-87 | 7C77 | EEF5 | ⅶ | U+2176 | SMALL ROMAN NUMERAL SEVEN | Filled from GNU Unifont (2026-12-05) |
| 92-88 | 7C78 | EEF6 | ⅷ | U+2177 | SMALL ROMAN NUMERAL EIGHT | Filled from GNU Unifont (2026-12-05) |
| 92-89 | 7C79 | EEF7 | ⅸ | U+2178 | SMALL ROMAN NUMERAL NINE | Filled from GNU Unifont (2026-12-05) |
| 92-90 | 7C7A | EEF8 | ⅹ | U+2179 | SMALL ROMAN NUMERAL TEN | Filled from GNU Unifont (2026-12-05) |
| 92-91 | 7C7B | EEF9 | ￢ | U+FFE2 | FULLWIDTH NOT SIGN | Filled from GNU Unifont (2026-12-05) |
| 92-92 | 7C7C | EEFA | ￤ | U+FFE4 | FULLWIDTH BROKEN BAR | Filled from GNU Unifont (2026-12-05) |
| 92-93 | 7C7D | EEFB | ＇ | U+FF07 | FULLWIDTH APOSTROPHE | Filled from GNU Unifont (2026-12-05) |
| 92-94 | 7C7E | EEFC | ＂ | U+FF02 | FULLWIDTH QUOTATION MARK | Filled from GNU Unifont (2026-12-05) |

## 13ku (row 2Dh) — NEC special characters

Identities from the CP932 mapping, cross-checked against
the WHATWG index and the GlyphWiki NEC-special-character
inventory (set-identical).  The builder already reuses the
base glyph for nine cells of this row and draws the circled
numbers, roman numerals, quote forms, the No./TEL signs and
five circled-kanji composites; what remained as
placeholders — the unit-compound ligatures, the era names,
the parenthesised set, a few math symbols, and ten 64 —
is filled from Unifont since 2026-12-05.  Ten 64
is a source disagreement: the builder treats it as unmapped
(build_font.py, KU13_UNASSIGNED comment) and gives it a
placeholder, while the investigation identifies it as
U+301D from CP932/GlyphWiki; the identity below follows the
investigation.

| Cell | JIS | SJIS | Character | Unicode | Name | Status |
|---|---|---|---|---|---|---|
| 13-32 | 2D40 | 875F | ㍉ | U+3349 | SQUARE MIRI | Filled from GNU Unifont (2026-12-05) |
| 13-33 | 2D41 | 8760 | ㌔ | U+3314 | SQUARE KIRO | Filled from GNU Unifont (2026-12-05) |
| 13-34 | 2D42 | 8761 | ㌢ | U+3322 | SQUARE SENTI | Filled from GNU Unifont (2026-12-05) |
| 13-35 | 2D43 | 8762 | ㍍ | U+334D | SQUARE MEETORU | Filled from GNU Unifont (2026-12-05) |
| 13-36 | 2D44 | 8763 | ㌘ | U+3318 | SQUARE GURAMU | Filled from GNU Unifont (2026-12-05) |
| 13-37 | 2D45 | 8764 | ㌧ | U+3327 | SQUARE TON | Filled from GNU Unifont (2026-12-05) |
| 13-38 | 2D46 | 8765 | ㌃ | U+3303 | SQUARE AARU | Filled from GNU Unifont (2026-12-05) |
| 13-39 | 2D47 | 8766 | ㌶ | U+3336 | SQUARE HEKUTAARU | Filled from GNU Unifont (2026-12-05) |
| 13-40 | 2D48 | 8767 | ㍑ | U+3351 | SQUARE RITTORU | Filled from GNU Unifont (2026-12-05) |
| 13-41 | 2D49 | 8768 | ㍗ | U+3357 | SQUARE WATTO | Filled from GNU Unifont (2026-12-05) |
| 13-42 | 2D4A | 8769 | ㌍ | U+330D | SQUARE KARORII | Filled from GNU Unifont (2026-12-05) |
| 13-43 | 2D4B | 876A | ㌦ | U+3326 | SQUARE DORU | Filled from GNU Unifont (2026-12-05) |
| 13-44 | 2D4C | 876B | ㌣ | U+3323 | SQUARE SENTO | Filled from GNU Unifont (2026-12-05) |
| 13-45 | 2D4D | 876C | ㌫ | U+332B | SQUARE PAASENTO | Filled from GNU Unifont (2026-12-05) |
| 13-46 | 2D4E | 876D | ㍊ | U+334A | SQUARE MIRIBAARU | Filled from GNU Unifont (2026-12-05) |
| 13-47 | 2D4F | 876E | ㌻ | U+333B | SQUARE PEEZI | Filled from GNU Unifont (2026-12-05) |
| 13-48 | 2D50 | 876F | ㎜ | U+339C | SQUARE MM | Filled from GNU Unifont (2026-12-05) |
| 13-49 | 2D51 | 8770 | ㎝ | U+339D | SQUARE CM | Filled from GNU Unifont (2026-12-05) |
| 13-50 | 2D52 | 8771 | ㎞ | U+339E | SQUARE KM | Filled from GNU Unifont (2026-12-05) |
| 13-51 | 2D53 | 8772 | ㎎ | U+338E | SQUARE MG | Filled from GNU Unifont (2026-12-05) |
| 13-52 | 2D54 | 8773 | ㎏ | U+338F | SQUARE KG | Filled from GNU Unifont (2026-12-05) |
| 13-53 | 2D55 | 8774 | ㏄ | U+33C4 | SQUARE CC | Filled from GNU Unifont (2026-12-05) |
| 13-54 | 2D56 | 8775 | ㎡ | U+33A1 | SQUARE M SQUARED | Filled from GNU Unifont (2026-12-05) |
| 13-63 | 2D5F | 877E | ㍻ | U+337B | SQUARE ERA NAME HEISEI | Filled from GNU Unifont (2026-12-05) |
| 13-64 | 2D60 | 8780 | 〝 | U+301D | REVERSED DOUBLE PRIME QUOTATION MARK | Filled from GNU Unifont (2026-12-05) |
| 13-68 | 2D64 | 8784 | ℡ | U+2121 | TELEPHONE SIGN | Filled from GNU Unifont (2026-12-05) |
| 13-75 | 2D6B | 878B | ㈲ | U+3232 | PARENTHESIZED IDEOGRAPH HAVE | Filled from GNU Unifont (2026-12-05) |
| 13-76 | 2D6C | 878C | ㈹ | U+3239 | PARENTHESIZED IDEOGRAPH REPRESENT | Filled from GNU Unifont (2026-12-05) |
| 13-77 | 2D6D | 878D | ㍾ | U+337E | SQUARE ERA NAME MEIZI | Filled from GNU Unifont (2026-12-05) |
| 13-78 | 2D6E | 878E | ㍽ | U+337D | SQUARE ERA NAME TAISYOU | Filled from GNU Unifont (2026-12-05) |
| 13-79 | 2D6F | 878F | ㍼ | U+337C | SQUARE ERA NAME SYOUWA | Filled from GNU Unifont (2026-12-05) |
| 13-80 | 2D70 | 8790 | ≒ | U+2252 | APPROXIMATELY EQUAL TO OR THE IMAGE OF | Filled from GNU Unifont (2026-12-05) |
| 13-84 | 2D74 | 8794 | ∑ | U+2211 | N-ARY SUMMATION | Filled from GNU Unifont (2026-12-05) |
| 13-85 | 2D75 | 8795 | √ | U+221A | SQUARE ROOT | Filled from GNU Unifont (2026-12-05) |
| 13-89 | 2D79 | 8799 | ⊿ | U+22BF | RIGHT TRIANGLE | Filled from GNU Unifont (2026-12-05) |
| 13-90 | 2D7A | 879A | ∵ | U+2235 | BECAUSE | Filled from GNU Unifont (2026-12-05) |

## 11ku / 12ku (rows 2Bh / 2Ch) — ten 21

Both keisen rows carry a glyph at ten 21 in the genuine
ROM, but the published tables give the position no
identity: the box-drawing run occupies tens 4–79 as
U+2500..U+254B with ten 21 SKIPPED, so no published table
assigns the cell.  The 2026-12-05 re-check compared the
genuine glyphs at identity level (owner-directed): in
both rows the cell is the corner whose horizontal arm is
heavy and whose vertical arm is light — exactly U+2511,
the one code point the published sequence skips.  The
gap is in the charts, not in the ROM; both cells are
identified as U+2511 and filled from Unifont (the 11ku
cell narrowed, like the rest of its row).

| Cell | JIS | Character | Unicode | Status |
|---|---|---|---|---|
| 11-21 | 2B35 | ┑ | U+2511 | Identified (2026-12-05, glyph-identity comparison) — BOX DRAWINGS DOWN LIGHT AND LEFT HEAVY; the published keisen tables skip this position; filled from GNU Unifont (narrowed) |
| 12-21 | 2C35 | ┑ | U+2511 | Identified (2026-12-05, glyph-identity comparison) — BOX DRAWINGS DOWN LIGHT AND LEFT HEAVY; the published keisen tables skip this position; filled from GNU Unifont |

## ANK single-byte graphics

The 8x16 ANK area carries two placeholders (the 8x8 area is
derived from it, spec 5.3, and is not listed separately).

| Code | Character | Unicode | Status |
|---|---|---|---|
| E7h | (disputed) | U+25E4? | Disputed — U+25E4 BLACK UPPER LEFT TRIANGLE per the PC-8001 table; both PC-98 charts read as the ◢-form silhouette.  Not resolved from the genuine bitmap; the PC-9801UX hardware manual is the candidate arbiter |
| FCh | ╲ | U+2572 | Identified (2026-12-05, glyph-identity comparison) — BOX DRAWINGS LIGHT DIAGONAL UPPER LEFT TO LOWER RIGHT; the genuine glyph is the diagonal stroke segment.  The PC-98 charts list the cell as blank, so this identification rests on the comparison alone; filled from GNU Unifont (2026-12-05) |

