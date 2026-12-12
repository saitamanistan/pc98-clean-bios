# VIEW (function)

## Contract

- **Signature/result:** `VIEW(kind)` returns one coordinate of the current viewport in screen coordinates (Reference Manual, printed p.156).
- **Kinds:** 0 top-left X; 1 top-left Y; 2 bottom-right X; 3 bottom-right Y. The manual documents kind values 0–3.
- **Errors:** Behavior for values outside 0–3 is not specified in this entry.
- **Mode:** The Ver.6.2 reference documents `VIEW` as both a statement and a
  function.
- **Evidence:** NEC *N88-日本語BASIC(86)(Ver.6.2) リファレンスマニュアル*,
  `VIEW` entry (1991); the user supplied a transcription of the function
  query and the matching statement contract.

## Tests

Verify values against the four coordinates set by the VIEW statement and the
top-left LP update.
