# DATE$

## Contract

- **Form:** `DATE$` returns the current date as `yy/mm/dd`.
- **Assignment form:** `DATE$ = "yy/mm/dd"` sets the date.
- **Ranges:** year 00–99, month 01–12, day 01–31, separated by `/`.
- **Maintenance:** the date is kept by battery backup. On machines other than
  PC-9801UV21/VM21, the VX, UX and XL (normal mode) the year is not updated
  automatically, and February counts in 28-day units, so the date must be reset
  after 29 February in leap years.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DATE$` entry, printed
  p. 91.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Reading `DATE$` matches the date previously assigned.
- Assignment with an out-of-range field: UNVERIFIED error.
- The string is always ten characters in `yy/mm/dd` form.
