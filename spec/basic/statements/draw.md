# DRAW

## Contract

- **Form:** `DRAW <string expression>`.
- **Effect:** executes a sequence of graphic drawing subcommands in world
  coordinates.
- **Subcommand grammar:** `[<modifier>]<identifier>[<parameter1>][, <parameter2>…]`.
- **Modifiers:** `B` performs no drawing and only moves LP to the position the
  subcommand would reach; `N` moves LP to (0, 0) after the subcommand. `BN` or
  `NB` draws nothing and sets LP to (0, 0).
- **Identifiers:** one letter each. `A<parameter>` selects the coordinate
  system state 0–3.
- **Parameters:** a numeric constant (an optional `;` follows, and a `;` is
  required after hexadecimal constants) or `=<variable>;`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DRAW` entry, printed
  pp. 96–99.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A simple move subcommand sequence draws the expected polyline.
- `B` moves LP without drawing; `N` resets LP to (0, 0).
- A variable parameter written as `=<variable>;` takes the variable's value.
- UNVERIFIED: the complete identifier table (only `A` is transcribed above)
  and rotation/scale subcommands.
