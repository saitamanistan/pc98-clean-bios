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
- **ROM applicability:** manual contract; ROM measurement pending.

## In-tree implementation boundary

- Integer decimal constants and string values (quoted, or
  unquoted text that is not a plain integer) are implemented
  (2026-12-05): the item scanner lives in the extension bank
  behind the F000:7700 gate (basic/src/gfx_ext.c, service 1);
  a quote byte inside an ESC K .. ESC H span is content, as
  in string literals. Floating-point DATA values remain out
  of scope.
- The source-order, READ sequencing, and RESTORE positioning rules above apply
  to this subset. Error output for exhausted DATA and invalid target types
  remains UNVERIFIED for the in-tree runtime.

## Tests

- `READ` receives the values in the order the `DATA` lines appear, regardless
  of where the lines sit in the program.
- Quoted strings keep commas and spaces.
- UNVERIFIED: an unquoted string that contains a comma.
