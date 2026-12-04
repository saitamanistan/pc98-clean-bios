# KEXT$

## Contract

- **Form:** `KEXT$(<string>, <function>)`.
- **Result:** only the characters of one type are extracted:
  - 0 — single-byte alphanumeric/kana characters;
  - 1 — two-byte Japanese characters.
- **Empty:** when the string has no character of the requested type the result
  is the null string.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KEXT$` entry, printed
  p. 126.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Function 0 keeps only single-byte characters and 1 only two-byte ones.
- The two results concatenate back to the original when the parts are
  re-joined in order.
- A string without the requested type returns the empty string.
