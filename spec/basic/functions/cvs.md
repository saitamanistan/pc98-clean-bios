# CVS

## Contract

- **Form:** `CVS(four-character-string)`.
- **Result:** Converts a four-byte string representation created by `MKS$` back to a single-precision real value. This is a binary representation conversion, not decimal text parsing.
- **Errors:** The entry does not specify behavior for strings of other lengths; that behavior is UNVERIFIED.
- **Mode:** Not marked DISK-only in the function entry. Availability in the target ROM and representation details require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CVI/CVS/CVD entry, printed p. 58. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test the `MKS$`/`CVS` round trip, representative real values, and invalid input lengths.
