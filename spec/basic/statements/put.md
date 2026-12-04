# PUT

## Contract

- **Form:** `PUT [#]<file number>[, <record>]`.
- **Disk file (random mode):** writes the buffer to record `<record>`;
  numbers are 1–65535. Without a number, the record after the last `GET`/`PUT`
  is written.
- **Other devices:** the effect on the printer and the screen file differs from
  the disk case; the manual describes those cases separately (UNVERIFIED for
  the minimal configuration).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PUT` entry, printed
  pp. 198–199.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- `PUT` to a record, then `GET` of the same record, returns the field values
  written.
- Consecutive `PUT` without a record number write successive records.
- UNVERIFIED: record numbers outside 1–65535 and the printer/screen forms.
