# LEN

## Contract

- **Form:** `LEN(<string expression>)`.
- **Result:** the total byte length of the string.
- **Counting:** spaces and non-printing control characters (codes 0–31) count;
  a two-byte character counts as two bytes.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LEN` entry, printed
  p. 134.
- **ROM applicability:** manual contract; ROM measurement pending. The
  character-aware variant `KLEN` is separate.

## Tests

- A plain ASCII string returns its character count.
- A string with spaces returns the length including them.
- A string containing a two-byte character returns two bytes for that
  character.
- The empty string returns 0.
