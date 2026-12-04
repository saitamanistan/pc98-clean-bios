# TIME$

## Contract

- **Form:** `TIME$` returns the current time as `hh:mm:ss` in 24-hour form.
- **Assignment form:** `TIME$ = "hh:mm:ss"` sets the time.
- **Ranges:** hour 00–23, minute 00–59, second 00–59, separated by `:`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `TIME$` entry, printed
  pp. 228–229.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Reading `TIME$` after assignment returns the assigned time.
- The string is always eight characters in `hh:mm:ss` form.
- UNVERIFIED: behaviour assigning an out-of-range field.
