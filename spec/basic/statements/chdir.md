# CHDIR

## Contract

- **Form:** `CHDIR [<drive>]<directory>`.
- **Effect:** changes the current directory of the given drive (the current
  drive when omitted).
- **Path:** absolute from `\`, or relative to the current directory, with `..`
  for the parent.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CHDIR` entry, printed
  p. 37.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- After `CHDIR` into a directory, `FILES` lists its contents.
- `CHDIR ".."` returns to the parent directory.
- UNVERIFIED: chdir into a missing directory.
