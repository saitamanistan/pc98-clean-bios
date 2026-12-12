# END

## Contract

- **Form:** `END` (no operands).
- **Behaviour:** terminates program execution, closes all open files, and
  returns to command level. A compiled program returns control to MS-DOS
  instead.
- **Placement:** `END` may appear anywhere a statement may appear, and more
  than one `END` may exist.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `END` entry, printed
  p. 101.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Reaching `END` stops execution: statements after it do not run.
- Files opened before `END` are closed; observable through a later open or a
  file-status check (see the file sheets when added).
- Control returns to command level, so a subsequent direct command works.
- UNVERIFIED: interaction with `CONT` (whether `END` allows resumption).
