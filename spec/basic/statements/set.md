# SET

## Contract

- **Forms:** `SET <file descriptor>, <attribute>` and
  `SET <file number>, <attribute>`.
- **Effect:** sets or clears the write-protect attribute.
  - `P` sets write-protect.
  - A space or the empty string clears it.
- **Scope:** form 1 applies the attribute to the named file itself; form 2
  applies it only while the file is open.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SET` entry, printed
  p. 217.
- **ROM applicability:** manual contract; ROM measurement pending; DISK-only.

## Tests

- After `SET … , "P"`, `ATTR$` reports the write-protect marker and writing
  fails.
- Clearing the attribute allows writing again.
