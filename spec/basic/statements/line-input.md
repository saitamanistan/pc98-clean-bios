# LINE INPUT

## Contract

- **Form:** `LINE INPUT [<prompt>;] <string variable>`.
- **Effect:** assigns one whole keyboard line, separators and commas included,
  to the string variable.
- **Length:** up to 255 bytes.
- **Prompt:** the prompt text is displayed before reading.
- **Interruption:** BREAK or `CTRL+C` aborts the input; the variable keeps its
  previous value and the entered text is discarded.
- **Ordering with `INPUT`:** `INPUT` splits the line at separators; `LINE INPUT`
  does not.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LINE INPUT` entry,
  printed p. 136.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A comma in the typed line is stored as part of the string.
- The result equals the typed text up to the return key.
- BREAK during input leaves the variable unchanged.
