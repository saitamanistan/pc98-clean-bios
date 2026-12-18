# BLOAD

## Contract

- A machine-code file on the local test disk has directory type `01h` and
  starts with little-endian words `1000h`, `7000h`. Their interpretation
  as load offset and length is a working hypothesis, not yet verified.

- **Form:** `BLOAD <file descriptor>[, <address>][, R]`.
- **Effect:** loads a binary machine-code file into memory.
- **Address:** relative to the segment base last set by `DEF SEG`; when
  omitted, loading starts at the start of that segment.
- **`R` option:** after loading, execution starts at the loaded start address,
  so the file must be an executable program. When an address is also given, the
  program must be relocatable.
- **Open files:** with `R`, already open data files keep their state.
- **Source:** disk or RS-232C; a load over RS-232C does not finish by itself
  and needs BREAK.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `BLOAD` entry, printed
  p. 33.
- **ROM applicability:** manual contract; ROM measurement pending; the load
  target may be a device file, whose ROM availability is UNVERIFIED.

## Tests

- A file saved with `BSAVE` loads back at the same address and the bytes match
  `PEEK`.
- `R` transfers control to the loaded start address.
- UNVERIFIED: loading from a device other than a disk image.
