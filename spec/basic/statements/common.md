# COMMON

## Contract

- **Form:** `COMMON <variable>[, <variable>…]`.
- **Effect:** lists the variables that `CHAIN` passes to the next program; an
  array is written with `()` after its name.
- **Order:** `COMMON` must appear before the `CHAIN` statement that uses it.
- **Uniqueness:** a name may not be listed twice in the same program.
- **Capacity:** as many names as fit on one 255-byte line.
- **Compiler:** the chained program must also declare `COMMON`, with the same
  names in the same order.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `COMMON` entry, printed
  p. 85.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Variables listed in `COMMON` keep their values across `CHAIN`.
- Variables not listed are reset.
- An array listed with `()` is passed whole.
