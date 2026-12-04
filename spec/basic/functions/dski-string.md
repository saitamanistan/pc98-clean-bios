# DSKI$

## Contract

- **Mode:** DISK mode only.
- **Form:** `DSKI$(drive-number, head-number, track-number, sector-number)`.
- **Result and side effects:** Reads one sector directly, independently of ordinary file operations. The sector's 256 bytes are copied to the system buffer associated with file number `#0`; the function returns a string containing at most the first 255 bytes. The manual points to `FIELD #0` or `VARPTR` plus `PEEK` to access all 256 bytes.
- **Range/error:** Valid head, track, and sector ranges depend on the selected drive. The interpreter checks them and reports `Bad track/sector` for invalid values.
- **ROM status:** Not available according to the manual's DISK-only marker. This is a manual statement, not a direct ROM measurement.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, DSKI$ entry, printed p. 68. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. DISK-mode tests would need a controlled sector image and assertions for both the returned 255-byte string and the #0 system buffer.
