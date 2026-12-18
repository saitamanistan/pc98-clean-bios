# OUT

## Contract

- **Form:** `OUT <port>, <expression>`.
- **Effect:** writes one byte to the output port.
- **Port:** 0–32767.
- **Data:** 0–255.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `OUT` entry, printed
  p. 169. The access page effect was also verified using a disk program
  and a separate ROM regression.

## Tests

- The write completes and execution continues.
- Writing 1 or 0 to port A6h selects the CPU access page without
  changing the GDC display page (port A4h).
