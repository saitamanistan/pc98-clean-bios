# KACNV$

## Contract

- **Form:** `KACNV$(<string>)`.
- **Result:** every two-byte full-width character replaced by the
  corresponding single-byte alphanumeric/kana character; single-byte
  characters are left unchanged.
- **Errors:** `Illegal function call` when the mode is not Japanese character
  mode, or when the string contains a two-byte character with no single-byte
  equivalent.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KACNV$` entry, printed
  p. 126.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Full-width letters and kana become single-byte.
- A two-byte character without an equivalent raises `Illegal function call`.
- `AKCNV$(KACNV$(s))` returns the original for convertible text.
