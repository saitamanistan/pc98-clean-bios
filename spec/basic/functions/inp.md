# INP

## Contract

- **Form:** `INP(<port>)`.
- **Result:** the 8-bit value read from the input port.
- **Port:** 0–32767.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INP` entry, printed
  p. 119.
- **ROM applicability:** manual contract; ROM measurement pending; port values
  are hardware-specific.

## Tests

- Reading a documented port returns a value in 0–255.
- UNVERIFIED: specific port values; tests need a device contract.
