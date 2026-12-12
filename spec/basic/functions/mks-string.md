# MKS$

## Contract

- **Signature/result:** `MKS$(single-precision-value)` converts the value to its internal representation as a four-byte string (Reference Manual, printed p.104). It is the inverse of `CVS`.
- **Purpose:** The manual describes these conversion functions for storing numeric data in random data files.
- **Errors:** Input range and error behavior are not specified in this entry.
- **Mode:** No DISK-only marker appears in this function entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.104.

## Tests

Measure byte representation, rounding, and ROM availability directly.
