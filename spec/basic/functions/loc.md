# LOC

## Contract

- **Form:** `LOC(<file number>)`.
- **Random disk file:** the number of the last record read or written by
  `GET`/`PUT`.
- **Sequential disk file:** the count of records read or written since the file
  was opened.
- **Keyboard file:** characters already in the keyboard buffer.
- **RS-232C line file:** characters in the input buffer; `LOC` can be used to
  watch the buffer filling when no read is being performed.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LOC` entry, printed
  p. 140.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- After `GET #1, 5`, `LOC(1)` returns 5.
- Sequential writing advances the count with each record.
- UNVERIFIED: the value for a file opened for output with no data yet.
