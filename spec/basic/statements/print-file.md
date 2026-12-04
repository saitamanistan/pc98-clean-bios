# PRINT#

## Contract

- **Forms:** `PRINT #<file number>, <expression>[<separator> <expression>…]`
  and `PRINT #<file number>, USING <format>; <expression>…`.
- **Target:** a file opened for output — a sequential file, the screen file,
  the printer, or an RS-232C line file.
- **Formatting:** values are written in the same form as `PRINT` writes them to
  the screen.
- **Sequential files:** values must be separated so that `INPUT#` can read them
  back; `PRINT#` writes its arguments with the separators given (`,` `;`), and
  adjacent quoted strings need no separator (they behave like `;`).
- **USING form:** `PRINT #n, USING <format>; <expression>…` applies the
  `PRINT USING` format characters to the output (`statements/print-using.md`).
- **Limitation:** the screen file (`SCRN:`) cannot output Japanese data.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PRINT#` entry, printed
  pp. 192–194; `PRINT# USING` p. 197.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.
  sequential-file forms belong to the DISK layer.

## Tests

- A written number is followed by the same trailing space the screen form
  produces.
- A semicolon keeps the next value on the same line; a comma advances to the
  next zone.
- Data written with quoting is read back by `INPUT#` with the commas intact.
- The USING form formats the value as `PRINT USING` does.
- UNVERIFIED: line-ending bytes written at the end of each output line.
