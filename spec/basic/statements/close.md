# CLOSE

## Contract

- **Forms:** `CLOSE [[#]<file number>, …]`, with or without `#`.
- **Effect:** closes the file or files and releases their numbers; with no
  numbers, every open file is closed.
- **Status:** after closing, the file number can be used by a new `OPEN`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CLOSE` entry, printed
  p. 47.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- Closing one file leaves the others open.
- After `CLOSE 1`, `OPEN … AS #1` succeeds.
- Closing an already closed file: UNVERIFIED.
