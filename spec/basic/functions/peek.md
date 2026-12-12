# PEEK

## Contract

- **Signature/result:** `PEEK(address)` reads and returns one byte (8 bits) from memory (Reference Manual, printed p.120).
- **Address:** A two-byte relative address in `0..65535`, measured from the segment base most recently declared by `DEF SEG`.
- **Errors/safety:** The entry does not specify invalid-address behavior. It directs users to the memory map; accesses outside safe memory are not characterized.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.120.

## Tests

- With `DEF SEG = &H1000`, an injected readable byte at linear address
  `10100h` is returned by `PEEK(&H100)` in the CPU harness.
- Only test mapped, known-readable addresses in a reference setup; exact ROM
  memory map remains separate evidence.
