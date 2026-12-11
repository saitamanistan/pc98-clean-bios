# CALL

## Contract

- **Form:** `CALL <variable>[(<argument>[, <argument>…])]`.
- **Effect:** calls a machine-code subroutine already placed in memory (by
  `POKE` or `BLOAD`).
- **Address:** the variable holds the relative start address; it is added to
  the segment base last set by `DEF SEG`. An array variable cannot be used.
- **Arguments:** variables only — constants and expressions are not allowed —
  of any type. The method of passing them is described in the user's manual
  and is UNVERIFIED here.
- **Return:** the subroutine returns with the machine instruction `IRET`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CALL` entry, printed
  pp. 34–35.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A small routine that increments a passed variable is observable after
  `CALL`.
- The call reaches the address formed from the variable and the segment base.
- UNVERIFIED: the exact stack layout of the arguments.
