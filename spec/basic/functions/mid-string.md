# MID$ (function)

## Contract

- **Form:** `MID$(<string>, <start>[, <count>])`.
- **Result:** `<count>` characters starting at position `<start>`, counted from
  1.
- **Ranges:** start 1–255, count 0–255.
- **Boundaries:** with the count omitted, or when fewer than `<count>`
  characters remain, the rest of the string is returned. When `<start>` is
  greater than the string length the result is the empty string.
- **Mixed-width strings:** behaviour on strings that mix single-byte and
  two-byte characters depends on byte boundaries; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `MID$(関数)` entry,
  printed p. 145.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A start of 1 and a count within the string return the leading substring.
- Omitting the count returns the remainder from the start position.
- A count larger than the remainder returns the remainder.
- A start past the end returns the empty string.
- UNVERIFIED: mixed single-byte/two-byte boundaries.
