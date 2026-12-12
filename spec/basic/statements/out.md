# OUT

## Contract

- **Form:** `OUT <port>, <expression>`.
- **Effect:** writes one byte to the output port.
- **Port:** 0–32767.
- **Data:** 0–255.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `OUT` entry, printed
  p. 169.
- **ROM applicability:** manual contract; ROM measurement pending; hardware
  effects depend on the machine and are not part of the minimal configuration.

## Tests

- The write completes and execution continues.
- UNVERIFIED: observable effect of a specific port; tests need a documented
  device.
