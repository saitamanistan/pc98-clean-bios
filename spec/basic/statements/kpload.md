# KPLOAD

## Contract

- **Form:** `KPLOAD <kanji code>, <integer array>`.
- **Effect:** registers a user-defined character pattern in the system font.
- **Code range:** `&H7621`–`&H767E` and `&H7721`–`&H777E`; a code outside the
  range raises `Illegal function call`. Some machines restrict the upper block
  to `&H7621`–`&H765F`, which BASIC does not check.
- **Array:** declared with `DIM` as a one-dimensional integer array of 18
  elements; elements 3–18 hold the dot image of the character.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KPLOAD` entry, printed
  p. 132.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A registered code displays the pattern supplied in the array.
- A code below `&H7621`, between the two blocks or above `&H777E` raises
  `Illegal function call`.
- UNVERIFIED: whether the array must be 18 elements exactly.
