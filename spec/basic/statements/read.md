# READ

## Contract

- **Form:** `READ <variable>[, <variable>…]`.
- **Effect:** assigns the next `DATA` values to the variables, one for one.
- **Type rules:** a string constant must go to a string variable; a numeric
  constant may go to either a string or a numeric variable.
- **Sequence:** a single `READ` may draw from several `DATA` lines, and several
  `READ` statements may draw from one line.
- **Exhaustion:** reading past the last datum raises `Out of DATA`; unused
  data at the end is ignored.
- **Type mismatch:** a data type that does not fit the variable raises
  `Syntax error` (not `Type mismatch`).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `READ` entry, printed
  p. 202.
- **ROM applicability:** reading decimal fractions into a numeric scalar
  is measured in the reference `mt09_poly` corpus.

## In-tree implementation boundary

- Implemented: integer and fractional decimal DATA values into
  numeric scalar variables, and string data into string
  scalar variables (a numeric datum read into a string
  variable yields the item's text as written; a string datum
  into a numeric variable is an error). The item scanner is
  the extension-bank service behind the F000:7700 gate
  (basic/src/gfx_ext.c); since 2026-12-11 the scanner
  itself lives in the bank-2 extension module
  (basic/src/kanji_ext.c) and the gate forwards through
  the bank pager. Exact runtime error output
  remains UNVERIFIED.

## Tests

- Values arrive in declaration order across multiple `DATA` lines.
- A numeric datum read into a string variable yields its textual form.
- Reading beyond the last datum reports `Out of DATA`.
- A string datum read into a numeric variable reports `Syntax error`.
