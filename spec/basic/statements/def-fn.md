# DEF FN

## Contract

- **Form:** `DEF FN<name>[(<parameter list>)] = <expression>`.
- **Effect:** defines a user function. Numeric, string and mixed functions are
  allowed.
- **Name:** a valid variable name; the function is called as `FN<name>(...)`.
- **Parameters:** the names used in the expression; they exist only while the
  expression is evaluated, so the program may use the same names elsewhere.
  The type of each argument must match its parameter.
- **Free variables:** names in the expression that are not parameters take
  their current values at call time.
- **Placement:** `DEF FN` executes only inside a program, never in direct mode,
  and must run before the first call.
- **Spacing:** `DEF` and `FN` require at least one space between them; without
  it the text is a variable name.
- **Length:** the definition expression is limited to one line (255 bytes).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DEF FN` entry, printed
  pp. 92–93.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A definition with two parameters returns the expected value for several
  argument pairs.
- A free variable is read at call time: changing it between calls changes the
  result.
- Calling with a mismatched argument type reports a type error; the exact
  message is UNVERIFIED.
- UNVERIFIED: redefinition, recursion, and calling before the definition runs.
