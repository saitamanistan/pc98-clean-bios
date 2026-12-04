# WRITE#

## Contract

- **Form:** `WRITE #<file number>, <expression>[, <expression>…]`.
- **Target:** a file opened for output (sequential file, screen file, printer,
  or RS-232C line).
- **Separators:** a comma or a semicolon between expressions has the same
  effect; a comma is always written between values.
- **Format:** values are written without unnecessary blanks; strings are
  enclosed in double quotation marks; the comma itself is written as data.
- **End of record:** a carriage return (`CHR$(13)`) follows the values.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `WRITE#` entry, printed
  p. 244.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- Two values are written separated by a comma and terminated by a carriage
  return.
- A string value appears in quotes on the file.
- `INPUT#` reads the values back.
- UNVERIFIED: the exact treatment of a comma inside a string value.
