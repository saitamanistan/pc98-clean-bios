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

## In-tree decision (2026-12-05)

Not implemented in this stage: the entry is Japanese-mode
(not DISK), but no case pins the conversion, and the
one-byte -> full-width mapping table needs a specimen or
a ROM measurement to build from - it is not guessed here.
A call in-tree falls through to ?SN, as before. Recorded
as a deferred decision, not an availability claim.
