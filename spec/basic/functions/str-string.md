# STR$

## Contract

- **Signature/result:** `STR$(numeric-expression)` converts an integer, single-precision, or double-precision number to a string (Reference Manual, printed p.148).
- **Sign formatting:** The first character is a space for a nonnegative value and `-` for a negative value.
- **Measured numeric spelling:** On the genuine ROM, magnitudes below 1 omit
  the leading zero (`STR$(1/3)` returns ` .333333`; `STR$(-0.75)` returns
  `-.75`), and exponent magnitudes are at least two digits (`STR$(3628800)`
  returns ` 3.6288E+06`). Unlike console `PRINT`, `STR$` uses fixed notation
  for the measured `0.00001` and `0.0000001` values, and exponent notation for
  `0.00000001` and `1000000`; `999999` is fixed. Other notation boundaries
  remain UNVERIFIED.
- **Errors/format precision:** Exact digits outside the measured examples and
  overflow handling are not specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.148; genuine-ROM probe with the genuine-diff runner, 2026-12-05.

## Tests

Measure numeric formatting and precision separately by numeric type.
