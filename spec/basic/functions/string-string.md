# STRING$

## Contract

- **Signature/result:** `STRING$(count, character)` repeats a character `count` times and returns the resulting string (Reference Manual, printed p.148).
- **Character argument:** It may be a string expression, in which case only its first character is used, or a numeric expression giving a character code in `0..255`.
- **Unspecified:** Count range and invalid-argument error behavior are not specified in this entry excerpt.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.148.

## Tests

Measure count boundaries, empty character strings, and control-code handling on the target ROM.
