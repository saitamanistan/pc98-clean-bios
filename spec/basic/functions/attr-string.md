# ATTR$

## Contract

- **Forms:** `ATTR$(#<file number>)` and `ATTR$(<file descriptor>)`.
- **Result:** a two-character attribute string:
  - two spaces — no attribute;
  - ` P` — write-protected;
  - `E ` — a program file saved with the `P` option.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ATTR$` entry, printed
  p. 31.
- **ROM applicability:** manual contract; ROM measurement pending; DISK-only.

## Tests

- A normal file returns two spaces.
- A file write-protected by `SET` returns ` P`.
- A `P`-saved program returns `E `.
