# KNJ$

## Contract

- **Signature/result:** `KNJ$(string)` converts four hexadecimal digits in the string to one two-byte Japanese character (Reference Manual, printed p.90).
- **Validation:** At least four characters are required; the first four must each be hexadecimal digits and form a Japanese character code or KI/KO code. More than four characters are allowed; only the first four are used. Any failed condition causes `Illegal function call`.
- **Use:** The resulting character string must be surrounded by KI/KO codes for use as Japanese text.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.90.

## Tests

DISK mode: valid code, KI/KO code, short input, non-hex input, and out-of-range code. ROM availability remains unverified.
