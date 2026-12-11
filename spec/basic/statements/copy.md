# COPY

## Contract

- **Form:** `COPY [<function>]`.
- **Effect:** prints a hard copy of the screen. Two sets of functions exist,
  selected by memory-switch SW6 bit 24.
- **SW6-24 off:** 1 text only; 2 graphics only (colours inverted); 3 text and
  graphics combined (colours inverted); 4 graphics only, not inverted (colour
  output); 5 text and graphics combined, not inverted (colour output). Default
  is 3; functions 4 and 5 apply to colour output only.
- **SW6-24 on:** 1 text only; 2 graphics only; 3 combined with text printed in
  the printer's own font; 4 graphics only, valid in 640×200 mode; 5 combined
  and vertically reduced. Default is 3.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `COPY` entry, printed
  pp. 88–89.
- **ROM applicability:** manual contract; ROM measurement pending; printer
  availability in ROM mode is UNVERIFIED.

## Tests

- With no argument the function defaults to 3.
- Function 1 outputs only text and 2 only graphics.
- UNVERIFIED: exact output for each function on a given printer and switch
  setting.
