# HELP

## Contract

- **Forms:** `HELP ON`, `HELP OFF`, `HELP STOP` (the `HELP` function key).
- **Effect:** `ON` permits the HELP-key interrupt, so pressing the key branches
  to the routine set by `ON HELP GOSUB`; `OFF` forbids it and the key keeps its
  normal behaviour; `STOP` suspends it but remembers that the key was pressed,
  and a later `HELP ON` branches to the routine.
- **Program end:** the manual advises disabling the interrupt at the end of a
  program, otherwise the key loses its normal function.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `HELP ON/OFF/STOP`
  entry, printed p. 115.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After `HELP ON`, pressing the key runs the `ON HELP GOSUB` routine.
- `HELP OFF` restores the key's normal behaviour.
- `HELP STOP` followed by the key and then `HELP ON` runs the routine once.
