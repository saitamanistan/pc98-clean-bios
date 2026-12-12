# LEN

## Contract

- **Signature/result:** `LEN(string)` returns the total byte length of the string (Reference Manual, printed p.93).
- **Counting:** Spaces and nonprinting characters, including control codes 0–31, count. One-byte and two-byte character data are both counted by bytes, not display character count.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Errors:** None documented for this form.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.93.

## Tests

Test bytes including spaces, controls, and two-byte character encodings after measuring target-ROM behavior.
