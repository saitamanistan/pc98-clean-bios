# DATA

## Contract

- **Form:** `DATA <constant>[, <constant>…]`.
- **Contents:** string or numeric constants only; constant expressions are not
  allowed and numbers must be in decimal form.
- **Quoting:** a string constant is quoted when it contains a comma, a period
  with meaning, significant spaces, or Japanese characters.
- **Placement:** any number of `DATA` lines anywhere in the program; `READ`
  takes them in ascending line order.
- **Capacity:** up to 255 bytes per line.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DATA` entry, printed
  p. 91.
- **ROM applicability:** the reference ROM reads the decimal fractions
  `0.5` and `3.5` in the measured `mt09_poly` corpus. Follow-up probes
  read `-.5`, `+1.25`, and `2.` as numbers, read `1.25` unchanged into a
  string variable, and read exponent forms `1E3`, `-2.5E-2`, `1.5D+4`,
  and `1E-5` as `1000`, `-.025`, `15000`, and `.00001` numerically while
  preserving the raw item text on string `READ`.

## In-tree implementation boundary

- Decimal constants with an optional sign, decimal point, and `E`/`D`
  exponent, and string values (quoted or unquoted), are implemented:
  a quote byte inside an ESC K .. ESC H span is content, as
  in string literals. Double-precision `D` mantissas beyond
  single-precision range in `DATA` remain unverified.
  Relocated 2026-12-11: the scanner now lives in the
  bank-2 extension module (`basic/src/kanji_ext.c`, service
  1) behind the `F800:3000` gate. A fractional or exponent
  datum's value is still parsed by the resident VAL evaluator:
  the module flags it (`BasicDataRequest.val_pending`) and the
  gate completes the number on the way back.
- The source-order, READ sequencing, and RESTORE positioning rules above apply
  to this subset. Error output for exhausted DATA and invalid target types
  remains UNVERIFIED for the in-tree runtime.

## Tests

- `READ` receives the values in the order the `DATA` lines appear, regardless
  of where the lines sit in the program.
- Quoted strings keep commas and spaces.
- UNVERIFIED: an unquoted string that contains a comma.
