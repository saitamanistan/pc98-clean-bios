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
- **ROM measurements:** an IRET-only routine returned the supplied integer
  or single-precision argument unchanged. On entry DS:BX pointed to the
  result work area at 0060:141A; the type byte at 0060:1414 was 2 for an
  integer and 4 for a single-precision value. A routine writing the integer
  1234 to DS:[BX] made `USR(123)` return 1234. An undefined USR reports
  `Undefined user function`. Other types and entry registers are unverified.

## Tests

- A routine placed with `POKE` and registered by `DEF USR` returns a value
  observable in the expression that called `USR`.
- UNVERIFIED: how the argument is placed for the routine on the ROM bank.
