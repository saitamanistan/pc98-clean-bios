# ABS

## Contract

- **Form:** `ABS(<numeric expression>)`
- **Result:** absolute value of the argument.
- **Result precision:** double precision if the argument expression contains a double-precision real; otherwise single precision.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, ABS entry, printed page 38 (OCR lines 3986–4003). The source gives `ABS(-2)` as an example and describes the precision rule.
- **ROM applicability:** Manual contract; direct measurement against the target ROM is pending.

## Tests

Harness case `single_math_functions` covers a negative argument. Positive/zero
and ROM-differential precision/error cases remain outstanding. Do not infer
overflow behavior from this entry.
