# KNJ$

## Contract

- **Signature/result:** `KNJ$(string)` converts four hexadecimal digits in the string to one two-byte Japanese character (Reference Manual, printed p.90).
- **Validation:** At least four characters are required; the first four must each be hexadecimal digits and form a Japanese character code or KI/KO code. More than four characters are allowed; only the first four are used. Any failed condition causes `Illegal function call`.
- **Use:** The resulting character string must be surrounded by KI/KO codes for use as Japanese text.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.90.

## Tests

DISK mode: valid code, KI/KO code, short input, non-hex input, and out-of-range code. ROM availability remains unverified.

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
