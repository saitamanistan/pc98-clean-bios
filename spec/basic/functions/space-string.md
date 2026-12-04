# SPACE$

## Contract

- **Form:** `SPACE$(<numeric expression>)`.
- **Result:** a string of that many space characters (code `&H20`).
- **Range:** the count must be 0–255.
- **Out of range:** the manual does not state the error; UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SPACE$` entry, printed
  p. 218.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- The returned string has exactly the requested length and consists of spaces.
- A count of zero returns the empty string.
- UNVERIFIED: a negative or over-255 count.
