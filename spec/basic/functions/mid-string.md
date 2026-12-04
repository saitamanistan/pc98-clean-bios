# MID$

## Contract

- **Signature/result:** `MID$(string, start[, length])` extracts a substring beginning at character position `start` (Reference Manual, printed p.104).
- **Ranges:** `start` is 1–255; `length` is 0–255. If `start` exceeds the string length, the result is empty. If length is omitted or the remaining suffix is shorter than requested, the entire suffix is returned.
- **Japanese/mixed strings:** The manual says it can be used with two-byte Japanese strings, but warns to account for KI/KO codes and character boundaries in mixed one-byte/two-byte strings; unexpected results can occur when a boundary is crossed.
- **Errors:** Out-of-range behavior is not specified in the entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.104.

## Tests

Test one-byte boundaries first; mixed-width behavior requires dedicated ROM measurements.
