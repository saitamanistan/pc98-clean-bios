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
- **ROM applicability:** manual contract; ROM measurement pending. The ROM
  bank has no child process and no DISK buffers, so those parameters do not
  apply to it (UNVERIFIED how the ROM accepts them).

## Tests

- Variables of every type read back 0 or the null string after `CLEAR`.
- A user function defined before `CLEAR` is no longer callable; the error is
  UNVERIFIED.
- Two runs produce the same `RND` sequence when `CLEAR` precedes them.
- UNVERIFIED: acceptance and effect of size arguments on the ROM bank.
