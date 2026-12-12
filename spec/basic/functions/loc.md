# LOC

## Contract

- **Signature/result:** `LOC(file-number)` returns a file-type-dependent current position (Reference Manual, printed p.98).
- **Random disk file:** returns the record number of the last `GET`/`PUT`.
- **Sequential disk file:** returns the number of records read or written since opening.
- **Keyboard file:** returns the number of characters accepted by interrupt and currently buffered. **RS-232C file:** returns the number of received characters buffered by interrupt.
- **Errors:** Behavior for other file types and invalid file numbers is not stated here.
- **Mode:** No DISK-only marker appears in the entry; the file-specific results include DISK and device file contexts. Target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.98.

## Tests

Each file class requires direct measurement; do not combine their position units.
