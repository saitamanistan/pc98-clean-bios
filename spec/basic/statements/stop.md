# STOP

## Contract

- The genuine ROM accepts `ON STOP GOSUB <line>` and `STOP ON`,
  `STOP OFF`, and `STOP STOP`; with no STOP key event, execution
  continues to the next statement. A non-existent target reports
  `Undefined line number` at registration. Measured with local ROM.
- STOP-key trap delivery, OFF versus STOP behavior, and nested-event
  behavior remain UNVERIFIED against the genuine ROM.

- **Form:** `STOP` (no operands).
- **Behaviour:** suspends execution, displays `Break in <line>` where
  `<line>` is the line being executed, and returns to command level.
- **Files:** unlike `END`, `STOP` does **not** close open data files.
- **Resumption:** `CONT` resumes execution (see `cont.md`).
- **Compiled programs:** the manual describes a different message for compiled
  programs; ROM applicability of that text is UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `STOP` entry, printed
  pp. 224–225.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- The message names the line that executed `STOP`.
- Variables keep their values after `STOP` and can be read in direct mode.
- An open file remains open across `STOP`.
- `CONT` after `STOP` continues at the statement following `STOP`.
