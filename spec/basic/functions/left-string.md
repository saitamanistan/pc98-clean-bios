# LEFT$

## Contract

- **Signature/result:** `LEFT$(string, count)` returns the first `count` characters from the string (Reference Manual, printed p.92).
- **Count:** Must be in `0..255`. A count of zero returns the empty string; a count greater than the string length returns the entire string.
- **Errors:** The entry states the permitted range but does not name the error for values outside it.
- **Mode:** No DISK-only marker appears in this entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.92.

## Tests

Verify boundary and overlength cases on the target ROM; multi-byte character interpretation is not specified in this entry.
