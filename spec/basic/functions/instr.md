# INSTR

## Contract

- **Signature/result:** `INSTR([start,] string1, string2)` searches `string1` and returns the position of `string2`, or `0` if it is not found (Reference Manual, printed p.84).
- **Start:** `start` is an integer character position; when omitted it defaults to 1. An empty `string2` returns `start`.
- **Character set:** This function cannot be used for two-byte Japanese strings; the manual directs those searches to `KINSTR`.
- **Errors:** Other invalid-start and argument behavior is not specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.84.

## Tests

Measure out-of-range `start` handling and exact position conventions on the target ROM.
