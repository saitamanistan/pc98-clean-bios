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
- **ROM observations:** after `ERROR 11:PRINT 42` on line 20,
  `RESUME NEXT` continues with `PRINT 42` on that same line.
  In a separate probe, the resumed statement saw `ERR=0` and
  `ERL=20`. `RESUME 30` transferred to line 30. `RESUME NEXT`
  outside a handler on line 10 printed `RESUME without error in 10`.
  In a probe with `N=N+1:A=5\X:PRINT N;A` on the failing line, the
  handler assigned `X=1`. Both `RESUME` and `RESUME 0` printed
  `1  5`: they retried the division without incrementing N again.

## Tests

- After an error in a statement, `RESUME` re-executes that statement (the
  handler must remove the cause or the error repeats).
- `RESUME NEXT` moves past the failing statement.
- `RESUME <line>` continues at that line.
