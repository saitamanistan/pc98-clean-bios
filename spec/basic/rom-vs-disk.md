# ROM BASIC and DISK BASIC

N88-BASIC(86) exists in two modes (chapter 1, §1 of the reference; PDF page 17).
The product lineage is in [`product-family.md`](product-family.md).

## ROM mode

- Starts from the ROM built into the computer when the power is switched on
  without a system disk.
- Uses only the basic functions resident in that ROM.

## DISK mode

- Extends ROM mode with disk file input/output and with Japanese input through
  clause conversion (see [japanese-input.md](japanese-input.md)).
- Is entered by setting the BASIC system disk in a floppy drive and resetting.

## Consequences for this specification

- The specification tree in this directory describes **ROM BASIC** (the ROM
  bank). Every contract here is meant to hold without a system disk.
- The manual's feature list marks these explicitly as DISK mode only
  (chapter 1, §2; PDF pp. 17–18): 16-colour display out of 4096 colours,
  palette-based colour, `CHAIN` program linking, floppy/hard-disk access,
  Japanese input by clause conversion, modem/NCU telephone control, and
  double-precision mathematical functions.
- The 16-colour marker is generation-dependent: the original PC-9801 graphics
  is 8-colour digital, and extended palette/16-colour display belongs to later
  generations (and to DISK mode there). This tree starts from the original
  PC-9801, so the ROM BASIC baseline is 8 colours; later generations enter as
  explicit deltas.
- Disk file operations — disk `OPEN`/`CLOSE`, `FIELD`, `GET`, `PUT`, disk
  `INPUT#`/`WRITE#`, program `LOAD`/`SAVE`/`MERGE`, `FILES`, `KILL`, `NAME`,
  and the directory commands — belong to DISK mode only and have no sheets in
  this tree.
- Device files are a separate question: a secondary source records that ROM
  BASIC cannot handle disk devices but can perform file input/output through
  the cassette interface and RS-232C. This tree defines a project subset for
  COM1 `INPUT#`, `INPUT$`, and `PRINT#`; genuine-ROM details remain tracked in
  [`statements/serial-input.md`](statements/serial-input.md) and
  [`statements/serial-output.md`](statements/serial-output.md).
- Screen, keyboard and printer output are part of ROM mode; the exact printer
  surface of a ROM revision is UNVERIFIED.
- Installing a floppy drive does not add the disk commands to ROM mode.
- Because the bundled DISK-BASIC calls back into ROM BASIC, the split between
  the two images is fixed by [`rom-boundary.md`](rom-boundary.md); code that
  both images need stays in ROM, disk-only code stays in the overlay.

## Features DISK mode adds

A secondary source (an N88-BASIC(86) column, see `../README.md` references)
lists the extensions DISK mode provides over ROM mode. It is consistent with
the manual where the two overlap (for example double-precision elementary
functions being DISK-only), and is recorded here as project reference, not as
measured ROM behaviour:

- control of disk devices;
- double-precision numeric functions (`SIN`, `COS`, `TAN`, …);
- Japanese string manipulation commands and functions;
- the `DRAW` command;
- extended graphics (intermediate colours);
- telephone control;
- monitor function;
- extended screen hard copy;
- use of the mouse driver.

ROM applicability of each item is decided per sheet; `DRAW` and the graphics
sheets in this tree are written for the ROM BASIC where the manual documents
them for both modes.

## The reference manual itself

The reference volume covers both modes: it explains the ROM/DISK split in
chapter 1 and then documents the language with the DISK-mode extensions
identified inside the entries (file operations, double-precision elementary
functions and so on). A sheet in this tree therefore takes an entry as
applying to the ROM BASIC unless the entry itself is a DISK-mode feature.

The edition in hand is the MS-DOS edition. Beyond the ROM/DISK split it
records further differences of that edition, which do not apply to the ROM
bank as such: MS-DOS disk format instead of BASIC format, S-code/KO-code
handling, a different memory layout, no terminal mode, monitor mode, cassette
tape commands or light-pen commands, and added mouse, child-process and
decimal-arithmetic functions. The compiler differences it lists (no `AUTO`,
`CONT`, `DELETE`, `EDIT`, `LIST`, `LLIST`, `LOAD`, `MERGE`, `NEW`, `RENUM`,
`SAVE`; types fixed at compile time) also do not apply to the interpreter.

A ROM-era reference (PC-9801UX BASIC reference manual) confirms the split: it
documents `MON` as a DISK-mode command, and marks 16-colour display and
double-precision numeric functions as DISK mode only.

## Tests

- A ROM-mode program that uses only language statements runs without a system
  disk.
- Any file statement in ROM mode is expected to be rejected; the exact error
  is UNVERIFIED.
