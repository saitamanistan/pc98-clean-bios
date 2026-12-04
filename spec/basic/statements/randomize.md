# RANDOMIZE

## Contract

- **Form:** `RANDOMIZE [<expression>]`.
- **Effect:** sets a new seed for the `RND` sequence. The seed is in the range
  −32768 to 32767.
- **Omitted argument:** the statement prompts for a seed value; an input
  outside the range raises `Overflow`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RANDOMIZE` entry,
  printed p. 201.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Two runs with the same seed produce the same `RND` sequence from the same
  point (the sequence itself is UNVERIFIED).
- Omitting the seed prompts for input.
- An out-of-range seed raises `Overflow`.

## In-tree support

- `RANDOMIZE <expression>` accepts a numeric seed and resets the RND
  sequence. The omitted-seed prompt and exact overflow presentation are not
  implemented; ROM behavior remains to be measured.
