# DEF SEG

## Contract

- **Form:** `DEF SEG = <segment base>`.
- **Effect:** sets the segment base used by `PEEK`, `POKE`, `BLOAD`, `BSAVE`,
  `CALL` and `USR`; those statements give addresses relative to it.
- **Value:** the physical address divided by 16.
- **Spacing:** `DEF` and `SEG` must be separated by at least one space;
  without it the text is a variable name.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DEF SEG` entry, printed
  p. 94.
- **ROM applicability:** manual contract; ROM measurement pending.

## In-tree support

- `DEF SEG = <numeric expression>` selects the base used by `PEEK`.
- The default segment and reset semantics are UNVERIFIED. The in-tree default
  currently starts at segment 0000h and resets with `RUN`/`CLEAR`.
- `SEGPTR()` is not implemented; its target-ROM area addresses remain
  UNVERIFIED.

## Tests

- `DEF SEG = &H1000` sets the test segment used by the synthetic PEEK case.
- After `DEF SEG = SEGPTR(2)`, `PEEK(0)` reads the first byte of the
  machine-code area.
- UNVERIFIED: valid segment ranges on the ROM bank.
