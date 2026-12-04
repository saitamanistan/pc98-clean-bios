# NAME

## Contract

- **Form:** `NAME <old file descriptor> AS <new file descriptor>`.
- **Effect:** renames a disk file.
- **Rules:** the file must be closed; both descriptors must name the same
  drive; the old descriptor must include the extension when the file has one.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `NAME` entry, printed
  p. 155.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- The renamed file appears under the new name and not the old one.
- Renaming to a different drive is rejected; the error is UNVERIFIED.
