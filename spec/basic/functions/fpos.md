# FPOS

## Contract

- **Form:** `FPOS(file-number)`.
- **Result:** Returns the physical current position of the specified file. For a disk file, this is the sequential sector number of the last read/write position, numbered from 0 at head 0, track 0, sector 1. For a printer file, it returns the printer head position, equal to `LPOS`'s result.
- **Errors:** Invalid file-number behavior is not described in this entry.
- **Mode:** Not marked DISK-only, although disk-file semantics require a disk file. Target ROM availability and other device positions need confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, FPOS entry, printed p. 75. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test sector progression and printer-position equivalence with `LPOS`; device coverage remains open.
