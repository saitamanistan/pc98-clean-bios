# STRING$

## Contract

- **Forms:** `STRING$(<count>, <string>)` and
  `STRING$(<count>, <character code>)`.
- **Result:** a string made of `<count>` copies of one character.
- **Character selection:** with a string argument only its first character is
  used; with a numeric argument the value must be 0–255.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `STRING$` entry, printed
  p. 226.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A string argument repeats its first character the requested number of times.
- A numeric argument repeats the character with that code.
- Only the first character of a longer string argument is used.
- UNVERIFIED: a count outside 0–255 and a code outside 0–255.
