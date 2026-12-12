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

- The in-tree slice accepts a string literal prompt and one numeric scalar
  variable, with signed decimal integer values, empty input as zero, and
  whole-line re-entry after a nonnumeric value. One string scalar target is
  also accepted as a raw response line; surrounding quotes are removed. Array
  targets and mixed/multiple string inputs remain outside this slice.
  BREAK/CTRL+C behavior is UNVERIFIED against the target ROM and input device.
- Input is limited to the existing 79-character line buffer. Behavior when a
  longer line is entered is UNVERIFIED.
- Values outside the signed 16-bit integer range have not been measured and
  remain UNVERIFIED.

## Tests

- `;` after the prompt displays `? `; `,` does not.
- Comma-separated values fill several variables in order.
- Return with no data assigns 0 or the null string.
- A value of the wrong type re-prompts with `?Redo from start`.
- BREAK during input leaves the variables unchanged.
- A string literal followed by `;` displays the prompt and `? `; a following
  `,` displays the prompt without `? `.
- Multiple numeric variables receive comma-separated values in order.
- Nonnumeric input displays `?Redo from start` and asks for the complete line
  again without assigning any variable from the rejected line.
- A string scalar receives a keyboard response line; a fully quoted response
  has its surrounding quotes removed.
