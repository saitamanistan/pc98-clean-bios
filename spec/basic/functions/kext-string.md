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

## In-tree implementation reading (2026-12-05)

Implemented in basic/src/core.c under token 4Ah (the
spelling decision is recorded in knext-string.md). A
class-1 result holding two-byte characters is returned
bracketed with a single KI/KO pair; a class-0 result is
the bare one-byte sequence. The genuine result
bracketing is UNVERIFIED (kanji-strings.md); the pinned
case observes both classes through LEN only, where the
class-0 result and the empty class-1 result are
independent of the reading.
