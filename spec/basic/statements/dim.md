# DIM

## Contract

- **Form:** `DIM <array>(<max>[, <max>…])[, <array>(<max>…)…]`.
- **Effect:** declares the maximum subscripts of each array and allocates it.
- **Lower bound:** 0 by default; `OPTION BASE 1` makes it 1. The number of
  elements is the maximum plus one with base 0, and the maximum with base 1.
- **Initial values:** every element is set to 0 (numeric) or the null string
  (string) when `DIM` executes.
- **Dimensions:** one or more dimensions. Across all integer arrays, up to
  32,767 elements are available; a declaration exceeding the remaining
  capacity reports `Out of memory`. Measured on the genuine ROM in NP2kai,
  VX model, 640 KB conventional memory + 13,312 KB extended memory, `FILES`
  answer 3, with 641,372 bytes free at the startup banner. `DIM H%(255,127)`
  fails while `DIM H%(255,126)` (32,512 elements) succeeds, confirming that
  the ceiling is on total elements (about 64 KiB of element data), not one
  dimension.
- **Element limits per array:** integer 32767, single precision 16383, double
  precision 8191.
- **Undeclared arrays:** usable with a maximum subscript of 10 whether or not
  `OPTION BASE` was set.
- **Errors:** a subscript outside the active lower/upper bounds reports
  `Subscript out of range`; a duplicate array declaration reports
  `Duplicate Definition`. In a stored program, both messages include
  `in <line number>` and stop execution.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DIM` entry, printed
  pp. 95–96.
- **ROM applicability:** integer-array behavior measured on NP2kai, VX
  configuration.

## Tests

- A new array reads back 0 or the null string before any assignment.
- Declared maximum accepts that index and rejects one above it.
- `OPTION BASE 1` makes subscripts 1 through the declared maximum valid; an
  undeclared array accepts 1 through 10. Subscript 0 is rejected.
- Changing `OPTION BASE` after any array has been generated reports
  `Duplicate Definition`.
- An undeclared array accepts subscript 10 and rejects a larger one.
- A total of 32,767 integer elements is accepted; a request for more reports
  `Out of memory` under the measured memory configuration.
- In direct mode, range and duplicate-definition diagnostics have no line
  suffix. In a running program they include `in <line>` and halt execution.

## Current in-tree scope

- Implement integer arrays declared with the `%` suffix, with lower bound 0.
- Support up to 64 dimensions and multiple array declarations in one `DIM`
  statement. Undeclared integer arrays retain the documented default maximum
  subscript of 10.
- String arrays, real arrays, `OPTION BASE`, and `ERASE` are outside this
  implementation scope. Measurements also establish half-away-from-zero
  conversion for scalar and array integer assignments, exact range and
  duplicate-definition diagnostics, and a 32,767-element total limit. These
  measured behaviors are not yet implemented in-tree: `%` assignment
  conversion and diagnostic text remain gaps, and the current runtime has 24
  array descriptors with 3072 total element slots.

## Divergence notes (reverse audit, 2026-12-06)

The "Current in-tree scope" section above is stale on three
facts at main `d54ca4b`:

- It says "% assignment conversion ... remain[s a] gap"; the
  implementation performs it (`store_numeric` ->
  `rounded_integer_operand` -> `store_int_cell`,
  `basic/src/core.c:264-268`).
- It gives the runtime 3072 total element slots; the main bank
  has ARRAYCELLS 2816 (`core.c:30`). 3072 is only the extension
  bank's separate constant (`gfx_ext.c:12`).
- The error wording specified above (`Subscript out of range`,
  `Duplicate Definition`, with `in <line number>`) is not
  implemented as worded: subscript, rank and DIM errors set a
  bare `err = 1` (`core.c:399, 418-436`), which the REPL/run
  paths report as `?SN`/`?FC`.

Recorded as divergences; neither side has been changed.
