# ATTR$

## Contract

- **Mode:** The manual marks `ATTR$` DISK mode only.
- **Forms:** `ATTR$(drive-number)`, `ATTR$(#file-number)`, or `ATTR$(file-descriptor)`.
- **Result:** Returns the current three-character attribute string for the specified drive or file. The documented flags are `R` (read-after-write comparison), `P` (write-protected), and `E` (saved with the `P` option); blank positions indicate unset attributes.
- **Errors:** Invalid drive, file number, or descriptor behavior is not specified by this entry and remains UNVERIFIED.
- **ROM status:** Not available according to the manual's DISK-only marker. This is a manual statement, not a direct ROM measurement.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, ATTR$ entry, printed p. 39. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. DISK-mode behavior and all invalid-argument cases remain untested.
