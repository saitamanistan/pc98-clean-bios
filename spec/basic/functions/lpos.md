# LPOS

## Contract

- **Signature/result:** `LPOS(expression)` returns the current horizontal printer head position in columns (Reference Manual, printed p.100).
- **Argument:** The expression is a required dummy argument; its value has no meaning and it cannot be omitted.
- **Errors:** No error behavior is specified.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability and printer-specific measurements remain UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.100.

## Tests

Requires an output device or a reference probe to establish position update semantics.
