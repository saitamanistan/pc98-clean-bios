# SAVE

## Contract

- **Form:** `SAVE <file descriptor>[, A][, P]`.
- **Effect:** writes the resident program to the given file (disk or RS-232C
  line); an existing file of the same name is overwritten.
- **Default:** binary form, as stored in memory.
- **`A` option:** ASCII form, the same image `LIST` shows; required by `MERGE`.
- **`P` option:** encrypted binary form that protects the program; `LIST` or
  `EDIT` of such a file raises `Illegal function call`, and the encryption
  cannot be undone.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SAVE` entry, printed
  pp. 209–210.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- A save followed by `LOAD` (binary) reproduces the program.
- An ASCII save can be merged.
- A `P`-saved file cannot be listed or edited.
