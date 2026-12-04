# ERROR

## Contract

- **Form:** `ERROR <integer 0–255>`.
- **Defined code:** displays the corresponding error message and stops the
  program.
- **Undefined code:** stops the program without a defined message (the manual
  does not say whether any message is printed; UNVERIFIED).
- **State:** in both cases `ERL` receives the current line and `ERR` the code,
  so an `ON ERROR GOTO` handler can process the condition.
- **Use:** simulates an error or raises a user-defined code for the handler.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ERROR` entry, printed
  p. 106.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- `ERROR` with a defined code under a handler sets `ERR` to that code and
  `ERL` to the line.
- Without a handler, a defined code prints the message and stops.
- UNVERIFIED: output for an undefined code and codes outside 0–255.
