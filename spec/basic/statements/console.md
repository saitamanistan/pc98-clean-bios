# CONSOLE

## Contract

- **Form:** `CONSOLE [<scroll start>][, <scroll lines>][, <function-key display>][, <colour switch>][, <character mode>]`.
- **Scroll window:** rows from `<scroll start>`, `<scroll lines>` rows long,
  form the window that scrolling and `CLS` act on.
- **Function-key display:** 1 shows the function-key strings on the bottom
  row, 0 hides them; the interpreter shows them at start-up.
- **Colour switch:** 1 selects colour text, 0 monochrome; start-up is
  monochrome.
- **Character mode:** 1 selects graphic-character mode, 0 Japanese-character
  mode; start-up is Japanese mode. Japanese characters cannot be displayed or
  printed in graphic-character mode.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CONSOLE` entry, printed
  p. 87. The N88-日本語BASIC(86) Ver. 6.2 reference (NEC, 1991), quoted by a
  secondary source (see `../README.md` references), documents the same form
  with the first four parameters only and the same start-up defaults; the fifth
  parameter is specific to the edition in hand.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After setting a scroll window, lines printed past its last row scroll inside
  the window only.
- `CLS` clears the window and not the whole screen.
- Function-key parameter 0 removes the bottom row text, 1 restores it.
- Colour switch 0 and 1 change how `COLOR` function codes are interpreted.
- UNVERIFIED: the initial window on a ROM machine.
