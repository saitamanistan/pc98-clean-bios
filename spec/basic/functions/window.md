# WINDOW (function)

## Contract

- **Signature/result:** `WINDOW(kind)` returns a coordinate of the current world-coordinate window (Reference Manual, printed p.161).
- **Kinds:** 0 upper-left X; 1 upper-left Y; 2 lower-right X; 3 lower-right Y. The returned values are in world coordinates.
- **Errors:** Behavior for values outside 0–3 is not specified in this entry.
- **Mode:** No DISK-only marker appears in the function entry; target-ROM support remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.161.

## Tests

Verify returned coordinates after WINDOW statement changes on the target ROM.

## Verified subset for this implementation stage

- `WINDOW(0..3)` reports the four bounds most recently set by the WINDOW
  statement. An initial default is not asserted.
