# Clean-Room M26 DISK-BASIC Specification

`M26-BASIC` stands for **Misato standard basic** (created in Misato, Saitama, Japan).

## Scope
Standalone PC-98 2HD (1.25 MiB) Anex86 `.fdi` image providing a clean-room
resident `INT C6h` disk service for the Clean-Room BASIC ROM (`bios/basic/`).
It contains no genuine ROM bytes, copyright strings, or lockout bypass code.

## Disk Image Layout (`.fdi`)
- Header: 4096 bytes (`0x1000`), FDD type `0x90`, geometry `77 x 2 x 8 x 1024`.
- `C=0, H=0, R=1` (1024 B): Boot IPL (`ipl.asm`), loaded at `1FC0:0000`.
- `C=0, H=0, R=2..5` (up to 4096 B): Resident `INT C6h` handler (`resident.asm`), loaded at `1200:0000`.
- `C=0, H=1, R=1..8` (up to 8192 B): M26D extension module (`disk_ext.c` / `disk_ext_gate.asm`), loaded at `1400:0000`.
- `C=1, H=1, R=1..4` (up to 4096 B): Extension module (`ext1200.asm`), loaded at `1200:1000`.
- `C=35, H=0, R=1..2`: Directory sectors (16 entries x 16 bytes each).
  - `[0..5]`: Filename (6 bytes, uppercase, space-padded)
  - `[6..8]`: Extension (3 bytes, uppercase, space-padded)
  - `[9]`: Attribute (`0x80` = tokenized BASIC program)
  - `[10]`: Start cluster (1-based cylinder mapping in v0.1)
  - First byte `0x00` = deleted entry, `0xFF` = end of directory.
- `C=35, H=0, R=3`: Clean-Room 8-bit FAT (1 byte per cluster: `0xFF` = free, `0xFE` = reserved/system, `0xC1..0xCF` = EOF with used sector count).
- `C=n, H=0, R=1..4` (`n >= 1`): Up to 4 sectors (4096 B) of file data, EOF marked by `0x1A`.

## Resident/System Area Layout (segments `1000h`..`1600h`)
The layout follows the genuine specimen's registration tables
(measured; see `basic-handover-protocol.md`): `basic_cold_main()`
scans segments `1000h`, `1200h` and `1400h` for registration tables
at cold start, and the BASIC program segment is fixed at `1600h`.

- Segment `1000h`: the genuine table lists `INT B0h` (handler
  `000Ch`) and `INT B4h` (handler `0ACDh`). In-tree implements
  `INT B4h` only (modelled by the test harness); `INT B0h` is not
  implemented, and this disk image loads no module at `1000:0000`.
- Segment `1200h`: one registration table in the genuine form,
  listing `INT C6h` (the resident handler at `1200:0000`) and
  `INT C7h` (the extension module at `1200:1000`).
- Segment `1400h`: M26D module (`disk_ext`). The genuine specimen
  scans `1400h` but leaves it unused; the placement is
  project-original. Contract unchanged (signature `M26D` at `+00h`,
  far-call gate slots at `+04h`/`+08h`). The kanji string service
  slot formerly at `+0Ch` was removed on 2026-12-23; those bodies
  now sit behind the 1200h module's M26X gate slot 2.

## Resident Header (`1200:0000`)
The segment-1200 registration table, recognized by
`basic_cold_main()` `scan_segment(0x1200)`:
- `+00h` word: vector count (`0002h`)
- `+02h` word: reserved (`FFFFh`)
- `+04h` word: interrupt number (`00C6h`)
- `+06h` word: handler offset (`000Ch`)
- `+08h` word: interrupt number (`00C7h`)
- `+0Ah` word: handler offset (`10C2h`)

The genuine specimen's table carries the same entries in the same
order; its handler offsets are `006Eh` (C6h) and `0EB0h` (C7h). The
in-tree offsets follow the in-tree code layout instead.

