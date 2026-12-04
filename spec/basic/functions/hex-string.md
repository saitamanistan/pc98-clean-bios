# HEX$

## Contract

- **Signature/result:** `HEX$(numeric-expression)` returns a string containing the hexadecimal representation of the expression (Reference Manual, printed p.79).
- **Input domain:** The value must be in `-32768..32767` or `0..65535`. Negative values are represented in 16-bit two's-complement form (`-1` -> `FFFF`); nonnegative values use ordinary hexadecimal (`0`..`7FFF`, `8000`..`FFFF` across the signed/unsigned ranges). The manual does not state output padding or letter case.
- **Errors:** Out-of-range behavior is not stated in this entry.
- **Mode:** The entry has no DISK-only marker. Availability in the target ROM remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.79.

## Tests

Test representative signed and unsigned values after ROM behavior is measured; do not assume padding, case, or out-of-range errors.
