# MKD$

## Contract

- **Signature/result:** `MKD$(double-precision-value)` converts the value to its internal representation as an eight-byte string (Reference Manual, printed p.104). It is the inverse of `CVD`.
- **Purpose:** The manual describes these conversion functions for storing numeric data in random data files.
- **Errors:** Input range and error behavior are not specified in this entry.
- **Mode:** The function entry does not mark MKD$ DISK-only. The restriction on double-precision elementary functions does not establish a restriction on this conversion function. Target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.104.

## Tests

Measure byte representation and ROM availability directly.
