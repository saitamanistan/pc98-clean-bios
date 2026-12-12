# SPACE$

## Contract

- **Signature/result:** `SPACE$(numeric-expression)` returns a string of spaces of the requested length (Reference Manual, printed p.146).
- **Count:** The expression must be in `0..255`; it specifies the number of space characters (character code `&H20`). Out-of-range error behavior is not specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.146.

## Tests

Measure zero, negative, fractional, and maximum length behavior directly.
