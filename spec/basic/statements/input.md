# INPUT

## Contract

- **Form:** `INPUT [<prompt> {; | ,}] <variable>[, <variable>…]`.
- **Prompt:** the prompt text is displayed before reading. A following `;`
  adds `? ` to the display; a following `,` adds nothing.
- **Multiple variables:** values must be entered comma-separated in the same
  count and order, and each value must match its variable type.
- **Empty entry:** pressing return without data supplies 0 or the null string;
  with several variables the required number of commas is still entered.
- **Quoting:** a string value is quoted when it contains a comma or significant
  leading/trailing spaces; the quotes are not stored.
- **Type mismatch:** the message `?Redo from start` is displayed and input is
  requested again.
- **Interruption:** BREAK or `CTRL+C` aborts input; values already entered are
  discarded and no variable is assigned.
- **Interrupt interaction:** returning from an interrupt during `INPUT` resumes
  at the statement after `INPUT`; behaviour in this case is UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INPUT` entry, printed
  pp. 119–120.
- **ROM applicability:** manual contract; ROM measurement pending.

## In-tree implementation boundary

- Initial executable coverage is limited to one numeric scalar variable and
  signed decimal integer input. Multiple variables, prompt strings, string
  variables, empty entries, redo, and BREAK handling remain unimplemented or
  UNVERIFIED.

## Tests

- `;` after the prompt displays `? `; `,` does not.
- Comma-separated values fill several variables in order.
- Return with no data assigns 0 or the null string.
- A value of the wrong type re-prompts with `?Redo from start`.
- BREAK during input leaves the variables unchanged.
