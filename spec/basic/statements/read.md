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
- **ROM applicability:** manual contract; ROM measurement pending.

## In-tree implementation boundary

- Executable coverage (2026-12-05): integer decimal and
  string DATA values assigned to numeric and string scalar
  variables, under the type rules above - a string datum
  into a numeric variable is an error, a numeric datum
  into a string variable yields the item's text as written
  in the DATA line. Floating-point DATA values are out of
  scope (see data.md); string array targets are out of
  scope. Exact runtime error output remains UNVERIFIED
  (the runtime reports errors in its ?SN style).

## Tests

- Values arrive in declaration order across multiple `DATA` lines.
- A numeric datum read into a string variable yields its textual form.
- Reading beyond the last datum reports `Out of DATA`.
- A string datum read into a numeric variable reports `Syntax error`.
