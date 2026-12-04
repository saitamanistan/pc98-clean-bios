# KTYPE

## Contract

- **Signature/result:** `KTYPE(string, position)` returns the type of the character at the specified position (Reference Manual, printed p.92).
- **Position units and codes:** Position is counted from the start: one-byte alphanumeric/kana uses one byte; other characters count as two bytes. Results: 0 one-byte alphanumeric/kana; 1 two-byte fullwidth; 2 two-byte halfwidth; 3 KI code; 4 KO code.
- **Errors:** Position 0, position beyond the string's character count, or empty string causes `Illegal function call`.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.92.

## Tests

Test all five classes and documented invalid positions in DISK mode. ROM availability remains unverified.
