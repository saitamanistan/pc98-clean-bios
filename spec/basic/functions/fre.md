# FRE

## Contract

- **Form:** `FRE(<function>)`.
- **Result (interpreter):**
  - 0 — unused space of the symbol-table/string area;
  - 1 — unused space of the program area;
  - 2 — sum of functions 0 and 1;
  - 3 — unused space of the array data area.
- **Other values:** an error is reported; the exact message is UNVERIFIED.
- **Compiler:** the same numbers mean different areas and some are errors; the
  compiler form does not apply to this tree.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `FRE` entry, printed
  p. 111.
- **ROM applicability:** local genuine-ROM Unicorn measurements after several
  `CLEAR` values are recorded in `statements/clear.md`. General behaviour
  across memory and DISK BASIC configurations remains UNVERIFIED.

## Tests

- `FRE(1)` decreases after entering program lines.
- `FRE(3)` decreases after `DIM` of a large array and returns after `ERASE`.
- `FRE(2)` equals `FRE(0) + FRE(1)`.
- UNVERIFIED: the exact error for an unsupported function number.
