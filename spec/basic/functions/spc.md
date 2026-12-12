# SPC

## Contract

- **Syntax/context:** `SPC(n)` is an output control usable only inside output statements such as `PRINT` or `LPRINT`; it is not a string expression (Reference Manual, printed p.146).
- **Behavior:** Outputs `n` spaces in the current output line. `n` is in `-32768..32767`; negative values are treated as zero. A nonnegative value at least the current `WIDTH` is reduced modulo that width.
- **Errors:** No additional error behavior is specified.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.146.

## Tests

Verify width-dependent wrapping and device-specific output behavior on the target ROM.
