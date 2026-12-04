# ASC

## Contract

- **Form:** `ASC(string-expression)`.
- **Result:** Returns the decimal character code of the first character in the string expression.
- **Errors and empty input:** The entry does not describe an empty-string case or an error result; these details remain UNVERIFIED.
- **Mode:** The function entry is not marked DISK-only, so the manual lists it as part of the shared ROM/DISK language reference. The target ROM's availability and character-code mapping still require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, ASC entry, printed p. 38. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Add first-character, empty-string, and character-set cases after recording reference-ROM results.
