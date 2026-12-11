# LEFT$

## Contract

- **Form:** `LEFT$(<string>, <count>)`.
- **Result:** the leftmost `<count>` characters of the string.
- **Range:** count 0–255.
- **Boundaries:** a count of 0 gives the empty string; a count greater than the
  string length gives the whole string.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LEFT$` entry, printed
  p. 133.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A middle count returns exactly that many leading characters.
- Count 0 returns the empty string.
- Count equal to or greater than the length returns the whole string.
