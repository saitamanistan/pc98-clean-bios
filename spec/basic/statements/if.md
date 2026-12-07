# IF … THEN … ELSE / IF … GOTO … ELSE

## Contract

- **Forms:**
  - `IF <logical> THEN <statements> [ELSE <statements>]`
  - `IF <logical> GOTO <line> [ELSE <statements>]`
- **Condition:** true is any value other than zero; false is zero. A bare
  variable or constant may be used as the condition.
- **True branch:** the statements after `THEN` (or the `GOTO` target) run.
- **False branch:** the statements after `ELSE` run. With no `ELSE`, execution
  continues at the next line.
- **Nesting:** `ELSE` may be followed by another `IF`, nested as deep as fits
  on one program line; one line may not exceed 255 bytes.
- **Error:** a line longer than 255 bytes does not fit — the exact error is
  UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `IF…THEN～ELSE /
  IF…GOTO～ELSE` entry, printed p. 118.
- **ROM applicability:** string-comparison conditions (`IF B$="ABC" THEN ...`,
  `IF B$<"ABD" THEN ...`) measured on the genuine ROM (Unicorn serial-output
  diff, 2026-12-07; corpus `st04_if`): the genuine ROM evaluates string
  relations inside `IF` and executes the `THEN` branch; the current in-tree
  build stops/omits output on string-comparison `IF` conditions.

## Tests

- True condition runs the `THEN` part and skips `ELSE`; false condition does
  the reverse.
- Negative and fractional values count as true (any non-zero).
- Missing `ELSE` on a false condition falls through to the next line.
- `IF … GOTO` transfers to the target line; the remainder of the current line
  is not executed.
- Nested `IF` inside `THEN`/`ELSE` selects only one branch.
- String relational conditions (`=`, `<`) in `IF` select the expected branch
  (pinned by the deferred case `if_string_comparison` in
  [`../../../basic/tests/cases/control-flow.toml`](../../../basic/tests/cases/control-flow.toml)).
- UNVERIFIED: exact behaviour of a missing `THEN` token and of a line that
  exceeds 255 bytes.
