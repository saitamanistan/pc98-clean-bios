# KTYPE

## Contract

- **Form:** `KTYPE(<string>, <position>)`.
- **Result:** the type of the character at the given byte position:
  - 0 — single-byte alphanumeric/kana character;
  - 1 — two-byte full-width character;
  - 2 — two-byte half-width character.
- **Position:** counted in bytes from the start of the string; a single-byte
  character counts as one byte, other characters as two.
- **Errors:** position 0, a position beyond the string length, or an empty
  string raises `Illegal function call`; so does use outside Japanese character
  mode.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KTYPE` entry, printed
  p. 133.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Position 1 of a two-byte character returns 1.
- A single-byte character position returns 0.
- Position 0 and an over-long position raise `Illegal function call`.

## In-tree implementation reading (2026-12-05)

Implemented in basic/src/core.c. The class of a byte
position is the class of the character covering that
byte; a position on a KI/KO marker byte reports 0, and a
position on the second byte of a two-byte character
reports that character's class. Both points are
UNVERIFIED against the genuine ROM (kanji-strings.md).
No case pins KTYPE yet.
