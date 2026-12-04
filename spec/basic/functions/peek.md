# PEEK

## Contract

- **Form:** `PEEK(<address>)`.
- **Result:** one byte read from memory at the address, relative to the segment
  base last set by `DEF SEG`.
- **Address:** 0–65535.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PEEK` entry, printed
  p. 177.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After `POKE`, `PEEK` of the same address returns the written byte.
- Two different segment bases address different bytes at the same offset.
- UNVERIFIED: reading outside the segment's valid memory.
