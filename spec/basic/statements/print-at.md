# PRINT@

## Contract

This statement sends data over the GP-IB (IEEE-488) interface. It is not a
cursor-positioning statement.

- **Forms:**
  - master: `PRINT@ [<listener>][, [<listener>]]; <data>[, <data>…][@]`
  - slave: `PRINT@; <data>[, <data>…][@]`
- **Master mode:** sets ATN true and sends the UNL command, the talk address
  and the listener address, then sets ATN false and sends the data as ASCII.
  With the listener omitted, no UNL/MTA is sent and the listeners must already
  be addressed.
- **Slave mode:** addresses cannot be sent, so they are omitted.
- **Separators:** several data items are separated by `,`; a delimiter follows
  the last item (see `CMDDELIM`).
- **EOI:** a trailing `@` sets EOI true with the last data byte.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PRINT@` entry, printed
  p. 194.
- **ROM applicability:** manual contract; ROM measurement pending. GP-IB
  hardware is not part of the minimal configuration.

## Tests

- In master mode the listener receives the data bytes as ASCII text with the
  separator and delimiter between items.
- A trailing `@` raises EOI with the last byte.
- Without a listener the transfer proceeds only after prior addressing.
- UNVERIFIED: byte-level timing and delimiter choice on the target ROM.
