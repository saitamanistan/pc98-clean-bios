# PEN

## Contract

- **Signature/result:** `PEN(kind)` reads light-pen status or coordinates (Reference Manual, printed p.120).
- **Kinds:** 0 trigger sense: returns -1 if the pen is pressed and detects light, otherwise 0; a true value remains latched until the `ON PEN GOSUB` handler is entered. 1 returns horizontal and 2 vertical character coordinates while the pen is pressed and detects light.
- **Errors/state:** Kind outside 0–2 causes `Illegal function call`. Values are available only while `PEN ON`.
- **Mode:** No DISK-only marker appears in the entry; target-ROM hardware support remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.120.

## Tests

Requires light-pen hardware or a faithful reference measurement; no software-only expectation is asserted.
