# FIELD

## Contract

- **Form:** `FIELD [#]<file number>, <width> AS <string variable>[, <width> AS <string variable>…]`.
- **Effect:** maps fields of the random file buffer to string variables (field
  variables) with the given byte widths.
- **Prerequisite:** the file must have been opened in random mode.
- **Widths:** 0–255 bytes each; the total must not exceed the record size
  declared at start-up (`/S`).
- **Assigning:** data is placed in a field with `LSET`/`RSET` and must not be
  longer than the field width. Numeric values are packed with `MKI$`, `MKS$`
  or `MKD$` (2, 4 or 8 bytes); a two-byte Japanese character needs two bytes.
- **Multiple mappings:** several `FIELD` statements may be applied to one
  buffer.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `FIELD` entry, printed
  p. 107.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.
  files are a DISK-mode feature.

## Tests

- Values set with `LSET` are visible through the field variable and reach the
  record after `PUT`.
- A value longer than the field width fails or is truncated: UNVERIFIED which.
- Two fields on one buffer occupy their declared offsets.
