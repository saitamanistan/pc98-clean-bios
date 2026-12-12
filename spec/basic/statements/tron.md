# TRON / TROFF

## Contract

- **Forms:** `TRON` and `TROFF`.
- **Effect:** after `TRON`, the line number of each executing line is displayed
  on the text screen in brackets (`〔…〕`) while the program runs.
- **Cancelling:** `TROFF` ends the trace. `LOAD` and `NEW` also clear the
  TRON state.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `TRON/TROFF` entry,
  printed p. 229.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- With `TRON`, the brackets appear for each executed line in order.
- `TROFF` stops the display without stopping the program.
- `NEW` clears TRON.
- UNVERIFIED: whether the trace output interleaves with program output on the
  same line.
