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
source text (genuine-diff rig verifier capture, 2026-12-05 and 2026-12-08):

- A leading zero before the decimal point is dropped: `0.5` lists
  as `.5`, and `1D-10` lists as `.0000000001#`.
- Zero float literals reprint with their type suffix: single zero
  (`0x1D` exponent 0) lists as `0!` and double zero (`0x1F` exponent 0)
  lists as `0#`.
- A non-exponent double literal (`0x1F`, including multi-digit integer
  literals and fractional doubles) reprints with the `#` suffix:
  `16777216` lists as `16777216#` and `123456789.5` lists as
  `123456789.5#`. Non-zero fixed single literals (`0x1D`) omit `!`
  (`1.5!` lists as `1.5`).
- Scientific notation uses uppercase `E` (single) / `D` (double) without
  a trailing `!` or `#` suffix (`1E10` lists as `1E+10`).
- A literal below the single-precision floor is flushed to zero at
  tokenize time: `3E-39` lists as `0!` (see also the underflow rule in
  [`../numeric-runtime.md`](../numeric-runtime.md)).

The cases `enc_float_single`, `enc_float_double`,
`enc_list_fraction_leading_zero`, `enc_list_large_int_as_double` and
`enc_list_underflow_literal_flush` in
[`../../../basic/tests/cases/tokenization.toml`](../../../basic/tests/cases/tokenization.toml)
pin these forms.

## Tests

- Each form lists the documented selection.
- Listing ends at BREAK and returns to command level.
- Numeric literals are reprinted in the canonical stored forms measured
  above.
- UNVERIFIED: exact spacing of the line number in the output.
