# ROM/DISK boundary

The ROM BASIC and the bundled DISK-BASIC share one language. DISK-BASIC is
loaded from the system disk and calls back into the ROM BASIC, so code that
lives in ROM is available to both while the 32 KiB ROM bank is the scarce
resource. The boundary below therefore decides what must stay in ROM, what
belongs to the DISK overlay, and what both share.

## The boundary rule

The boundary is exactly the set of features that the manual marks DISK mode
only in chapter 1, §2 (PDF pp. 17–18):

1. 16-colour display out of 4096 colours;
2. palette-based colour;
3. `CHAIN` program linking;
4. floppy and hard-disk use (and therefore the disk file statements);
5. Japanese input (clause conversion / single-clause conversion);
6. modem and N-CU telephone control;
7. double-precision mathematical functions.

Everything else that the manual documents is ROM BASIC, drawn in the 8-colour
palette.

## Principles

1. **ROM holds the language core.** Tokenising, program storage, execution,
   expression evaluation, numeric formatting and the error table must run
   without a disk.
2. **ROM holds the console and graphics primitives** that the language
   statements need on screen: character output, cursor and scroll handling,
   keyboard reading, and the graphics primitives behind the drawing
   statements.
3. **DISK owns what it alone needs.** Disk device control, the disk file
   statements, the directory commands, kana-kanji conversion and its
   dictionaries, and the disk-only utility programs stay out of the ROM bank.
4. **Shared services are the contract.** A DISK overlay may call ROM routines;
   those entry points belong to the ROM contract even when the ROM itself has
   no statement that uses them.
5. **No feature is duplicated.** Implementing a DISK feature in ROM only to
   reuse it later is not allowed while the bank is full; the feature is either
   needed by a ROM statement or left to the overlay.

## Classification

| Area | Side | Basis |
| --- | --- | --- |
| Tokeniser, executor, expression evaluation, numeric model | ROM | language core |
| Program storage, `LIST`, `RUN`, `NEW`, `RENUM`, `DELETE`, `AUTO`, `CONT` | ROM | interpreter commands |
| `PRINT`, `INPUT`, `LINE INPUT`, `INPUT$`, `INKEY$`, `CLS`, `LOCATE`, `CONSOLE`, `COLOR`, `WIDTH`, `BEEP`, `KEY` | ROM | console statements |
| Error handling (`ON ERROR GOTO`, `ERROR`, `RESUME`, `ERL`, `ERR`) | ROM | language core |
| Graphics statements and their primitives (`SCREEN`, `LINE`, `PSET`, `PRESET`, `CIRCLE`, `PAINT`, `VIEW`, `WINDOW`, `POINT`, `GET@`, `PUT@`, `ROLL`) | ROM, with 8-colour limits | documented in both modes; the original PC-9801 is 8-colour digital, and 16-colour/palette display is DISK mode on later generations |
| `DRAW` | ROM | documented in the command reference; not in the §2 DISK-only list |
| Disk file statements (disk `OPEN`/`CLOSE`/`FIELD`/`GET`/`PUT`/`INPUT#`/`WRITE#`), `FILES`, `KILL`, `NAME`, `MKDIR`/`CHDIR`/`RMDIR`, `SET`/`ATTR$` | DISK | manual: DISK-mode extensions |
| COM1 device-file I/O (`OPEN`/`CLOSE`, `PRINT#`, `INPUT#`, `INPUT$`) | ROM | project subset: [`serial-input.md`](statements/serial-input.md), [`serial-output.md`](statements/serial-output.md) |
| Program file commands (`LOAD`/`SAVE`/`MERGE`/`CHAIN` to disk) | DISK | manual: DISK-mode extensions |
| Kana-kanji conversion, dictionaries, Japanese input | DISK | manual and secondary source |
| Double-precision elementary functions | DISK | chapter 1, §2 marker |
| Other device-file I/O over cassette, and full ROM-mode device-file compatibility | UNVERIFIED | serial subset is defined separately; remaining contracts need measurement |

GP-IB is not part of the ROM board: the interface is an optional board, and
the GP-IB statements and functions (`IEEE`, `POLL`, `PPOLL`, `PPR`, `RBYTE`,
`WBYTE`, `SRQ`, `ISET`, `IRESET`, `MAIL`, `PRINT@`, `INPUT@`, `LINE INPUT@`,
the `STATUS` variable and the related parameters) are outside the ROM scope of
this tree.

Japanese text is split: the font and character display belong to the ROM
BASIC, Japanese *input* (`KINPUT`, `KANJI`, conversion while typing) is a
DISK-mode feature per chapter 1, §2, and the two-byte string functions
(`AKCNV$`, `JIS$`, `KACNV$`, `KEXT$`, `KINSTR`, `KLEN`, `KMID$`, `KNJ$`,
`KTYPE`) are UNVERIFIED for the ROM bank.

The manual's feature list (chapter 1, §2) also marks palette colour, `CHAIN`,
floppy/hard-disk access, Japanese input, modem/N-CU telephone control and
double-precision mathematical functions as DISK mode only.

A secondary source additionally names `DRAW`, extended graphics, the monitor
function, extended hard copy and the mouse driver as DISK extensions. Those
are not part of the boundary rule above: `DRAW` is placed in ROM because the
command reference documents it for the language, and the remaining items are
UNVERIFIED extras.

## The shared interface

The overlay needs ROM routines for output, input, error reporting and the
language core. The resident callback surface provided by `INT C4h` is
specified in [`int-c4.md`](int-c4.md), including its entry convention,
work-area cells and the currently implemented subset. Other handover vectors
remain UNVERIFIED until measured.

## Disk-boot handover at 1600:0000

FD-booted N88-BASIC applications may load the resident DISK-BASIC overlay at
`1000:0000` (with its registration table at `1200:0000`) and a
machine-language loader at `1600:0000`. The boot sector commonly sets
`0000:0500h` bit 4 (`0x10`) and writes `0060:0505h = 1` (SRV type,
1 = N88-BASIC(86)), then jumps to `E800:0002`.

The handover to `1600:0000` is performed by the disk-resident DISK-BASIC code,
not by a ROM check of `0060:0505h`. In the observed resident code, a caller
tests bit 4 of `0000:0500h`, executes a far call to `1600:0000`, and clears
the bit. The ROM's role is to install the resident registration table
(including the `reserved = 0xFFFF` form) and dispatch the resident `INT C6h`
and `INT B4h` services. A ROM-side `0060:0505h` call is not part of this
contract: `0505h` is the SRV-type cell and boot sectors without a
`1600:0000` loader also write `1` to it.

## Tests

- A ROM image boots and runs a program using only the ROM-side statements with
  no system disk.
- A DISK-only statement in ROM mode fails; the exact error is UNVERIFIED.
- Adding a DISK feature must not change ROM behaviour, and the ROM image must
  stay within the 32 KiB bank.
