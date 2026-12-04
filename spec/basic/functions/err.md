# ERR

## Contract

- **Form:** `ERR`, no argument.
- **Result:** the code of the last error raised.
- **Use:** read inside an `ON ERROR GOTO` handler to select recovery; set by
  run-time errors and by `ERROR`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ERL/ERR` entry, printed
  p. 105.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A forced error sets `ERR` to the requested code.
- The handler compares `ERR` and takes different paths per code.
- UNVERIFIED: value before the first error.
