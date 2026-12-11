# REM

## Contract

- **Form:** `REM [<comment text>]`; `'` may be used instead of `REM`.
- **Behaviour:** everything after `REM` to the end of the line is a comment; it
  has no effect on execution. A colon after the comment does not end it; any
  statement that follows is still part of the comment.
- **Placement:** may be used where a statement is allowed; it may also serve as
  a line label context for `GOTO`/`GOSUB` by line number.
- **`LIST`:** shows the comment text unchanged.
- **Compiler form:** `REM $FILE [<open files>][, <record size>]` declares file
  parameters to the compiler; the interpreter takes the same values from its
  start-up switches.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `REM` entry, printed
  p. 202.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A line consisting only of `REM` executes without effect and control reaches
  the next line.
- Text in the comment does not change any variable.
- `GOTO` to a `REM` line continues with the following line.
- A colon after the comment text does not resume execution.
