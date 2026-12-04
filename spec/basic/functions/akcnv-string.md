# AKCNV$

## Contract

- **Form:** `AKCNV$(string-expression)`.
- **Mode:** The manual marks this function DISK mode only.
- **Result:** Returns a string in which one-byte alphanumeric and kana characters are converted to their corresponding two-byte full-width characters. Two-byte Japanese characters in the input are left unchanged.
- **Errors:** Not specified in this entry; exact invalid-input and length behavior is UNVERIFIED.
- **ROM status:** Not available according to the manual's DISK-only marker. This is a manual statement, not a direct ROM measurement.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, AKCNV$ entry, printed p. 38. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. ROM execution is not applicable per the manual's DISK-only designation. DISK-mode compatibility and boundary/error behavior remain untested.
