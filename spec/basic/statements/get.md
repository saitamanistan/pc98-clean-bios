# GET

## Contract

- **Forms:** `GET [#]<file number>[, <number>]`.
- **Disk file (random mode):** reads the record `<number>` into the buffer;
  record numbers are 1–65535. Without a number, the record after the last
  `GET`/`PUT` is read.
- **Keyboard file (`KYBD:`):** `<number>` is the byte count to read, 0–255;
  omitted or 0 reads 256 characters.
- **Interaction:** after `GET`, a sequential read such as `INPUT#` takes data
  from the buffer.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `GET` entry, printed
  pp. 112–113.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- `GET #1, 3` fills the buffer with record 3 and the field variables show it.
- Consecutive `GET` without a number read successive records.
- A keyboard `GET` of n bytes leaves n characters in the buffer.
- UNVERIFIED: reading past the last record.
