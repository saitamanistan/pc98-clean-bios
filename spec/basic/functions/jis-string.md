# JIS$

## Contract

- **Signature/result:** `JIS$(string)` returns the first two bytes as a four-digit hexadecimal code string (Reference Manual, printed p.85).
- **Behavior:** If the first two bytes are a Japanese character, its preceding nonprinting KI code (`&H1B4B`) is returned; use `KMID$` to isolate the Japanese character before calling JIS$. If the first two bytes are one-byte characters, both character codes are returned as two hexadecimal byte values.
- **Errors:** A string of length two bytes or fewer causes `Illegal function call`.
- **Mode:** The entry is marked DISK mode. ROM support is not specified by this entry.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.85.

## Tests

Test DISK-mode strings with ASCII pairs and Japanese characters isolated from KI/KO codes.

## In-tree decision (2026-12-05)

Not implemented in ROM mode: the manual marks the
function DISK mode and no case pins ROM behaviour, so
availability is recorded as UNVERIFIED rather than
guessed. A call in-tree falls through to ?SN, as before.
