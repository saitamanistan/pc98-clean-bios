# LET

## Contract

- **Form:** `[LET] <variable> = <expression>`.
- **Keyword:** `LET` is optional; the assignment works without it.
- **Left side:** must be a variable (not an expression).
- **Types:** the expression may be numeric or string; the variable and the
  expression must have the same type kind. Assigning between numeric types
  converts to the precision of the left-hand variable.
- **Integer conversion:** assignment to an integer variable rounds halfway
  values away from zero (`2.5` to `3`, `-2.5` to `-3`). This applies to scalar
  variables and integer array elements.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LET` entry, printed
  p. 134.
- **ROM applicability:** integer assignment conversion measured on the genuine
  ROM in NP2kai, VX configuration; other listed behavior is manual contract
  and remains to be measured.

## Tests

- Assignment with and without `LET` produces the same variable value.
- Integer scalar and integer array assignments convert `2.5` to `3` and
  `-2.5` to `-3`.
- Assigning a double-precision value to a single-precision variable rounds it
  to 6 significant digits.
- Assigning a string to a numeric variable reports a type mismatch.

The executable numeric-subset case `let_assignment` verifies the explicit
`LET` form. Precision conversion and string type-mismatch behavior remain
outside the current executable subset. Half-away-from-zero integer assignment
conversion is measured but is not implemented in the current runtime.
