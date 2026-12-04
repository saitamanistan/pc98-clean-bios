# RMDIR

## Contract

- **Form:** `RMDIR [<drive>]<directory>`.
- **Effect:** removes the named directory.
- **Limits:** the current directory itself cannot be removed, nor any
  directory that appears in the absolute path of the current directory.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RMDIR` entry, printed
  p. 206.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- An empty, non-current directory is removed and disappears from `FILES`.
- Removing the current directory fails; the error is UNVERIFIED.
