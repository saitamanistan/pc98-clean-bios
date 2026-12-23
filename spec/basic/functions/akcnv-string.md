# AKCNV$

## Contract

- **Form:** `AKCNV$(<string>)`.
- **Result:** every single-byte alphanumeric/kana character replaced by its
  two-byte full-width equivalent; two-byte Japanese characters are left
  unchanged.
- **Mode:** Japanese character mode only; in graphic-character mode the call
  raises `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `AKCNV$` entry, printed
  p. 30.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Single-byte letters and kana become full-width.
- Existing two-byte characters pass through unchanged.
- `KACNV$(AKCNV$(s))` returns the original for convertible text.

## In-tree decision (2026-12-23)

Implemented 2026-12-23 (Issue #230). The body lives in
the DISK-BASIC 1200 extension module
(disk-basic/ext1200_kstr.c, M26X gate slot 2 at
1200:1014h; moved from the 1400h module on 2026-12-23),
reached
through the bank-2 kanji service; the interpreter shares
the KMID$/KEXT$ dispatch branch, as the resident image
has no room for a dispatch of its own. In ROM mode (no
resident module) the call raises error 33, "Feature not
available": the genuine cold start's default INT C6h
vector lands on the interpreter error entry with
AL = 21h (~/qemu-pc98-notes/basic-handover-protocol.md,
re-traced 2026-12-01). Cases:
bios/basic/tests/cases/kanji-convert.toml (DISK cases
plus rom_* cases pinning error 33).

The one-byte -> full-width table is built from the
public JIS X 0208 / JIS X 0201 standard correspondence
(never from ROM data). Characters with no full-width
form pass through unchanged. The graphic-character-mode
Illegal function call check is NOT implemented: the
in-tree CONSOLE statement's character-mode parameter is
parsed but not stored, and the start-up default is
Japanese mode, so the mode is not observable in-tree yet.
