# INKEY$

## Contract

- **Signature/result:** `INKEY$` takes no arguments and returns one character from the keyboard queue, or the empty string when no key is available (Reference Manual, printed p.81).
- **Behavior:** It does not echo the character and does not wait for input. When the keyboard buffer is nonempty it removes and returns its first character. CTRL+C and STOP cannot be read through this function.
- **Errors:** None documented for the no-argument form.
- **Mode:** No DISK-only marker appears in the entry; availability in the target ROM remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.81.

## Tests

ROM-specific keyboard queue and control-key behavior remains unverified.
