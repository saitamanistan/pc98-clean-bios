# EDIT

## Contract

- **Form:** `EDIT <line>`.
- **Effect:** displays the line and enters the program editor, where the
  editing keys (ROLL UP/DOWN, cursor keys and the control codes in
  `../console.md`) modify the line.
- **Current line:** `.` selects the interpreter's current line — the last line
  shown by `LIST` or last changed.
- **Compiler:** unavailable.
- **Error:** editing a program saved with the `P` option raises
  `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `EDIT` entry, printed
  p. 101.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `EDIT n` displays line n and leaves the cursor at its start.
- `EDIT .` displays the current line.
- UNVERIFIED: exact key set accepted in the editor on the ROM bank.
