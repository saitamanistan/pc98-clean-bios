# RANDOMIZE

## Contract

- **Form:** `RANDOMIZE [<expression>]`.
- **Effect:** sets a new seed for the `RND` sequence. The seed is in the range
  −32768 to 32767.
- **Omitted argument:** the statement prompts for a seed value; an input
  outside the range raises `Overflow`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RANDOMIZE` entry,
  printed p. 201.
- **ROM applicability:** bare `RANDOMIZE` prompts
  `Random number seed (-32768 to 32767)?` and reads a seed in
  `[-32768, 32767]` (measured on the PC-9821 reference ROM).

## Tests

- Two runs with the same seed produce the same `RND` sequence from the same
  point (the sequence itself is UNVERIFIED).
- Omitting the seed prompts `Random number seed (-32768 to 32767)?` and
  accepts an integer seed.
- An out-of-range seed raises `Overflow`.

## In-tree support

- `RANDOMIZE` accepts an optional numeric seed in `[-32768, 32767]`; when
  omitted, it prompts `Random number seed (-32768 to 32767)?` and reads
  the seed from console input. Exact out-of-range overflow presentation
  remains to be measured.
