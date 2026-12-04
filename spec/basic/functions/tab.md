# TAB

## Contract

- **Syntax/context:** `TAB(n)` is an output control usable only inside `PRINT`, `LPRINT`, and similar output statements; it cannot be used as a string expression (Reference Manual, printed p.149).
- **Behavior:** Inserts spaces from the beginning of the output line to column `n`. `n` may be `-32768..32767`; negative values are treated as zero. Positive values at least the current `WIDTH` are reduced modulo that width.
- **Errors:** No additional error behavior is specified.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.149.

## Tests

Verify column semantics, width wrap, and output-device handling on the target ROM.
