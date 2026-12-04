# CHR$

## Contract

- **Form:** `CHR$(numeric-expression)`.
- **Result:** Returns the character with the specified character code.
- **Range/error:** The numeric value must be in the inclusive range 0 through 255. Values outside this range raise `Illegal function call`.
- **Mode:** The function entry is not marked DISK-only, so the manual lists it in the shared ROM/DISK language reference. The target ROM's exact code-page mapping and availability require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CHR$ entry, printed p. 44. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test codes 0 and 255, out-of-range values, and target-ROM character mapping before implementation.
