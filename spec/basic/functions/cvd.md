# CVD

## Contract

- **Form:** `CVD(eight-character-string)`.
- **Result:** Converts an eight-byte string representation created by `MKD$` back to a double-precision real value. This is a binary representation conversion, not decimal text parsing.
- **Errors:** The entry does not specify behavior for strings of other lengths; that behavior is UNVERIFIED.
- **Mode:** Not marked DISK-only in the function entry. The manual separately states that double-precision elementary functions are DISK-only; it does not make that statement about this conversion function. Target ROM availability and representation details require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, CVI/CVS/CVD entry, printed p. 58. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test the `MKD$`/`CVD` round trip, representative values, and invalid input lengths; double-precision arithmetic availability remains a separate question.
