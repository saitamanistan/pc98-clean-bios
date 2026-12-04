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
- The relational operators compare strings character by character from the
  start, using the character codes; a shorter string that ends during the
  comparison is smaller, and blanks are significant.
- A true comparison yields −1 and a false one 0 (the manual shows true as −1).
- Accepted comparison spellings: `=`, `<`, `>`, `<>`, `><`, `<=`, `=<`, `>=`,
  `=>`.

### Functions

Elementary mathematical functions return single precision for an integer or
single-precision argument, and double precision for a double-precision
argument.

## UNVERIFIED

- Associativity of equal-precedence operators, in particular `^` and the
  right-to-left order of the logical operators.
- Numeric promotion in mixed-type expressions beyond the function rule above.
- Rounding of negative operands in `\\` and `MOD`.
- Exact ROM error codes and messages for division by zero and overflow, and
  the result value left behind.
- Whether the ROM BASIC includes the double-precision elementary functions
  (the manual marks them DISK mode only).

## Current implementation gap

The in-tree evaluator uses the compiler's 32-bit `float` for expressions and
supports real `/` and integer powers. MBF literals are decoded for input, but
arithmetic is not performed in MBF and double values are reduced to single
precision. Exact ROM-compatible rounding, overflow, type-suffix behaviour and
equal-precedence associativity remain UNVERIFIED.

## Tests

- Each precedence rank is checked with a pair of expressions that differ only
  in the operator order, for example `2+3*4` versus `(2+3)*4`.
- A comparison combined with logical operators evaluates the comparison first.
- `NOT 1` is false and `NOT 0` is true under the −1/0 convention; the exact
  numeric result of the logical operators is UNVERIFIED.
- String comparison follows the character-code order and length rule.
- `\\` and `MOD` follow the rounding rule for the manual's examples.

## Evidence

NEC *N88-BASIC(86) Reference Manual*: §10.4–§10.6, printed pp. 18–19.
