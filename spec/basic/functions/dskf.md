# DSKF

## Contract

- **Mode:** DISK mode only.
- **Form:** `DSKF(drive-number[, kind])`.
- **Result:** Returns disk information for the specified drive. `kind` omitted returns free capacity in clusters. Kinds 0–10 select disk geometry/metadata: maximum track, sectors per track, surface count minus one, cluster/track relationship, volume cluster count, directory track, sectors per cluster, FAT start/end sectors, FAT count, and disk-attribute sector.
- **Drive variation:** Kind 3 has a different interpretation for floppy versus fixed disk, as specified by the manual. Drive-specific numeric ranges and values depend on the disk.
- **Errors:** Invalid drive/type behavior is not established in this function entry.
- **ROM status:** Not available according to the manual's DISK-only marker.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, DSKF entry, printed p. 67. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. DISK-mode tests require representative floppy and fixed-disk geometries; exact drive errors remain unspecified here.
