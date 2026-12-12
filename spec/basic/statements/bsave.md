# BSAVE

## Contract

- **Form:** `BSAVE <file descriptor>, <start address>, <length>`.
- **Effect:** saves a contiguous memory range as a machine-code file.
- **Address:** relative to the segment base last set by `DEF SEG`; `<length>`
  is the number of bytes.
- **Target:** disk or RS-232C; the machine-code area base is obtained with
  `SEGPTR`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `BSAVE` entry, printed
  p. 34.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Bytes written with `POKE` are saved and reloaded unchanged.
- A length of n saves exactly n bytes.
- UNVERIFIED: saving to a device other than a disk image.
