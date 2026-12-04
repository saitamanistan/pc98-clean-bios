# KINSTR

## Contract

- **Signature/result:** `KINSTR([start,] string1, string2)` searches a string that may contain two-byte Japanese characters and returns the position found, or `0` when absent (Reference Manual, printed p.89).
- **Position units:** `start` is an integer character position. Two-byte Japanese characters count as one character; KI/KO control codes are included in the count. Omitted `start` defaults to 1. An empty `string2` returns `start`.
- **Mode:** The manual marks this DISK mode. ROM support is therefore not specified by this entry.
- **Errors:** Other invalid-start behavior is not stated.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.89.

## Tests

DISK-mode tests should cover mixed-width positions and KI/KO counting; ROM mode remains unsupported/unverified by this manual entry.
