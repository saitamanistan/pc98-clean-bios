# WAIT

## Contract

- **Form:** `WAIT <port>, <mask>[, <xor value>]`.
- **Effect:** reads the port repeatedly until `(value XOR <xor>) AND <mask>`
  is non-zero; `<xor>` defaults to 0.
- **Port:** 0–32767.
- **Hazard:** if the condition never becomes true the program loops forever
  and the machine has to be reset.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `WAIT` entry, printed
  p. 239.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- With a port whose value satisfies the mask immediately, execution continues
  at the next statement.
- UNVERIFIED: timing and behaviour on ports whose value changes.
