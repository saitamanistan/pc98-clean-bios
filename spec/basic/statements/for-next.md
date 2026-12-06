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

## Implementation record (reverse audit, 2026-12-06)

- **Integer loop frame.** `st_for` converts limit/step via
  `decode_exact_float_long` and marks the frame integer only for
  `%` variables with in-range exact values
  (`basic/src/core.c:2385-2405`); `st_next` then steps the
  integer value directly and raises `ERR_OVERFLOW` when the step
  leaves +/-32768 (`core.c:2425-2437`). This sheet previously
  said nothing about a dual float/int loop implementation or
  the overflow-on-step path. Code-derived; the genuine behaviour
  for the overflow-on-step point is UNVERIFIED.

## Branch record (reverse audit, 2026-12-06) — basic/mismatch-fixes

The following behaviours exist only on branch
`basic/mismatch-fixes` (the zero-trip work is UNCOMMITTED
worktree state in `/tmp/pc98-clean-bios-mismatch-wt` at audit
time) and are recorded here so they are not lost; they are not
in main and not genuine measurements.

- **Zero-trip NEXT pairing is by nesting count only.** The skip
  scan increments on FOR (0x9e) and decrements/returns on NEXT
  (0xb7) without comparing variable names (`core.c:1794-1851`
  branch version). This sheet records pairing rules beyond
  nesting as UNVERIFIED; the branch code settles them as pure
  nesting.
- **A multi-variable NEXT is consumed whole as the skip
  target**, so a zero-tripped inner loop whose `NEXT I,J` also
  closes an outer loop skips that outer loop's NEXT action too
  (`core.c:1853-1879` branch version).
- **Zero-trip FOR with no matching NEXT fails silently**: the
  code sets an error flag and returns with no diagnostic text
  (`core.c:1907-1909` branch version). This sheet has no error
  entry for FOR-without-NEXT, and `language.md` covers only the
  converse (`NEXT` without FOR prints `?NF`).
