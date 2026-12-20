# Clean-Room DISK-BASIC Specification

## Scope
Standalone PC-98 2HD (1.25 MiB) Anex86 `.fdi` image providing a clean-room
resident `INT C6h` disk service for the Clean-Room BASIC ROM (`bios/basic/`).
It contains no genuine ROM bytes, copyright strings, or lockout bypass code.

## Disk Image Layout (`.fdi`)
- Header: 4096 bytes (`0x1000`), FDD type `0x90`, geometry `77 x 2 x 8 x 1024`.
- `C=0, H=0, R=1` (1024 B): Boot IPL (`ipl.asm`), loaded at `1FC0:0000`.
- `C=0, H=0, R=2` (1024 B): Resident `INT C6h` handler (`resident.asm`), loaded at `1200:0000`.
- `C=35, H=0, R=1`: Directory sector (16 entries x 16 bytes each).
  - `[0..5]`: Filename (6 bytes, uppercase, space-padded)
  - `[6..8]`: Extension (3 bytes, uppercase, space-padded)
  - `[9]`: Attribute (`0x80` = tokenized BASIC program)
  - `[10]`: Start cluster (1-based cylinder mapping in v0.1)
  - First byte `0x00` = deleted entry, `0xFF` = end of directory.
- `C=n, H=0, R=1` (`n >= 1`): Single-cluster file data (max 1024 B in v0.1), EOF marked by `0x1A`.

## Resident Header (`1200:0000`)
Recognized by `basic_cold_main()` `scan_segment(0x1200)`:
- `+00h` word: vector count (`0001h`)
- `+02h` word: reserved (`FFFFh`)
- `+04h` word: interrupt number (`00C6h`)
- `+06h` word: handler offset (`0008h`)

## Work-Area Cells (`0060h` segment)
- `0060:0504h`: file count (default `02h`)
- `0060:0505h`: drive count (default `01h`)
- `0060:0506h`: 256 B directory/sector buffer offset (`1F04h`)
- `0060:0508h`: drive table offset (`1D60h`)
- `0060:050Ah`: FCB offset (`1E8Ch`)
- `0060:050Ch`: aux table offset (`1D74h`)
- `0060:050Eh`: media descriptor offset (`1D00h`)
- `0060:152Bh`: active drive (1-based)
- `0060:152Ch..1534h`: primary 9-byte filename (`6+3` uppercase)
- `0060:154Ch..1554h`: target 9-byte filename for `NAME` (`DI=08h`)
- `0060:2400h..27FFh`: 1024 B sector scratch buffer
- `0060:2800h..2BFFh`: 1024 B open-file buffer

## `INT C6h` Selector Contract
Entry: `DS=ES=0060h`, `DI` = selector. Returns status in `AH` (`00h` = success).

| DI | Operation | Inputs | Outputs |
| --- | --- | --- | --- |
| `00h` | Open file | `BX`=FCB, `FCB+01h`=`49h` (`'I'`) or `4Fh` (`'O'`), `0060:152Ch`=name | `AX=0` or `AH=35h` (not found); sets `FCB+0Fh` attr |
| `01h` | Close file | `BX`=FCB | Flushes output buffer with `1Ah` EOF if write mode; `AX=0` or `AH=36h` |
| `03h` | Kill file | `0060:152Ch`=name | Marks entry `00h`; `AX=0` or `AH=35h`/`36h` |
| `04h` | Drive check | `AL`=drive, `BX`=drv_tbl | `AX=0` |
| `05h` | Select drive | `AL`=drive (1 or 2) | Sets active drive (`90h`/`91h`); returns `BX=[0508h]+(AL-1)*14h`, `AX=0` |
| `06h` | Read byte | none | `AX=00XXh` byte, or `AX=371Ah` at EOF |
| `07h` | Write byte | `AL`=byte | `AX=0` or `AH=3Dh` (disk full) |
| `08h` | Rename file | `0060:152Ch`=old, `0060:154Ch`=new | `AX=0` or `AH=35h`/`36h` |
| `0Eh` | Read sector | `AL`=drive, `CX`=cyl, `DX`=`(head<<8)\|sec` | Tries `N=3` (1024 B), falls back to `N=1` (256 B); copies 256 B to `0060:[0506h]` |
| `2Dh` | Start query | none | `AL=FFh`, `AH=00h` (normal prompt) |
| `2Eh` | Load hook | none | `AX=0` |

## BASIC Statements
- `FILES ["drive:"]` (`0xA0`/`0xB3`)
- `LOAD "name"` (`0xB1`)
- `SAVE "name"` (`0xD3`)
- `KILL "name"` (`0xAA`)
- `NAME "old" AS "new"` (`0xB8`)
- `NEW` (`0xB9`)
- `RUN` (`0xC8`), `LIST` (`0xE3`)

## Known Limitations (v0.1)
- Single-cluster files (max 1024 B); FAT chain traversal is not yet implemented.
- Directory scan uses `C=35, H=0, R=1` for write/rename/kill.
- `SAVE` writes tokenized format (`0x80`); ASCII `SAVE "name",A` is not yet implemented.
- Sequential/random data file I/O (`OPEN`/`CLOSE`/`PRINT#`/`INPUT#`/`FIELD`/`GET`/`PUT`) is not yet implemented.
