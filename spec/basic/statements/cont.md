# CONT

## Contract

- **Form:** `CONT` (no operands).
- **Behaviour:** resumes a program stopped by the BREAK key, `CTRL+C`, or a
  `STOP` statement, continuing after the statement that was interrupted.
- **State:** variable values and file state are preserved while stopped; direct
  commands may be used to inspect them before `CONT`.
- **Limitation:** if the program text is modified while stopped, `CONT` cannot
  continue. Some interruption points also cannot be resumed — the manual says
  the outcome depends on where execution stopped (UNVERIFIED which points).
- **Compiler:** unsupported for compiled programs.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CONT` entry, printed
  pp. 87–88.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `STOP` then `CONT` resumes at the following statement.
- Modifying a program line while stopped makes `CONT` fail; exact error
  UNVERIFIED.
- `CONT` with no stopped program: UNVERIFIED error.
