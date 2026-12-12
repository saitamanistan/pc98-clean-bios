# POKE

## Contract

- **Form:** `POKE <address>, <expression>`.
- **Effect:** writes one byte to memory at the given address, relative to the
  segment base last set by `DEF SEG`.
- **Address:** 0–65535.
- **Data:** 0–255; a fractional value is rounded to an integer before writing.
- **Caution:** overwriting BASIC's work area corrupts the interpreter.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `POKE` entry, printed
  p. 188.
- **ROM applicability:** manual contract; ROM measurement pending. The usable
  address range on the ROM bank is UNVERIFIED.

## Tests

- A byte written with `POKE` is read back by `PEEK` at the same address and
  segment.
- A value of 255 and a value of 0 survive the round trip.
- A fractional value is rounded (for example 1.6 stores 2).
