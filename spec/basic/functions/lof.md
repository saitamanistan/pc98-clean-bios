# LOF

## Contract

- **Signature/result:** `LOF(file-number)` returns a file-size or buffer-capacity value depending on file type (Reference Manual, printed p.99).
- **Disk file:** size is returned in sectors; for a random file this value corresponds to its maximum record number.
- **RS-232C file:** returns the remaining input-buffer capacity in bytes.
- **Errors:** Other file types and invalid file-number behavior are not specified in this entry.
- **Mode:** No DISK-only marker appears in the function entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.99.

## Tests

Disk and serial meanings must be tested independently on the applicable mode/hardware.
