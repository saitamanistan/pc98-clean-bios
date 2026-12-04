# KILL

## Contract

- **Form:** `KILL <file descriptor>`.
- **Effect:** deletes the named disk file.
- **Conditions:** the file must be closed, and exactly one file is deleted —
  wildcards are not allowed in the descriptor.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KILL` entry, printed
  p. 128.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- A closed file is removed and no longer appears in `FILES`.
- A wildcard descriptor is rejected; the message is UNVERIFIED.
