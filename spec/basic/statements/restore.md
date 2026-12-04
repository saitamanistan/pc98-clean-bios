# RESTORE

## Contract

- **Forms:** `RESTORE` and `RESTORE <line>`.
- **Effect:** sets the position from which the next `READ` takes data — the
  first `DATA` line of the program, or the `DATA` line at the given line
  number.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RESTORE` entry, printed
  p. 204.
- **ROM applicability:** manual contract; ROM measurement pending.

## In-tree implementation boundary

- No-argument RESTORE and a line reference naming a DATA line are in scope.
- RESTORE to a line without DATA remains UNVERIFIED and is not implemented by
  inference.

## Tests

- `RESTORE` followed by `READ` returns the first datum again.
- `RESTORE <line>` makes the next `READ` start from the `DATA` line at that
  line number.
- UNVERIFIED: `RESTORE` to a line that carries no `DATA` statement.
