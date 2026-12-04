# RUN

## Contract

- **Forms:** `RUN [<line>]` and `RUN <file descriptor>[,R]`.
- **Before starting:** `RUN` initialises all variables and closes every open
  data file.
- **Form 1:** starts at the given line, or at the lowest numbered line when the
  line is omitted.
- **Form 2:** loads the named program into memory and runs it. The `,R`
  option keeps files open during the load; the exact wording for `R` is
  UNVERIFIED.
- **On completion:** control returns to command level (compiled programs return
  to MS-DOS).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RUN` entry, printed
  p. 208.
- **ROM applicability:** manual contract; ROM measurement pending. Disk forms
  are DISK-mode features and must not be assumed for the ROM bank.

## Tests

- Variables defined before `RUN` are reset; a test reads them after the run to
  observe the reset.
- Open files are closed by `RUN`; a test confirms the file is no longer open.
- Starting at a line skips earlier statements.
- UNVERIFIED: `,R` behaviour and the exact handling of a missing file.
