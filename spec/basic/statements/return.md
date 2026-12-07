# RETURN

## Contract

- **Forms:** `RETURN` and `RETURN <line>`.
- **Behaviour:** ends the current subroutine or interrupt handler and resumes
  execution at the statement following the `GOSUB` (or the interrupted
  instruction for an interrupt handler).
- **Multiple returns:** a subroutine may contain more than one `RETURN`.
- **`RETURN <line>`:** resumes at the named line instead of the saved return
  point.
  - The target must be at the same stack level as the caller; with nested
    subroutines or a call made inside `FOR … NEXT`, an incorrect target
    consumes the stack abnormally and the program misbehaves.
  - The manual advises against using this form unless necessary.
- **Standalone use:** executing `RETURN` without a pending `GOSUB` stops with a
  "RETURN without GOSUB" error.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `RETURN` entry, printed
  p. 205.
- **ROM applicability:** standalone `RETURN` measured on the genuine ROM
  (Unicorn serial-output diff, 2026-12-07; corpus `st03_gosub`): prints
  `RETURN without GOSUB in <line>` (the current in-tree build prints the
  two-letter code `?RG`).

## Tests

- Return resumes exactly after the calling `GOSUB`; statements between the
  call and the following line run in the documented order.
- A subroutine called by an interrupt ends with `RETURN` and resumes the
  interrupted instruction.
- `RETURN` executed at the top level reports `RETURN without GOSUB in <line>`
  (pinned by the deferred case `return_without_gosub_message` in
  [`../../../basic/tests/cases/gosub-return.toml`](../../../basic/tests/cases/gosub-return.toml)).
