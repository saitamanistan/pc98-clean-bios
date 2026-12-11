# ON … GOSUB / ON … GOTO

## Contract

- **Forms:** `ON <expression> GOSUB <line>[, <line>…]` and
  `ON <expression> GOTO <line>[, <line>…]`.
- **Selection:** the value chooses the n-th line in the list.
- **Out of list:** 0 or a value greater than the number of lines continues at
  the next statement without an error.
- **Negative value:** raises `Illegal function call`.
- **GOSUB form:** each target is the start of a subroutine ending in `RETURN`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `ON…GOSUB/ON…GOTO`
  entry, printed p. 159.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Values 1..n branch to the corresponding target.
- Value 0 and a value beyond the list fall through to the next line.
- A negative value reports `Illegal function call`.
- The GOSUB form returns to the statement after the `ON` statement.
