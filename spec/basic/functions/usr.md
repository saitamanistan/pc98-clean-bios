# USR

## Contract

- **Form:** `USR[<number>](<argument>)`.
- **Effect:** calls the machine-code function whose start address was set by
  `DEF USR`, at the `DEF SEG` base plus that relative address.
- **Number:** 0–9; omitted means 0.
- **Argument:** a variable, constant or expression passed to the routine.
- **Return:** the routine returns to BASIC with `IRET`.
- **Related:** `CALL` passes several arguments; `USR` takes one.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `USR` entry, printed
  p. 230.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A routine placed with `POKE` and registered by `DEF USR` returns a value
  observable in the expression that called `USR`.
- UNVERIFIED: how the argument is placed for the routine on the ROM bank.
