# ERL / ERR

## Contract

- **Forms:** `ERL` and `ERR`, no arguments.
- **ERL:** the line number in which the error occurred.
- **ERR:** the error code.
- **Setting:** both are set when an error is raised and are read inside an
  `ON ERROR GOTO` handler.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ERL/ERR` entry, printed
  p. 105.
- **ROM observations:** a handler for `ERROR 11` on line 20 reads
  `ERR=11` and `ERL=20`. After `RESUME NEXT` the resumed statement
  reads `ERR=0` and `ERL=20`.

## Tests

- A forced error on a known line sets `ERL` and `ERR` to the documented values.
- Both are readable in direct mode after the program stops.
- UNVERIFIED: initial values before any error.
