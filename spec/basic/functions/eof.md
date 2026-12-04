# EOF

## Contract

- **Form:** `EOF(<file number>)`.
- **Result:** -1 (true) when the file has reached its end, otherwise 0
  (false).
- **Requirement:** the file must be open for input.
- **RS-232C:** true when the input buffer is empty.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `EOF` entry, printed
  p. 104.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- A freshly opened input file returns 0 before data is read.
- After reading all data, `EOF` returns -1.
- UNVERIFIED: `EOF` on a file not opened for input.
