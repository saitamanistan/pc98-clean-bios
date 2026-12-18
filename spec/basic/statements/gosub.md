# GOSUB

## Contract

- A protected BASIC file on the local test disk encodes the label marker
  as byte `2Ah`; the in-tree typed-program tokenizer uses `F5h`. The
  following counted label name in the observed file follows the same
  one-character form. Other disk label forms remain UNVERIFIED.

- **Forms:** `GOSUB <line>` and `GOSUB <label>`.
- **Behaviour:** transfers control to the named line, starting a subroutine that
  is expected to end with `RETURN`; the return address is the statement after
  the `GOSUB`.
- **Nesting:** a subroutine may call another subroutine (multiple levels).
  Nesting is limited only by the stack area that `CLEAR` controls.
- **Stack exhaustion:** when nested calls exhaust the stack the run stops with
  an "Out of memory" error.
- **Labels:** the manual allows a label name in place of the line number.
- **Errors:** undefined target: UNVERIFIED (the manual does not give the
  message).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `GOSUB` entry, printed
  p. 114; nesting note on p. 115.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A call returns to the statement after `GOSUB`, observable through a counter
  or a printed value after the call.
- Nested calls (two or three levels) return in reverse order.
- Deep recursion eventually reports "Out of memory"; the exact depth is
  UNVERIFIED.
- UNVERIFIED: behaviour of falling through into a subroutine without `GOSUB`
  (see `return.md`).
