# FILES / LFILES

## Contract

- **Forms:** `FILES [<file descriptor>]` and `LFILES [<file descriptor>]`.
- **Effect:** lists file names, sizes and creation dates; `FILES` on the screen,
  `LFILES` on the printer.
- **Selection:** with no argument the current directory of the current drive;
  a drive alone selects that drive's current directory; a name or wildcard
  selects matching entries; a leading `\` selects an absolute path.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `FILES/LFILES` entry,
  printed pp. 108–109.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- Listing a directory produces one entry per file.
- A wildcard lists only matching files.
- UNVERIFIED: exact column layout and date format.
