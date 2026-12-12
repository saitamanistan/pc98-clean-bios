# DELETE

## Contract

- **Forms:** `DELETE <start>[-<end>]`, `DELETE -<end>`.
- **Effect:** removes the program lines in the range. A start alone deletes
  that line; `-<end>` deletes from the first line through `<end>`.
- **Operands:** both endpoints cannot be omitted.
- **Current line:** `.` refers to the line the interpreter's pointer marks —
  the last line shown by `LIST` or last changed by the editor.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DELETE` entry, printed
  p. 95.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A range removes exactly those lines and keeps the rest.
- `DELETE -n` removes everything up to and including line n.
- `DELETE .` removes the current line.
- `DELETE` with no operand: UNVERIFIED error.
