# RIGHT$

## Contract

- **Signature/result:** `RIGHT$(string, count)` returns the last `count` characters of the string (Reference Manual, printed p.137).
- **Count:** Must be in `0..255`. Zero returns the empty string; a count greater than the string length returns the whole string.
- **Errors:** The entry does not name the error for count values outside the documented range.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.137.

## Tests

Measure invalid counts and byte/character interpretation on the target ROM.
