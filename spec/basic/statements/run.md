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
- A closing quotation mark may be omitted at the end of a line. On the
  genuine ROM, `RUN "ORG` reached `Illegal function call` in an environment
  without disk services rather than reporting a syntax error. Disk loading
  with this form remains unverified.
- A particular protected program on the local test disk is stored as BASIC
  records with each record byte rotated right by one bit, followed by an
  unrotated 1Ah end marker. Its resident file service returned those bytes
  after an experimental FCB state adjustment. Other file types and the
  general FCB contract remain UNVERIFIED.
- In-tree disk file names are converted before the resident call to the
  `INT C6h` 6+3 form: an optional `N:` drive prefix sets `0060:152Bh`,
  spaces are skipped, letters are uppercased, and base/extension characters
  are written space-padded to the nine bytes at `0060:152Ch..1534h`
  (for example `"DEMO .IPL"` becomes `"DEMO  IPL"`). The resident service
  does not receive the dot.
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
does not claim ROM compatibility. `RUN "file"` loads through the resident
`INT C6h` service for the observed plain (`80h`) and protected (`A0h`) BASIC
record files, with the 6+3 filename conversion above. ROM-specific
differential checks remain pending.
# Disk file records (observed)

The resident disk service identifies a BASIC file with type `80h` and returns
unrotated, length-prefixed BASIC line records. A separate protected file type
`A0h` returns bytes requiring the previously documented rotation. Record
termination, error cases and other file types remain subject to verification.
