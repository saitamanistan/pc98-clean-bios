# REM

## Contract

- **Form:** `REM [<comment text>]`.
- **Behaviour:** everything after `REM` to the end of the line is a comment; it
  has no effect on execution.
- **Placement:** may be used where a statement is allowed; it may also serve as
  a line label context for `GOTO`/`GOSUB` by line number.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `REM` entry, printed
  p. 202.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A line consisting only of `REM` executes without effect and control reaches
  the next line.
- Text in the comment does not change any variable.
- `GOTO` to a `REM` line continues with the following line.
