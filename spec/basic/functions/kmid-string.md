# KMID$

## Contract

- **Signature/result:** `KMID$(string, start[, length])` extracts a substring starting at character `start` (Reference Manual, printed p.90).
- **Position units:** One-byte alphanumeric/kana characters count as one; two-byte Japanese characters and codes count as one character each (two bytes).
- **Length behavior:** If `start` exceeds the string's character count, result is empty. If `length` is omitted or fewer characters remain than requested, returns the remainder from `start`.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Errors:** Negative or otherwise invalid start/length behavior is not stated.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.90.

## Tests

Test mixed-width extraction, including control codes, after establishing DISK-mode runtime; ROM availability remains unverified.