## Extension Module (`1200:1000`)
`ext1200.asm`, loaded inside the segment-1200 window after the
resident. Its `INT C7h` registration is carried by the segment table
above (entries at `+08h`/`+0Ah`); the module image itself starts
with a local header so its far-call gate keeps fixed offsets from
the module load base:
- `+00h` word: vector count (`0001h`)
- `+02h` word: reserved (`0000h`)
- `+04h` word: interrupt number (`00C7h`)
- `+06h` word: handler offset (`00C2h`)
- `+08h` dword: far-call gate signature (`M26X`)
- `+0Ch` slot 0: identify (returns `AX=0100h` version, `DX=1200h`)
- `+10h` slot 1: reserved (returns `AX=FFFFh`)
- `+14h` slot 2: kanji string service (`BasicKanjiRequest`;
  the `JIS$`/`KNJ$`/`AKCNV$`/`KACNV$` bodies, `ext1200_kstr.c`;
  moved here from the 1400h module on 2026-12-23)
- `+18h`/`+5Ah`/`+6Ah`: the kanji string service's conversion
  tables (in the gate segment, read via far pointers)

`INT C7h` selector contract (entry `DI` = selector, status in `AH`,
`00h` = success): `00h` = identify (`AX=0100h`, `DX=1200h`); any other
selector returns `AH=02h`.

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
- `0060:2800h..37FFh`: 4096 B open-file buffer
- `0060:3800h..3806h`: open-file state variables

## `INT C6h` Selector Contract
Entry: `DS=ES=0060h`, `DI` = selector. Returns status in `AH` (`00h` = success).

| DI | Operation | Inputs | Outputs |
| --- | --- | --- | --- |
| `00h` | Open file | `BX`=FCB, `FCB+01h`=`49h` (`'I'`) or `4Fh` (`'O'`), `0060:152Ch`=name | `AX=0` or `AH=35h` (not found); sets `FCB+0Fh` attr |
| `01h` | Close file | `BX`=FCB | Flushes output buffer with `1Ah` EOF if write mode; `AX=0` or `AH=36h` |
| `03h` | Kill file | `0060:152Ch`=name | Marks entry `00h` and frees FAT cluster (`FFh`); `AX=0` or `AH=35h`/`36h` |
| `04h` | Drive check | `AL`=drive, `BX`=drv_tbl | `AX=0` |
| `05h` | Select drive | `AL`=drive (1 or 2) | Sets active drive (`90h`/`91h`); returns `BX=[0508h]+(AL-1)*14h`, `AX=0` |
| `06h` | Read byte | none | `AX=00XXh` byte, or `AX=371Ah` at EOF |
| `07h` | Write byte | `AL`=byte | `AX=0` or `AH=3Dh` (disk full) |
| `08h` | Rename file | `0060:152Ch`=old, `0060:154Ch`=new | `AX=0` or `AH=35h`/`36h` |
| `09h` | Free entries | none | `AX` = free directory entry count across `R=1..2` (`AH=00h`) |
| `0Ah` | List files | `0060:152Ch`=9B wildcard pattern (`?`=any) | Scans `R=1..2`, writes NUL-terminated formatted listing (5/line) to `0060:3D00h`; `AX=0` |
| `0Bh` | Read sector (DSKI$) | `AL`=drive, `CX`=cyl, `DX`=`(head<<8)\|sec` | Selects drive and copies 256 B sector to `0060:[0506h]`; `AX=0` |
| `0Ch` | Write block | `CX`=byte count, `0060:3D00h`=data | Appends `CX` bytes into open output file buffer (`0060:2800h`); `AX=0` or `AH=3Dh` |
| `0Dh` | Read block | `CX`=max byte count | Reads up to `CX` bytes (stopping at `1Ah` EOF) into `0060:3D00h`; returns count in `AX` |
| `0Eh` | Read sector | `AL`=drive, `CX`=cyl, `DX`=`(head<<8)\|sec` | Tries `N=3` (1024 B), falls back to `N=1` (256 B); copies 256 B to `0060:[0506h]` |
| `0Fh` | Write sector (DSKO$) | `AL`=drive, `CX`=cyl, `DX`=`(head<<8)\|sec` | Copies 256 B from `0060:[0506h]` and writes `N=3` sector via `INT 1Bh AH=55h` |
| `2Dh` | Start query | none | `AL=FFh`, `AH=00h` (normal prompt) |
| `2Eh` | Load hook | none | `AX=0` |

