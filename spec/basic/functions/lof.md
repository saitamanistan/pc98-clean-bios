# LOF

## Contract

- **Form:** `LOF(<file number>)`.
- **Sequential disk file:** file size in bytes.
- **Random disk file:** the highest record number.
- **RS-232C line file:** bytes remaining in the input buffer (accepted input
  capacity).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LOF` entry, printed
  p. 141.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- A sequential file of known size reports that size in bytes.
- After a `PUT` to a higher record, the random file reports that record number.
- UNVERIFIED: the value for an empty file.
