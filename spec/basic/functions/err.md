# ERR

## Contract

- **Form:** `ERR` (no arguments).
- **Result:** During an error handler, returns the error code for the error that occurred. The manual points to Appendix A for the mapping from error messages to codes and describes its use with `ON ERROR GOTO`.
- **Context:** Behavior outside an error-handling context is not specified in this entry.
- **Mode:** Not marked DISK-only. Target ROM error-handler availability and exact lifetime of the value require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, ERL/ERR entry, printed p. 71; error-code description in Appendix A. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test several built-in and user-raised error codes in a reference-ROM handler and behavior outside a handler.
