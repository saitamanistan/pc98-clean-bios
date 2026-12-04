# POS

## Contract

- **Signature/result:** `POS(expression)` returns the current text cursor's horizontal character column (Reference Manual, printed p.124).
- **Range:** 0–79 or 0–39, depending on the text display width. The leftmost column is 0 and the rightmost is 79 or 39.
- **Argument:** Required dummy numeric expression; its value does not affect the result and it cannot be omitted.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.124.

## Tests

Measure column values in both supported text widths on the target ROM.
