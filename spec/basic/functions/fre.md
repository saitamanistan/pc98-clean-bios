# FRE

## Contract

- **Form:** `FRE(kind)`; the manual gives `FRE(0)` as an example.
- **Result:** Returns the number of unused bytes in BASIC memory. Kind 0 is free variable/string area; 1 is free program-text area; 2 is their combined size; 3 is unused array-data-segment area.
- **Side effect:** Kinds 0 and 2 perform string-space garbage collection before returning, which can take time.
- **Mode:** Not marked DISK-only. Memory sizes and target ROM behavior need direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, FRE entry, printed p. 75. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test all documented selectors, memory changes, and garbage-collection behavior against the target ROM.
