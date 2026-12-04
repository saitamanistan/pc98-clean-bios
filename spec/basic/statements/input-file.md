# INPUT#

## Contract

- **Form:** `INPUT #<file number>, <variable>[, <variable>…]`.
- **Effect:** reads values from a sequential file and assigns them to the
  variables in order.
- **Types:** each variable must match the type of the data read.
- **Separators:** numeric data is delimited by a space, a comma or a carriage
  return; string data by a comma or a carriage return.
- **Buffer interaction:** data already read into the buffer by `GET` is used
  first.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INPUT#` entry, printed
  pp. 120–121.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.
  are a DISK-mode feature.

## Tests

- Values written by `WRITE#` are read back into matching variables.
- A comma separates two values; a carriage return ends a record.
- A type mismatch: UNVERIFIED message.
