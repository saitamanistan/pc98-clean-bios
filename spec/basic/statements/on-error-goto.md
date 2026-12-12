# ON ERROR GOTO

## Contract

- **Form:** `ON ERROR GOTO <line>`; `ON ERROR GOTO 0` disables trapping.
- **Effect:** when enabled, any run-time error transfers control to the
  handler at the given line. `ERL` receives the failing line number and `ERR`
  the error code.
- **Return:** the handler ends with `RESUME`, not `RETURN`.
- **Disabling:** after `ON ERROR GOTO 0`, errors print their message and stop
  the program as usual. A program that has finished should disable trapping;
  otherwise later errors, including direct-mode ones while the program is in
  memory, still branch to the handler.
- **Handler stops trapping:** if the handler itself executes
  `ON ERROR GOTO 0`, the trapped error's message is printed and the program
  stops.
- **Errors inside the handler:** not trapped; the message is printed and
  execution stops.
- **Bad target:** a line number that does not exist raises
  `Undefined line number` when the statement runs.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ON ERROR GOTO` entry,
  printed p. 158.
- **ROM observations:** after `ERROR 11` on line 20, the handler sees
  `ERR=11` and `ERL=20`. Executing `ON ERROR GOTO 0` in that handler
  prints `Division by Zero in 20`. Executing `ERROR 13` on line 100
  in the handler prints `Type mismatch in 100`. Setting an undefined
  handler on line 10 prints `Undefined line number in 10`. An integer
  division by a zero variable on line 20 likewise enters the handler
  with `ERR=11` and `ERL=20`.
  With trapping enabled, real division by zero also enters the handler
  with code 11, an undefined GOTO enters with code 8, and NEXT without
  FOR enters with code 1. In a separate probe CLEAR disabled trapping.

## Tests

- A forced error (for example `ERROR 1`) enters the handler with `ERR` and
  `ERL` set.
- `RESUME NEXT` continues at the statement after the failing one.
- `ON ERROR GOTO 0` restores the default: message printed, program stopped.
- An error raised inside the handler terminates the program.
- `ON ERROR GOTO` to a missing line raises `Undefined line number`.
