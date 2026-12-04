# LET

## Contract

- **Form:** `[LET] <variable> = <expression>`.
- **Keyword:** `LET` is optional; the assignment works without it.
- **Left side:** must be a variable (not an expression).
- **Types:** the expression may be numeric or string; the variable and the
  expression must have the same type kind. Assigning between numeric types
  converts to the precision of the left-hand variable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LET` entry, printed
  p. 134.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Assignment with and without `LET` produces the same variable value.
- Assigning a double-precision value to a single-precision variable rounds it
  to 6 significant digits.
- Assigning a string to a numeric variable reports a type mismatch.
