# Numeric and string expressions

## Contract from the reference manual

Arithmetic expressions accept numeric constants, variables, functions, and
numeric operators. String constants and variables are not valid arithmetic
operands. Parentheses may group and reorder calculations.

### Precedence (chapter 1, §10.6; printed p. 19)

Operations are evaluated in this order, highest first:

| Rank | Operation |
| --- | --- |
| 1 | parentheses |
| 2 | functions |
| 3 | `^` exponentiation |
| 4 | unary `-` |
| 5 | `*`, `/` (multiplication, real division) |
| 6 | `\\` (integer division) |
| 7 | `MOD` (integer remainder) |
| 8 | `+`, `-` (addition, subtraction) |
| 9 | relational operators (`<`, `>`, `=` and the variants below) |
| 10 | `NOT` |
| 11 | `AND` |
| 12 | `OR` |
| 13 | `XOR` |
| 14 | `IMP` |
| 15 | `EQV` |

So a comparison binds tighter than the logical operators, and arithmetic binds
tighter than a comparison: `a + b > c AND d` is `((a+b) > c) AND d`.

### Integer division and remainder

`/` is real division. For `\\` and `MOD`, each real operand is rounded to an
integer before the integer operation. The quotient is an integer with its
fraction discarded; `MOD` returns the integer remainder. Manual examples:
`23.75\\5 = 4`, `13.3 MOD 4 = 1`, and `25.68 MOD 6.99 = 5`.

### String operations (chapter 1, §10.5; printed p. 18)

- `+` concatenates strings.
- A decimal fraction may omit the zero before the point. The reference
  ROM accepts `STEP .5` in the measured `ed02_for_while_flow` program.
- The relational operators compare strings character by character from the
  start, using the character codes; a shorter string that ends during the
  comparison is smaller, and blanks are significant.
- A true comparison yields −1 and a false one 0 (the manual shows true as −1).
- Accepted comparison spellings: `=`, `<`, `>`, `<>`, `><`, `<=`, `=<`, `>=`,
  `=>`.
- Numeric relations are values in expressions, not only conditions of `IF`.
- Logical operators convert operands to signed 16-bit two's-complement integers
  in the range −32768…32767, then operate independently on all 16 bits.
  A non-integer real operand is rounded to the nearest integer before the
  range check.
  `NOT` complements all 16 bits; `AND`, `OR`, and `XOR` are bitwise
  conjunction, disjunction, and exclusive disjunction; `EQV` complements
  `XOR`; `IMP` is `NOT left OR right`. An operand outside the range causes
  overflow. For comparison results (−1 or 0), combining them with logical
  operators therefore yields the expected compound-condition behavior.

### Functions

Elementary mathematical functions return single precision for an integer or
single-precision argument, and double precision for a double-precision
argument.

## MEASURED (genuine ROM, 2026-12-07)

- **Exponentiation `^` associativity** (corpus `st16_logic_bits`): `2^3^2`
  evaluates to `64` (`(2^3)^2`, left-associative). Pinned by the case
  `expr_power_left_associative` in
  [`../../basic/tests/cases/language.toml`](../../basic/tests/cases/language.toml).
- **Integer `\` and `MOD` with negative operands** (corpus `st16_logic_bits`):
  `-7 \ 2` evaluates to `-3` and `-7 MOD 3` evaluates to `-1` (truncation
  toward zero, dividend sign for `MOD`).

## UNVERIFIED

- Right-to-left order of the logical operators.
- Tie behavior for negative half values and precise overflow recovery.
- Exact ROM error codes and messages for division by zero and overflow, and
  the result value left behind.
- Whether the ROM BASIC includes the double-precision elementary functions
  (the manual marks them DISK mode only).

## Current implementation gap

The in-tree evaluator uses the compiler's 32-bit `float` and supports numeric
relations in expressions, 16-bit logical operators, real `/`, integer
division, remainder and integer powers. Logical operands and the operands of
`\\` and `MOD` are rounded to integers; negative half-value tie behavior for
logical operations and negative operands for `\\`/`MOD` remain UNVERIFIED.
MBF literals are decoded for input, but arithmetic is not performed in MBF and
double values are reduced to single precision. Exact ROM-compatible rounding,
overflow recovery, type-suffix behavior and equal-precedence associativity
remain UNVERIFIED. Comparisons between two string literals are implemented for
all documented relational spellings. The measured string corpus also covers
concatenation and comparisons with a string variable on the left.

## Tests

- Each precedence rank is checked with a pair of expressions that differ only
  in the operator order, for example `2+3*4` versus `(2+3)*4`.
- Relation operators return −1 or 0 in ordinary expressions and bind more
  tightly than `NOT`, `AND`, `OR`, `XOR`, `IMP`, and `EQV`.
- Logical operators use 16-bit bitwise behavior and the precedence order in
  the manual. Negative half-value ties and overflow recovery remain
  unverified.
- `string_relations` checks all documented relational spellings, character-code
  ordering, shorter-string ordering, and significant trailing blanks for
  literal operands. `if_string_comparison` covers variable-led comparisons,
  and `expr_string_concat_plus` covers concatenation.
- `\\` and `MOD` follow the rounding rule for the manual's examples.
- Integer-division and `MOD` precedence is checked against multiplication and
  addition using the documented precedence table.

## Evidence

NEC *N88-BASIC(86) Reference Manual*: §10.2–§10.6, printed pp. 21–25.
Relation results and string comparison are in §10.2 and §10.5; logical
16-bit conversion and bit operations are in §10.3; precedence is in §10.6.

## Implementation records (reverse audit, 2026-12-06)

- **`^` associativity, as implemented.** This sheet records
  associativity of `^` as UNVERIFIED. The implementation makes
  two different choices: the single-precision path is
  left-associative and the exponent cannot itself be a power
  (`power()` takes `factor()` as the exponent,
  `basic/src/core.c:1229-1233`), while the double path recurses
  and is right-associative (`gfx_ext.c:624-641`). Recorded as
  code-derived; the genuine behaviour remains UNVERIFIED and the
  two in-tree paths disagree with each other.

## Divergence note (reverse audit, 2026-12-06) — stale gap statement

The "Current implementation gap" above states that arithmetic is
not performed in MBF and double values are reduced to single
precision. At main `d54ca4b` the implementation evaluates double
literals at double precision and retains double in `#` scalars
(`gfx_ext.c:514-551, 711-753`), and `numeric-model.md`'s "ROM
implementation status" says the opposite of the gap statement.
This is a SPEC-internal divergence (a stale sheet), recorded so
it is visible; the gap statement has not been rewritten.
