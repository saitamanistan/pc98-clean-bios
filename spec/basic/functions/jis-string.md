# JIS$

## Contract

- **Signature/result:** `JIS$(string)` returns the first two bytes as a four-digit hexadecimal code string (Reference Manual, printed p.85).
- **Behavior:** If the first two bytes are a Japanese character, its preceding nonprinting KI code (`&H1B4B`) is returned; use `KMID$` to isolate the Japanese character before calling JIS$. If the first two bytes are one-byte characters, both character codes are returned as two hexadecimal byte values.
- **Errors:** A string of length two bytes or fewer causes `Illegal function call`.
- **Mode:** The entry is marked DISK mode. ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.85.

## Tests

Test DISK-mode strings with ASCII pairs and Japanese characters isolated from KI/KO codes.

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

The sheet's length rule is implemented as written: a
string of two bytes or fewer raises Illegal function
call, and the result is the uppercase hex of the first
two bytes -- so a KI/KO-bracketed character (as isolated
by KMID$) yields "1B4B", and a bare pair (as produced by
KNJ$) yields its own code.
