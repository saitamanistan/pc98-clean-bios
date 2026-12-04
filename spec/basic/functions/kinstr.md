# KINSTR

## Contract

- **Form:** `KINSTR(<string1>, <string2>)` or
  `KINSTR(<start>, <string1>, <string2>)`.
- **Result:** the character position of `<string2>` in `<string1>`, or 0 when
  it is absent.
- **Counting:** a two-byte Japanese character counts as one character, so the
  position is a character position, not a byte offset.
- **Start:** omitted means 1; an empty `<string2>` returns the start position.
- **Mode:** Japanese character mode only; otherwise `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KINSTR` entry, printed
  p. 129.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A substring after Japanese characters returns a character position, not a
  byte offset.
- A missing substring returns 0.
- A start position skips earlier occurrences.
