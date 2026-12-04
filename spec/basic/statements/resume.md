# RESUME

## Contract

- **Forms:** `RESUME [0]`, `RESUME NEXT`, `RESUME <line>`.
- **`RESUME` / `RESUME 0`:** resumes at the statement that caused the error.
- **`RESUME NEXT`:** resumes at the statement after the one that caused the
  error.
- **`RESUME <line>`:** resumes at the given line.
- **Context:** used to leave an `ON ERROR GOTO` handler; the handler must not
  end with `RETURN`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RESUME` entry, printed
  p. 204.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After an error in a statement, `RESUME` re-executes that statement (the
  handler must remove the cause or the error repeats).
- `RESUME NEXT` moves past the failing statement.
- `RESUME <line>` continues at that line.
- UNVERIFIED: `RESUME` outside a handler.
