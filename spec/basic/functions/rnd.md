# RND

## Contract

- **Form:** `RND[(<numeric expression>)]`.
- **Result:** a value in the range 0 (inclusive) to 1 (exclusive).
- **Sequence:** the same sequence restarts each time `RUN` or `CLEAR` executes.
  `RANDOMIZE` changes the sequence.
- **Argument meaning:**
  - negative: reinitialises the sequence;
  - zero: repeats the previous value;
  - positive: produces the next value;
  - omitted (with the parentheses): same as a positive argument.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RND` entry, printed
  p. 207.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Every produced value satisfies 0 ≤ value < 1.
- `RND(0)` repeated returns the same value.
- Restarting the program reproduces the same sequence; `RANDOMIZE` changes it.
- UNVERIFIED: the exact generator and the sequence itself.

## In-tree support

- `RND`, `RND()`, and `RND(expression)` implement the range and the documented
  positive, zero, and negative argument state rules. `RANDOMIZE <expression>`
  seeds the in-tree generator.
- The generator sequence is an in-tree choice and is not evidence of ROM
  compatibility. Exact ROM sequence and statistical behavior remain
  UNVERIFIED.
