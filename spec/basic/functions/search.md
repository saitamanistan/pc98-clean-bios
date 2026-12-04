# SEARCH

## Contract

- **Form:** `SEARCH(<array>, <integer>[, <start>][, <step>])`.
- **Result:** the subscript of the first element equal to `<integer>`, or −1
  when no element matches.
- **Array:** integer, one-dimensional, and declared with `DIM` before the
  call.
- **Value:** must be an integer; a real value is converted to an integer first.
- **Start:** first subscript to examine; omitted means the first element.
- **Step:** interval between examined subscripts; default 1.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SEARCH` entry, printed
  p. 215.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A value present at subscript k returns k.
- A missing value returns −1.
- A start and step restrict the examined elements.
- UNVERIFIED: a real value that rounds to a present element.
