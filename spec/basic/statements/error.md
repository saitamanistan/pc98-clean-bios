# ERROR

## Contract

- **Form:** `ERROR <numeric expression>`. The reference rounds the
  measured values `-0.4`, `255.4` and `1.5` to 0, 255 and 2 respectively.
- **Defined code:** displays the corresponding error message and stops the
  program.
- **Undefined code:** the measured undefined codes print
  `Unprintable error` when trapping is disabled.
- **State:** in both cases `ERL` receives the current line and `ERR` the code,
  so an `ON ERROR GOTO` handler can process the condition.
- **Use:** simulates an error or raises a user-defined code for the handler.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ERROR` entry, printed
  p. 106.
- **ROM observations:** codes 0 and 255 both entered the handler with
  their original code. Without a handler both printed `Unprintable error`.
  Values -1 and 256 printed `Illegal function call`.

## Tests

- `ERROR` with a defined code under a handler sets `ERR` to that code and
  `ERL` to the line.
- Without a handler, a defined code prints the message and stops.
- A handler receives code zero rather than treating it as a successful
  statement. Measured undefined codes include 0, 21 and 255.
