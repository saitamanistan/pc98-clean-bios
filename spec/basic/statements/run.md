# RUN

## Contract

- **Forms:** `RUN [<line>]` and `RUN <file descriptor>[,R]`.
- **Before starting:** `RUN` initialises all variables and closes every open
  data file.
- **Form 1:** starts at the given line, or at the lowest numbered line when the
  line is omitted.
- **Form 2:** loads the named program into memory and runs it.
  With the `,R` option, open data files are not closed before the loaded
  program starts.
- **On completion:** control returns to command level (compiled programs return
  to MS-DOS).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RUN` entry, printed
  p. 208.
- **ROM applicability:** manual contract; ROM measurement pending. Disk forms
  are DISK-mode features and are not assumed for the ROM bank.

## Tests

- Variables defined before `RUN` are reset; values read after the run reflect
  the reset.
- `repl_run_starts_at_existing_line` stores lines 10, 20 and 30, then checks
  that `RUN 20` skips line 10 and starts at line 20.
- `repl_run_starts_at_line_ten` checks `RUN 10` skips the earlier line 8.
- The in-tree ROM subset closes an open COM1 channel on no-argument `RUN`; a
  subsequent COM1 write is rejected. This does not establish all-file closing
  behavior or the `,R` exception.
- The subset returns `?SN` for a missing line; this behavior is covered by
  `repl_run_missing_line_reports_subset_error` but remains UNVERIFIED against
  the reference ROM.
- UNVERIFIED: the exact handling of a missing file.

## In-tree status

No-argument `RUN` and `RUN <line>` for an existing stored line are implemented.
Both clear numeric scalar variables, `DEF SEG`, and the in-tree RND state, and
close COM1 if it is open. A missing line reports the subset's `?SN`; that error
does not claim ROM compatibility. File-loading forms remain unimplemented.
ROM-specific differential checks remain pending.
