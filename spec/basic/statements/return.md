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
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Return resumes exactly after the calling `GOSUB`; a statement between the
  call and the next line must run in the documented order.
- An interrupt handler is written to end with `RETURN` (`spec/basic/statements/README.md`
  does not define interrupt entry rules here; see the `ON … GOSUB` sheets when
  added).
- `RETURN` executed at the top level reports "RETURN without GOSUB".
