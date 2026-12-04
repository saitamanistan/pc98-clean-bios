# INSTR

## Contract

- **Forms:** `INSTR(<string1>, <string2>)` and
  `INSTR(<start>, <string1>, <string2>)`.
- **Result:** the 1-based position in `<string1>` where `<string2>` first
  occurs, or 0 when it does not occur.
- **Start position:** when omitted it is 1, so the search begins at the first
  character; otherwise the search begins at the given character position.
- **Empty search string:** `INSTR` with an empty `<string2>` returns the start
  position.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INSTR` entry, printed
  p. 123.
- **ROM applicability:** manual contract; ROM measurement pending. The
  kanji-aware variant `KINSTR` is separate.

## Tests

- A substring found at the beginning returns 1; found later returns its
  1-based offset.
- A missing substring returns 0.
- Supplying a start position skips earlier occurrences.
- An empty search string returns the start position.
