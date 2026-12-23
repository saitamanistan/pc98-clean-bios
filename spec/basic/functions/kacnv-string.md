# KACNV$

## Contract

- **Signature/result:** `KACNV$(string)` converts two-byte fullwidth characters to their corresponding one-byte alphanumeric/kana characters (Reference Manual, printed p.85).
- **Errors/unsupported inputs:** The OCR entry's following continuation is partly corrupted; conversion behavior for unmappable characters, halfwidth two-byte characters, and control codes is not stated here.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.85.

## Tests

DISK-only behavior beyond the headline conversion is unverified pending a clearer manual page or measured reference behavior.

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

The conversion is the exact inverse of AKCNV$'s table
(JIS X 0208 / JIS X 0201 standard correspondence).
In-tree decision for inputs the manual does not cover:
full-width characters with no one-byte equivalent, and
control codes, pass through unchanged.
