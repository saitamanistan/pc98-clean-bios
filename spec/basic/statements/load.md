# LOAD

## Contract

- **Form:** `LOAD <file descriptor>[, R]`.
- **Effect:** loads a program into memory from disk, an RS-232C line or the
  keyboard. All open files are closed and variable values are lost.
- **`R` option:** files stay open and the program starts running immediately
  after loading.
- **Extension:** for a file with the `.BAS` extension the extension may be
  omitted.
- **RS-232C source:** loading does not finish by itself; BREAK must end it.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LOAD` entry, printed
  p. 139.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- Loading a saved program replaces the resident one and clears variables.
- The program does not run unless `R` is given.
- UNVERIFIED: loading from the keyboard.
