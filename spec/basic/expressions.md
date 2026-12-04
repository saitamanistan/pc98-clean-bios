# Numeric expressions and arithmetic

## Contract from the reference manual

Arithmetic expressions accept numeric constants, variables, functions, and
numeric operators. String constants and variables are not valid arithmetic
operands. Parentheses may group and reorder calculations.

Precedence, highest first:

1. Parentheses
2. Functions
3. `^` exponentiation
4. Unary `-`
5. `*`, `/`
6. `\\` integer quotient
7. `MOD` remainder
8. `+`, `-`

`/` is real division. For `\\` and `MOD`, each real operand is rounded to an
integer before the integer operation. The quotient is an integer with its
fraction discarded; `MOD` returns the integer remainder. Manual examples:
`23.75\\5 = 4`, `13.3 MOD 4 = 1`, and `25.68 MOD 6.99 = 5`.

Division by zero and numeric overflow are documented runtime errors. Exact ROM
error codes, messages, result values, and recovery behavior are UNVERIFIED.
Equal-precedence associativity, numeric promotion in mixed expressions, and
edge rounding (especially negative operands) are also UNVERIFIED for ROM.

## Current implementation gap

The in-tree evaluator now uses the compiler's 32-bit `float` for expressions
and supports real `/` and integer powers. MBF literals are decoded for input,
but arithmetic is not performed in MBF and double values are reduced to
single precision. Exact ROM-compatible rounding, overflow, type suffix
behavior, and equal-precedence associativity remain UNVERIFIED. The `^`
implementation handles integer powers and positive-base fractional powers;
negative-base fractional behavior is rejected, and only integer power cases
are currently tested.

## Evidence

NEC *N88-BASIC(86) Reference Manual*, §10.1 and §10.6, printed pp. 19 and 24:
[manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).
