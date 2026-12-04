# MKDIR

## Contract

- **Form:** `MKDIR <directory>`.
- **Effect:** creates a directory on the given drive (current drive when
  omitted).
- **Path:** absolute from `\`, or relative to the current directory, with `..`
  for the parent.
- **Nesting:** only the last component is created; the preceding directories
  must already exist.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `MKDIR` entry, printed
  p. 146.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- A created directory appears in `FILES` and can be entered with `CHDIR`.
- A multi-level path whose parent is missing fails; the error is UNVERIFIED.
