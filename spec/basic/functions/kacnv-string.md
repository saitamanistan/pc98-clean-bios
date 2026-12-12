# KACNV$

## Contract

- **Signature/result:** `KACNV$(string)` converts two-byte fullwidth characters to their corresponding one-byte alphanumeric/kana characters (Reference Manual, printed p.85).
- **Errors/unsupported inputs:** The OCR entry's following continuation is partly corrupted; conversion behavior for unmappable characters, halfwidth two-byte characters, and control codes is not stated here.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.85.

## Tests

DISK-only behavior beyond the headline conversion is unverified pending a clearer manual page or measured reference behavior.

## In-tree decision (2026-12-05)

Not implemented in ROM mode: the manual marks the
function DISK mode and no case pins ROM behaviour, so
availability is recorded as UNVERIFIED rather than
guessed. A call in-tree falls through to ?SN, as before.
