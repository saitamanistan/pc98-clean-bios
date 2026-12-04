# VIEW (function)

## Contract

- **Signature/result:** `VIEW(kind)` returns one coordinate of the current viewport in screen coordinates (Reference Manual, printed p.156).
- **Kinds:** 0 top-left X; 1 top-left Y; 2 bottom-right X; 3 bottom-right Y. The manual documents kind values 0–3.
- **Errors:** Behavior for values outside 0–3 is not specified in this entry.
- **Mode:** No DISK-only marker appears in the function entry; target-ROM support remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.156.

## Tests

Verify values against the viewport set by the VIEW statement on the target ROM.
