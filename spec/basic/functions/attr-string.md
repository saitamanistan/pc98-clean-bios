# ATTR$

## Contract

- **Forms:** `ATTR$(#<file number>)` and `ATTR$(<file descriptor>)`.
- **Result:** a two-character attribute string:
  - two spaces — no attribute;
  - ` P` — write-protected;
  - `E ` — a program file saved with the `P` option.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ATTR$` entry, printed
  p. 31.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- A normal file returns two spaces.
- A file write-protected by `SET` returns ` P`.
- A `P`-saved program returns `E `.
