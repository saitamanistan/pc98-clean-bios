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
- **Observed second-argument effect (2026-12-17):** On the local genuine-ROM
  Unicorn stub, after `CLEAR ,&H1700`, `FRE(0)` was 13055 and `FRE(3)` was
  13312; after `CLEAR ,&H1800`, they were 15103 and 15360. In separate short
  listings, `&H1200` produced 2815 and 3072, `&H1400` produced 6911 and
  7168, and `&H2000` produced 31487 and 31744. `CLEAR ,&H1000` produced
  `Illegal function call` in that stub. These are observations for that boot
  and memory configuration, not a general formula; real DISK BASIC, other
  configurations, and allocation boundaries remain UNVERIFIED.

## Tests

- `clear_resets_numeric_variables_and_rng` checks that a numeric scalar is
  cleared and that the in-tree RND sequence returns to its initial state.
- `CLEAR <size>` and `CLEAR , <max_addr>` are accepted and clear variables.
- A user function defined before `CLEAR` is no longer callable; the error is
  UNVERIFIED.
- UNVERIFIED: string-variable clearing and user-function removal.

## In-tree support

`CLEAR` parses and evaluates up to four optional expressions but currently
does not use their values to configure memory areas. It zeros numeric variable
cells, resets `DEF SEG` and the in-tree RND state, and clears the string pool.
It leaves graphics state intact; whether the reference ROM changes graphics
state is UNVERIFIED. The argument meaning and limits must be established for
the reference configuration before implementing layout changes.
