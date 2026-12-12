# SEGPTR

## Contract

- **Form:** `SEGPTR(<function>)`.
- **Result:** the segment base (physical address divided by 16) of a control
  area. In the interpreter:
  - 1 — start of the child-process area;
  - 2 — start of the machine-code program area;
  - 3 — start of the array data area;
  - 4 — end of the symbol-table/string area;
  - 5 — start of the symbol-table/string area.
- **Compiled programs:** the same numbers address different areas, and 4 and 5
  are errors (documented for the compiler only).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `SEGPTR` entry, printed
  pp. 215–216.
- **ROM applicability:** manual contract; ROM measurement pending. The ROM
  bank has no child process or disk buffers, so the area layout differs from
  the MS-DOS edition (UNVERIFIED).

## Tests

- `DEF SEG = SEGPTR(2)` followed by `PEEK(0)` reads the machine-code area.
- Values 1–5 return non-zero segment bases in the interpreter.
- UNVERIFIED: the ROM bank's area addresses.

## In-tree status

`SEGPTR` is not present in the in-tree function-token table or evaluator. The
manual's interpreter-area meanings are recorded above, but ROM BASIC segment
addresses have not been established; do not substitute the MS-DOS values.
