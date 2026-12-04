# VARPTR

## Contract

- **Forms:** `VARPTR(<variable>[, <function>])` and
  `VARPTR(#<file number>[, <function>])`.
- **Variable form:** the address where the variable's (or array's) data is
  stored. Function 0 gives the relative address, 1 the segment base; omitted
  means 0.
- **File form:** the start address of the file control block; the same 0/1
  choice applies. The buffer address is stored as a relative offset at
  `&H61` in the block, relative to `SEGPTR(7)`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `VARPTR` entry, printed
  p. 231.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Writing through `POKE` at the reported address changes the variable's value.
- Function 1 returns the segment base in which function 0's address lies.
- UNVERIFIED: the file-control-block layout on the ROM bank.
