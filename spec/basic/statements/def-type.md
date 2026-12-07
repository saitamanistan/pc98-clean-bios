# DEFINT / DEFSNG / DEFDBL / DEFSTR

## Contract

- **Forms:** `DEFINT <letter range>[, <letter range>…]`, and the same for
  `DEFSNG`, `DEFDBL`, `DEFSTR`.
- **Effect:** a variable whose name starts with a listed letter takes the
  declared type: integer, single precision, double precision or string.
- **Letter range:** one letter, or two letters joined by `-` for a range.
- **Precedence:** a type suffix (`%`, `!`, `#`, `$`) on the name overrides the
  declaration.
- **Default:** a variable whose first letter is not declared and that carries no
  suffix is single precision.
- **Compiler note:** a compiled program fixes types at compile time and cannot
  change them at run time.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*,
  `DEFINT/DEFSNG/DEFDBL/DEFSTR` entry, printed p. 93.
- **ROM observations:** the st15 corpus confirms range declarations,
  double and string defaults, and explicit suffix precedence. A focused
  probe confirmed that `CLEAR` resets declared defaults and `DEFINT AA`
  reports a syntax error.

## Tests

- After `DEFINT A`, a variable starting with A holds integer values and a
  suffix on another variable still wins.
- A range declaration covers both endpoints and the letters between them.
- A variable starting with an undeclared letter is single precision.
- UNVERIFIED: whether a declaration made after a variable's first use changes
  that variable's type.
