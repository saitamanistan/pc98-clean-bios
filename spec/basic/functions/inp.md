# INP

## Contract

- **Signature/result:** `INP(port-number)` reads and returns the 8-bit value at the specified input port (Reference Manual, printed p.81).
- **Input domain:** Port number `0..32767` (`&H0000..&H7FFF`). Port-to-device mapping is hardware-specific and referred to the hardware manual.
- **Errors:** No error behavior is specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability and port behavior remain UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.81.

## Tests

Requires measured safe input-port fixtures; do not infer hardware values.
