# RENUM

## Contract

- **Form:** `RENUM [<new start>][, <old start>][, <increment>]`.
- **Defaults:** new start 10, old start the first line of the program,
  increment 10.
- **Effect:** renumbers the program from the old start line, and rewrites line
  references in `GOTO`, `GOSUB`, `THEN`, `ELSE`, `ON … GOTO`, `ON … GOSUB` and
  `ERL`.
- **Missing target:** a referenced line that does not exist produces the
  message `Undefined line xxxx in yyyy`.
- **Limit:** a resulting line number above 65529 raises
  `Illegal function call`.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RENUM` entry, printed
  p. 203; limit note p. 204.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Renumbering preserves the order and changes all line references.
- The increment applies to each successive line.
- A dangling reference reports `Undefined line …`.
- UNVERIFIED: `RENUM` with a program that already has gaps.
