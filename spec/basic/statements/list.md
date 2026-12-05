# LIST

## Contract

- **Forms:** `LIST [<start>][-<end>]`, `LIST <start>`, `LIST -<end>`.
- **Effect:** displays the resident program on the screen.
  - `<start>-<end>` lists that range;
  - `<start>` lists from that line upward;
  - `-<end>` lists from the first line through `<end>`;
  - no argument lists the whole program.
- **Current line:** `.` selects the interpreter's current line — the last line
  shown by `LIST` or last changed.
- **Interruption:** BREAK or `CTRL+C` ends the listing.
- **Result:** control returns to command level.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LIST/LLIST` entry,
  printed pp. 138–139.
- **ROM applicability:** manual contract; literal canonicalisation is
  measured on the genuine ROM (next section).

## Literal canonicalisation (MEASURED)

LIST reprints numeric literals from their stored values, not from the
source text (genuine-diff rig verifier capture, 2026-12-05):

- A leading zero before the decimal point is dropped: `0.5` lists
  as `.5`.
- A multi-digit integer literal is stored as a double constant and
  reprints with the `#` suffix: `16777216` lists as `16777216#`.
- A literal below the single-precision floor is flushed to zero at
  tokenize time: `3E-39` lists as `0!` (see also the underflow rule in
  [`../numeric-runtime.md`](../numeric-runtime.md)).

The deferred cases `enc_list_fraction_leading_zero`,
`enc_list_large_int_as_double` and `enc_list_underflow_literal_flush`
in [`../../../basic/tests/cases/tokenization.toml`](../../../basic/tests/cases/tokenization.toml)
pin these forms; the current tokenizer lists the source forms unchanged.

## Tests

- Each form lists the documented selection.
- Listing ends at BREAK and returns to command level.
- Numeric literals are reprinted in the canonical stored forms measured
  above.
- UNVERIFIED: exact spacing of the line number in the output.
