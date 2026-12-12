# INSTR

## Contract

- **Forms:** `INSTR(<string1>, <string2>)` and
  `INSTR(<start>, <string1>, <string2>)`.
- **Result:** the 1-based position in `<string1>` where `<string2>` first
  occurs, or 0 when it does not occur.
- **Start position:** when omitted it is 1, so the search begins at the first
  character; otherwise the search begins at the given character position.
  The reference reports `Illegal function call` for start 256.
- **Empty search string:** if the first string is nonempty, an empty
  second string returns the start position, even when it exceeds the first
  string's length. An empty first string returns zero.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INSTR` entry, printed
  p. 123.
- **ROM applicability:** measured on PC-9821 in `edge/ed04_string_funcs`
  and a follow-up probe of empty strings. The kanji-aware variant
  `KINSTR` is separate.

## Tests

- A substring found at the beginning returns 1; found later returns its
  1-based offset.
- A missing substring returns 0.
- Supplying a start position skips earlier occurrences.
- An empty search string returns the start position.
