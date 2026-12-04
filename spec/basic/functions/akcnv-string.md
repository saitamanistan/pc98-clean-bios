# AKCNV$

## Contract

- **Form:** `AKCNV$(<string>)`.
- **Result:** every single-byte alphanumeric/kana character replaced by its
  two-byte full-width equivalent; two-byte Japanese characters are left
  unchanged.
- **Mode:** Japanese character mode only; in graphic-character mode the call
  raises `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `AKCNV$` entry, printed
  p. 30.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Single-byte letters and kana become full-width.
- Existing two-byte characters pass through unchanged.
- `KACNV$(AKCNV$(s))` returns the original for convertible text.
