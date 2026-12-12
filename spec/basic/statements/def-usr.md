# DEF USR

## Contract

- **Form:** `DEF USR[<number>] = <start address>`.
- **Effect:** assigns the start address of a machine-code function called with
  `USR`.
- **Number:** 0–9; up to ten functions can be defined; omitting the number
  means 0, so `USR0` and `USR` are equivalent.
- **Address:** relative to the segment base last set by `DEF SEG`.
- **Prerequisite:** the routine must already be in memory (`POKE`, `BLOAD`).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DEF USR` entry, printed
  p. 94.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `USR(<arg>)` after `DEF USR = addr` reaches the defined address.
- Definitions 0–9 are independent.
- UNVERIFIED: behaviour of a number outside 0–9.
