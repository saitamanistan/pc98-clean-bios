# VAL

## Contract

- **Signature/result:** `VAL(string)` converts a numeric textual representation to a numeric value (Reference Manual, printed p.154).
- **Accepted notation:** The string may represent an integer in octal, decimal, or hexadecimal, or a real number in decimal or exponent notation.
- **Prefix/termination:** If the first character is not `+`, `-`, `&`, or a digit, the result is 0. Characters after a character that is not part of the numeric representation are ignored. In hexadecimal notation A–F count as digits; in octal notation 8 and 9 are not digits.
- Spaces in the string are ignored.
- **Errors/precision:** Remaining malformed-prefix, overflow, and numeric precision details are not established by this entry excerpt.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.154.

## Tests

Test each numeric radix, leading invalid characters, termination, and overflow on the target ROM.
