# MKI$

## Contract

- **Signature/result:** `MKI$(integer-value)` converts the integer to its internal representation as a two-byte string (Reference Manual, printed p.104). It is the inverse of `CVI`.
- **Purpose:** The manual describes it for storing numeric data in random data files, where numeric values cannot be written directly in their numeric form.
- **Errors:** Input range and error behavior are not specified in this entry.
- **Mode:** No DISK-only marker appears in this function entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.104.

## Tests

Measure byte order, signed range, and ROM availability directly.
