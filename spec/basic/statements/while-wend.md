# WHILE … WEND

## Contract

- **Form:** `WHILE <logical>` … `WEND`.
- **Iteration:** the statements between `WHILE` and `WEND` repeat while the
  condition is true (non-zero). When it becomes false (zero), control passes
  to the statement after `WEND`.
- **Zero-trip:** if the condition is false on first evaluation the body runs
  zero times.
- **Nesting:** `WHILE … WEND` nests like `FOR … NEXT`; each `WEND` matches the
  nearest preceding `WHILE`.
- **Implementation limit:** this interpreter supports at most 10 active
  `WHILE` loops. Deeper nesting is not covered by the reference measurement
  and remains UNVERIFIED.
- **Balance:** `WHILE` and `WEND` must be paired one-to-one and `WEND` may not
  be omitted.
- **Control transfer:** entering or leaving the loop with `GOTO` or a similar
  jump is not guaranteed — behaviour is UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `WHILE～WEND` entry,
  printed p. 240.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Condition re-evaluated before each iteration; a counter-driven loop performs
  the documented number of iterations.
- False at entry: zero iterations, and control lands after `WEND`.
- Nested loops terminate independently.
- A false outer condition skips over a nested `WHILE … WEND` block.
- `WHILE`, its body, and `WEND` may share a line when separated by colons.
- UNVERIFIED: behaviour of unmatched `WHILE`/`WEND` and of a jump into the body.
