# CLEAR

## Contract

- **Form (interpreter):** `CLEAR [<machine-code area>][, <user stack>][, <array data area>][, <child process area>]`,
  sizes in bytes.
- **Initialisation:** all numeric variables become 0, all string variables the
  null string; `DEF FN`, `DEF SEG`, `DEF USR` and `DEFINT`-family declarations
  are discarded. The `RND` sequence restarts.
- **Memory layout:** the arguments set the sizes of the machine-code area, the
  user stack (default 0.5 KB), the array data area and the child-process area.
  The system stack is fixed at 1 KB; the string area is at most 62 KB; the
  program area (with buffers and stacks) totals 64 KB.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CLEAR` entry, printed
  pp. 43–45; layout description pp. 44–45.
- **ROM applicability:** `CLEAR 1000` and `CLEAR , &H8000` are accepted and
  clear variables on the PC-9821 reference ROM (measured). The ROM bank
  has no child process and no DISK buffers, so those parameters do not
  apply to it.

## Tests

- `clear_resets_numeric_variables_and_rng` checks that a numeric scalar is
  cleared and that the in-tree RND sequence returns to its initial state.
- `CLEAR <size>` and `CLEAR , <max_addr>` are accepted and clear variables.
- A user function defined before `CLEAR` is no longer callable; the error is
  UNVERIFIED.
- UNVERIFIED: string-variable clearing and user-function removal.

## In-tree support

`CLEAR` (with optional size arguments `CLEAR [string_space][, [max_addr][, stack_size]]`)
zeros numeric variable cells, resets `DEF SEG` and the in-tree RND state, and
clears the string pool. It leaves graphics state intact; whether the reference
ROM changes graphics state is UNVERIFIED.
