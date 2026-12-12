# INKEY$

## Contract

- **Form:** `INKEY$` (no argument).
- **Result:** the next key character, or the null string when no key is
  pending.
- **Behaviour:** does not wait for a key and does not echo it; characters
  already in the keyboard buffer are returned first.
- **Exclusions:** BREAK and `CTRL+C` are not returned.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INKEY$` entry, printed
  p. 118.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- With no key pressed, `INKEY$` returns an empty string immediately.
- A typed character is returned once and not displayed.
- Extended keys (function keys, arrows): the returned character(s) are
  UNVERIFIED.
