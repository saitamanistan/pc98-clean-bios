# KMID$

## Contract

- **Form:** `KMID$(<string>, <start>[, <count>])`.
- **Result:** `<count>` characters starting at character position `<start>`;
  a two-byte Japanese character counts as one character.
- **Boundaries:** a start beyond the string length returns the null string; an
  omitted count, or a count beyond the remainder, returns the rest of the
  string.
- **Mode:** Japanese character mode only; otherwise `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KMID$` entry, printed
  p. 131.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Positions count Japanese characters as one.
- Omitting the count returns the remainder.
- A start past the end returns the empty string.

## In-tree implementation reading (2026-12-05)

Implemented in basic/src/core.c. Two points the manual
leaves open are read as follows in-tree, pending the rig
measurements in kanji-strings.md: character positions
count real characters only (the KI/KO markers are
structural, not positions), and an extraction holding a
two-byte character is returned bracketed with its own
KI/KO pair (a one-byte-only result is bare). The pinned
case (start past the end -> null string) is independent
of both readings.
