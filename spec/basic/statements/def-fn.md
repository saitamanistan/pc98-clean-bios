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
- **ROM observations:** the local reference interpreter accepted compact
  `FNSQ(X)` and `FNSUM(A,B)` syntax. A parameter named X shadows global X
  during evaluation, and global X survives the call. Free variable Y is read
  anew on each call. A later definition of the same function takes effect.
  Calling an undefined function or supplying a string to a numeric parameter
  produced `Undefined user function in 10` and `Type mismatch in 10`
  respectively in the measured line-10 probes.

## Tests

- A definition with two parameters returns the expected value for several
  argument pairs.
- A free variable is read at call time: changing it between calls changes the
  result.
- Regressions cover undefined functions, numeric argument type mismatch and
  redefinition.
- UNVERIFIED: recursion and the argument-count error.

The current BASIC implementation covers stored definitions with one to eight
single-precision numeric parameters and a numeric expression. The current
variable-name representation also limits function lookup to two characters.
String-valued functions and the remaining parameter forms are pending.
