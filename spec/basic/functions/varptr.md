# VARPTR

## Contract

- **Signatures/result:** `VARPTR(variable[, kind])` returns the memory address of a variable or array data area; `VARPTR(#file-number[, kind])` returns the start address of that file's control block (Reference Manual, printed p.154).
- **Kind:** For variables, 0 or omitted returns a relative address; a nonzero integer returns the segment base. For a file, 0 or omitted returns the relative address; 1 returns the segment base.
- **File buffer:** The I/O buffer start address is stored in bytes 33–34 of the file control block.
- **Mode/errors:** The function entry gives no DISK-only marker. Invalid kinds and file numbers are unspecified; target-ROM address layout remains unverified.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed pp.154–155.

## Tests

Address values and memory layout must be measured in a controlled target environment.
