# COS

## Contract

- **Form:** `COS(<numeric expression>)`.
- **Result:** cosine of the argument, which is in radians.
- **Precision:** double precision when the argument contains a double-precision
  real; single precision otherwise.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `COS` entry, printed
  p. 89.
- **ROM applicability:** `COS(1)` measured on the genuine ROM (Unicorn
  serial-output diff, 2026-12-07; corpus `ops_funcs`): `COS(1)` prints
  `.540302`, whereas the current in-tree build prints `.540269`.

## Tests

- `COS(0)` is 1.
- `COS(1)` is `.540302` in single precision (pinned by the deferred case
  `func_cos_one_precision` in
  [`../../../basic/tests/cases/functions/cos.toml`](../../../basic/tests/cases/functions/cos.toml)).
- `COS(π)` is −1 within the precision of the mode.
- A double-precision argument yields a double-precision result.
