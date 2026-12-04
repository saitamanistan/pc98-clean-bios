# KLEN

## Contract

- **Form:** `KLEN(<string>[, <function>])`.
- **Result:** the count of characters of one type in the string:
  - 0 (default) — total characters, a two-byte Japanese character counting as
    one;
  - 1 — single-byte alphanumeric/kana characters;
  - 2 — two-byte Japanese characters;
  - 3 — two-byte full-width characters;
  - 4 — two-byte half-width characters.
- **Mode:** Japanese character mode only; otherwise `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KLEN` entry, printed
  p. 130.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Function 0 on mixed text counts each Japanese character once.
- The four type counts add up to the total.
- A string without the requested type returns 0.
