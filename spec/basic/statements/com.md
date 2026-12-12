# COM ON/OFF/STOP

## Contract

- **Forms:** `COM [(<line>)] ON`, `COM OFF`, `COM [(<line>)] STOP`.
- **Effect:** permits, forbids or suspends the RS-232C receive interrupt.
  `ON` branches to the routine set by `ON COM GOSUB` on each reception;
  `STOP` remembers a reception and branches once `COM ON` is given again.
- **Line numbers:** 1 = first RS-232C line; 2 and 3 need additional interface
  boards. Omitting the number applies to all lines.
- **Preconditions:** `COM ON` takes effect only after the RS-232C line has
  been opened. Inside the handler interrupts are automatically suspended, so
  no `COM OFF` is needed at its start.
- **Program end:** `COM OFF` should be executed when the program ends.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `COM ON/OFF/STOP`
  entry, printed p. 86.
- **ROM applicability:** manual contract; ROM measurement pending; RS-232C
  hardware and device-file support in ROM mode are UNVERIFIED.

## Tests

- After `COM(1) ON` and an open line, received data enters the handler.
- `COM OFF` stops the branching.
- `COM STOP` then reception then `COM ON` branches once.
