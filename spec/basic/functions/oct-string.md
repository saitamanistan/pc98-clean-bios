# OCT$

## Contract

- **Signature/result:** `OCT$(numeric-expression)` returns the octal representation as a string (Reference Manual, printed p.107).
- **Input domain:** `-32768..32767` or `0..65535`. Negative inputs use the 16-bit unsigned representation (`-1` -> `177777`); positive values span `0..177777`. Exact formatting beyond the table is not specified.
- **Errors:** Behavior outside the stated range is not specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.107.

## Tests

Test signed/unsigned boundaries and representation after target-ROM measurement.
