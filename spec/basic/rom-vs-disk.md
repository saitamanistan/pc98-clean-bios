# ROM BASIC and DISK BASIC

N88-BASIC(86) exists in two modes (chapter 1, §1 of the reference; PDF page 17).
The product lineage is in [`product-family.md`](product-family.md).

## ROM mode

- Starts from the ROM built into the computer when the power is switched on
  without a system disk.
- Uses only the basic functions resident in that ROM.

## DISK mode

- Extends ROM mode with disk file input/output and with Japanese input through
  clause conversion.
- Is entered by setting the BASIC system disk in a floppy drive and resetting.

## Consequences for this specification

- The specification tree in this directory describes **ROM BASIC** (the ROM
  bank). Every contract here is meant to hold without a system disk.
- File operations — `OPEN`, `CLOSE`, `FIELD`, `GET`, `PUT`, `INPUT#`,
  `WRITE#`, program `LOAD`/`SAVE`/`MERGE`, `FILES`, `KILL`, `NAME`, and the
  directory commands — belong to DISK mode only. Their sheets are provided for
  DISK-mode reference and are not requirements of the ROM bank.
- Screen, keyboard and printer output are part of ROM mode; the exact printer
  surface of a ROM revision is UNVERIFIED.
- Installing a floppy drive does not add the file commands to ROM mode.

## The reference manual itself

The reference in hand is the MS-DOS edition. Beyond the ROM/DISK split it
records further differences of that edition, which do not apply to the ROM
bank as such: MS-DOS disk format instead of BASIC format, S-code/KO-code
handling, a different memory layout, no terminal mode, monitor mode, cassette
tape commands or light-pen commands, and added mouse, child-process and
decimal-arithmetic functions. The compiler differences it lists (no `AUTO`,
`CONT`, `DELETE`, `EDIT`, `LIST`, `LLIST`, `LOAD`, `MERGE`, `NEW`, `RENUM`,
`SAVE`; types fixed at compile time) also do not apply to the interpreter.

## Tests

- A ROM-mode program that uses only language statements runs without a system
  disk.
- Any file statement in ROM mode is expected to be rejected; the exact error
  is UNVERIFIED.
