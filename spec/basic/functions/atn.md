# ATN

## Contract

- **Form:** `ATN(<numeric expression>)`
- **Result:** inverse tangent of the argument.
- **Units/range:** radians, from −π/2 through π/2.
- **Result precision:** double precision if the argument expression contains a double-precision real; otherwise single precision.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, ATN entry, printed page 39 (OCR lines 4052–4082).
- **ROM applicability:** Manual contract; direct measurement against the target ROM is pending.

## Tests

Harness case `single_math_function_edges` covers `ATN(1)`. Broader accuracy,
boundary, and ROM-differential cases remain outstanding.
