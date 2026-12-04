# AUTO

## Contract

- **Form:** `AUTO [<line>][, [<increment>]]`.
- **Effect:** generates line numbers for typing a program; each return advances
  the number by the increment.
- **Defaults:** line and increment both default to 10; with a comma and no
  increment, the increment of the previous `AUTO` is used.
- **Ending:** BREAK or `CTRL+C` returns to command level; the last generated
  line is not stored.
- **Existing lines:** a generated number already present is shown marked; typing
  text and return replaces that line, return alone deletes it.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `AUTO` entry, printed
  p. 32.
- **ROM applicability:** manual contract; ROM measurement pending; compiler
  behaviour does not apply to the interpreter.

## Tests

- Consecutive returns advance by the increment starting at the given line.
- An existing line is replaced by new text and deleted by an empty entry.
- BREAK stops generation without storing the pending line.
