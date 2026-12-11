# NEW

## Contract

- **Form:** `NEW`.
- **Effect:** erases the resident program, initialises every variable and
  closes all open files, then returns to command level.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `NEW` entry, printed
  p. 156.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After `NEW`, `LIST` shows no program and variables read back as 0 or the
  null string.
- Open files are closed.
