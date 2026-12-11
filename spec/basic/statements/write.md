# WRITE

## Contract

- **Form:** `WRITE <expression>[<separator> <expression>…]`.
- **Effect:** displays the values on the screen with printer-free formatting:
  unnecessary blanks are removed, values are always separated by a comma, and
  strings are enclosed in double quotation marks.
- **Separators:** a comma or a semicolon between expressions has the same
  effect, unlike `PRINT`.
- **End of line:** a newline follows the values.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `WRITE` entry, printed
  p. 244.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Two values appear separated by a comma.
- A string value appears in double quotes.
- `WRITE` always ends the line, even with a trailing semicolon.
