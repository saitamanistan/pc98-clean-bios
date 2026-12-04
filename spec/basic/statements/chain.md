# CHAIN

## Contract

- **Form (interpreter):** `CHAIN [MERGE] <file descriptor>[, <line>][, ALL][, DELETE <range>]`.
- **Effect:** transfers execution to a program on disk. Open files and the
  `OPTION BASE` setting are carried over to the loaded program.
- **Without `MERGE`:** the program in memory is erased, the disk program is
  loaded and execution starts at `<line>` (or its first line).
- **With `MERGE`:** the disk program is merged with the memory program first,
  then execution starts; the `DELETE` option removes a range before running.
- **`ALL`:** passes every variable to the new program (interpreter only).
- **Compiler:** the compiled form accepts the file descriptor only and passes
  variables through `COMMON`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CHAIN` entry, printed
  pp. 35–37.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.

## Tests

- Open files remain open across `CHAIN`.
- `ALL` makes variables visible in the chained program.
- `MERGE` keeps lines of the memory program that the disk program lacks.
- UNVERIFIED: the `DELETE` option's interaction with line numbers.
