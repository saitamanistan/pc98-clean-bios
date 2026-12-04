# LPOS

## Contract

- **Form:** `LPOS(<dummy>)`.
- **Result:** the current horizontal head position (column) of the printer in
  use.
- **Argument:** required but ignored.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LPOS` entry, printed
  p. 142.
- **ROM applicability:** manual contract; ROM measurement pending; printer
  availability in ROM mode is UNVERIFIED.

## Tests

- After printing n characters on the printer, `LPOS` returns n.
- UNVERIFIED: behaviour with no printer attached.
