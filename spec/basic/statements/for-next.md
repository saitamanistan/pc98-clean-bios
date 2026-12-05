# FOR … TO … STEP … NEXT

## Contract

- **Forms:** `FOR <var>=<initial> TO <final> [STEP <increment>]` … `NEXT
  [<var>[,<var>…]]`.
- **Loop variable:** must be an integer- or single-precision variable; other
  types are not covered by the manual (UNVERIFIED).
- **Default step:** when `STEP` is omitted the increment is 1.
- **Body:** statements between `FOR` and `NEXT` repeat under the loop
  condition.
- **Skipping:** the body is skipped, and execution continues after `NEXT`,
  when
  - the step is positive and the initial value is greater than the final
    value, or
  - the step is negative and the initial value is less than the final value.
  In both cases the loop variable is still assigned the initial value.
- **Iteration:** the variable is advanced by the step at `NEXT` and the body
  repeats while the variable has not passed the final value; the final value
  itself is executed when it is reached exactly.
- **Nesting:** loops may be nested; each nested loop uses a different variable
  and each `FOR` is wholly inside the enclosing loop.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `FOR…TO…STEP～NEXT`
  entry, printed p. 110. The skipping rule is additionally MEASURED on
  the genuine ROM (genuine-diff rig capture, 2026-12-05, corpus
  `st01_for_next`: in `FOR K=1 TO 0` the body does not execute and the
  statements after `NEXT` run).
- **ROM applicability:** manual contract; the skipping rule is measured
  on the genuine ROM (see Evidence). The current in-tree build deviates
  — it executes a zero-trip body once — pinned by the deferred case
  `for_zero_trip_skips_body` in
  [`../../../basic/tests/cases/control-flow.toml`](../../../basic/tests/cases/control-flow.toml).

## Tests

- Ascending loop with step 1 executes initial … final inclusive; the variable
  holds the first value that fails the test afterwards.
- Descending loop with a negative step behaves symmetrically.
- Skipped loop: the body runs zero times and the variable equals the initial
  value afterwards. (The zero-trip expectation is pinned by the deferred
  case `for_zero_trip_skips_body`; the older active case
  `for_initial_outside_limit` pins the current build's body-once output
  for the same construct and is to be corrected when the deviation is
  fixed.)
- `NEXT` naming a variable continues that loop; `NEXT a,b` closes nested
  loops — pairing rules beyond nesting are UNVERIFIED.
- Nested loops with distinct variables iterate correctly.
- UNVERIFIED: assignment of a real value to an integer loop variable, and the
  effect of changing the loop variable inside the body.
