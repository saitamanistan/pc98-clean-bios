# MERGE

## Contract

- **Form:** `MERGE <file descriptor>`.
- **Effect:** merges the program stored on disk into the program in memory.
- **Collision:** when both have the same line number, the line from the disk
  file is kept.
- **Requirement:** the file must have been saved in ASCII form; otherwise the
  error `Sequential I/O only` is reported.
- **Follow-up:** `CHAIN MERGE` can merge and run in one step.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `MERGE` entry, printed
  p. 144.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- Merging two programs produces a program containing both line sets.
- A duplicated line number takes the disk version.
- Merging a binary-saved file reports `Sequential I/O only`.
