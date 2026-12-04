# EOF

## Contract

- **Form:** `EOF(file-number)`.
- **Result:** Returns `-1` (true) when the specified input file has reached its end; otherwise returns `0` (false). The file must be open for input.
- **COM behavior:** For an RS-232C (`COM:`) file, an empty receive buffer makes `EOF` true.
- **Errors:** Invalid or non-input file behavior is not detailed in this entry.
- **Mode:** The function entry is not marked DISK-only; serial-file behavior is explicitly documented. Target ROM availability requires direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, EOF entry, printed p. 70. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Test before-end, end-of-file, wrong file mode, and empty COM receive-buffer cases.