## Text Display, Color, Kanji & Box-Drawing Specification
To support rich text UIs such as `MENU.BAS` (cyan frame, Japanese Kanji labels, inverted highlight bar):
- **PC-98 TVRAM Text Attributes** (`COLOR fg`, first slot):
  - Bits `0..2` (`colour & 7`): GRB color → TVRAM attr bits `5..7` (`0`=black, `1`=blue, `2`=red, `3`=magenta, `4`=green, `5`=cyan, `6`=yellow, `7`=white).
  - Bit `3` (`colour & 8`): Blink → TVRAM attr bit `1` (`0x02`).
  - Bit `4` (`colour & 16`): Reverse video → TVRAM attr bit `2` (`0x04`). E.g. `COLOR 23` (`16+7`) produces `0xE5` (black text on white bar).
  - Bit `0` (`0x01`, ST) is always set (non-secret / visible).
- **Kanji Shift Sequences**: `ESC K` (`1B 4B`) enters JIS X 0208 2-byte Kanji mode; `ESC H` (`1B 48`) returns to ANK mode.
  - Full-width Kanji writes left cell `(ten << 8) | (ku - 0x20)` and right cell `(ten << 8) | ((ku - 0x20) | 0x80)` so PC-98 GDC / NP21W / Unicorn render both halves.
  - Half-width keisen / box-drawing characters (`ku = 0x29..0x2B`) write a single cell.
- **Bell (`\a` / `0x07`)**: `BEEP` emits `\a` without writing a literal `0x07` glyph cell to TVRAM.
- **Sample `MENU.BAS`** (cluster 4): clean-room interactive utility menu using cyan box borders (`COLOR 5`), JIS Kanji titles (`ESC K`/`ESC H`), reverse highlight bar (`COLOR 23`), and cursor positioning (`LOCATE`).

## BASIC Statements & Functions
- `FILES ["[d:]pattern"]` (`0xA0`/`0xB3`) with `*` / `?` wildcard matching
- `DSKF(drive)` (`0xFF 0x1D`): returns free directory entry count via `INT C6h DI=09h`
- `DSKI$(drive,cyl,head,sec)` (`0xFF 0x41`): reads a 255-byte prefix of the logical sector via `INT C6h DI=0Eh`
- `LOAD "name"` (`0xB1`): tokenized (`0x80`), protected (`0xA0`), or ASCII (`0x00`)
- `MERGE "name"` (`0xB5`), `CHAIN "name"` (`0x8B`), `COMMON` (`0x8A`)
- `SAVE "name"[,A]` (`0xD3`): tokenized (`0x80`) or ASCII listing (`0x00` with `,A`)
- `KILL "name"` (`0xAA`)
- `NAME "old" AS "new"` (`0xB8`)
- `NEW` (`0xB9`), `DELETE [lo][-hi]` (`0x90`)
- `WRITE expr[,expr...]` (`0xE2`)
- `TRON` (`0xD7`), `TROFF` (`0xD8`), `BEEP` (`0x83`), `WAIT port,mask[,xor]` (`0xDF`)
- `RUN` (`0xC8`), `LIST` (`0xE3`)

## Known Limitations (v0.1)
- Single-cluster files (max 4096 B); multi-cluster FAT chain traversal is not yet implemented in `resident.asm` (the 8-bit FAT sector is initialized at `C=35, H=0, R=3` and updated on `SAVE`/`KILL`).
- Directory read/write/rename/kill/files/free all scan `C=35, H=0, R=1..2` (32 entries).
- Sequential/random data file I/O (`OPEN`/`CLOSE`/`PRINT#`/`INPUT#`/`FIELD`/`GET`/`PUT`/`WRITE#`) is not yet implemented.
