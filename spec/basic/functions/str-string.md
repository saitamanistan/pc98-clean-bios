# STR$

## Contract

- **Signature/result:** `STR$(numeric-expression)` converts an integer, single-precision, or double-precision number to a string (Reference Manual, printed p.148).
- **Sign formatting:** The first character is a space for a nonnegative value and `-` for a negative value.
- **Errors/format precision:** Exact digits, exponent formatting, and overflow handling are not specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.148.

## Tests

Measure numeric formatting and precision separately by numeric type.
