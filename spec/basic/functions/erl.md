# ERL

## Contract

- **Form:** `ERL` (no arguments).
- **Result:** During an error handler, returns the BASIC line number where the current error occurred. The manual identifies its intended use with `ON ERROR GOTO`.
- **Context:** The value is defined at error time; behavior outside an error-handling context is not specified in this entry.
- **Mode:** Not marked DISK-only. Target ROM error-handler availability and exact lifetime of the value require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, ERL/ERR entry, printed p. 71. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test the reported line in a reference-ROM `ON ERROR GOTO` handler and behavior outside a handler.
