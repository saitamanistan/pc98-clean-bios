# INT C4h resident callback dispatcher

Status: implemented subset, with explicit limitations below.

The in-tree N88-BASIC(86) bank installs `INT C4h` (IVT `00310h`) as the
resident interpreter callback interface used by RAM-resident DISK-BASIC
code.  The dispatcher lives in `bios/basic/src/c4.c`; the entry stub is
`c4_default_` in `bios/basic/src/entry_boot.asm`.

The behavior names and DI numbers follow the published N88-BASIC(86)
INT C4h software interface (`DI = 00h..52h`).  The implementation is an
original clean-room implementation; no genuine ROM code is copied.

## Entry contract

- `INT C4h` is called with `DS = SS = 0060h` and `DI` holding the callback
  command number.
- On entry the stub saves `DS, ES, BP, DI, SI, DX, CX, BX, AX` on the
  caller's stack and publishes the resulting frame pointer at
  `0060:1790h` (the frame is laid out as `AX, BX, CX, DX, SI, DI, BP, ES,
  DS, IP, CS, FLAGS`, starting at the saved `AX`).
- The stub selects the interpreter's internal segment (`0060h`, `2000h`,
  or `2600h` according to the 128 KiB / extra-segment configuration bits),
  switches to the private stack at offset `A000h` of that segment, clears
  the direction flag and enables interrupts before calling the C dispatcher.
- On return it restores the caller's `SS:SP`, register frame and flags and
  executes `IRET`.  Changes made by the dispatcher to the saved register
  frame are therefore visible to the caller.
- The dispatcher saves and restores the interpreter's `txt`, `err`,
  `last_expr_double`, `last_expr_single` and `last_expr_is_double` state
  around every callback.

## Program and work-area cells

All addresses below are offsets in segment `0060h` unless noted.

| Cell | Meaning |
| --- | --- |
| `1410h` word | Program segment (`1000h` normally, `1600h` for direct-mode startup); fallback is the interpreter's `g_prog_seg`. |
| `06EAh` word | Text cursor: offset in the program segment of the next token to parse. Commands that parse text leave the updated cursor here. |
| `1414h..1427h` | FAC1 / FAC window. `1414h` is the FAC type byte, `1415h` the sign byte, and `1416h..141Dh` the eight value bytes. `141Eh..1427h` is FAC1. |
| `141Ah..141Dh` | Single-precision FAC value (MBF32, low word first); integer FAC value in `141Ah..141Bh`; string FAC holds a far pointer to a four-byte descriptor. |
| string descriptor | Four bytes: `[length, relocation, offset_lo, offset_hi]`. A zero relocation means the data is in the program segment; non-zero means segment `0060h`. |
| `154Eh` word | Variable address offset (output of `DI=16h`; input to `DI=18h`). |
| `1550h` word | Variable address segment. |
| `1536h` word | Parsed file number (`DI=12h`). |
| `1538h` word | File-control-block pointer copied from `0060:050Ah` by `DI=12h`. |
| `152Ah` byte | Device type code (`0` = file/drive name, `1` = CAS/CMT, `2` = COM, `3` = LPT, `4` = SCRN, `5` = KYBD). |
| `152Bh` byte | Default drive number. Cold start initializes it to `1`. |
| `152Ch..1534h` | Nine-byte `6+3` uppercase, space-padded file name. |
| `1840h` byte | Current print device (read by the public interface; this implementation always writes to the console). |
| `1842h` word | Print buffer offset for `DI=25h`. |
| `06B4h` word | String-area pointer written by `DI=50h`. |
| `06D6h` byte | Line-number rewrite flag cleared by `DI=35h`. |
| `06ECh` word | Next-line record pointer used by `DI=1Ch`. |
| `0202h..` | Keyboard line buffer used by `DI=3Bh`, `3Ch` and `52h`. |

### Project-specific scratch cells

To keep resident code small, the dispatcher reserves these cells in the
documented free work area:

- `0060:1600h` - temporary string data buffer (up to 255 bytes) for
  `DI=0Fh` and the string-area allocation result of `DI=50h`.
- `0060:1700h` - four-byte temporary string descriptor for `DI=0Fh`.
- `0060:1790h` - saved caller-frame `SP` used by `c4_default_`.

## Callback commands

| DI | Status | Behavior |
| --- | --- | --- |
| `00h` | implemented (display only) | Display the error text for `AL` via the interpreter's command-error path. |
| `01h`, `26h` | implemented (display only) | Display `Syntax error`. |
| `02h`, `28h` | implemented (display only) | Display `Illegal function call`. |
| `03h`, `27h` | implemented (display only) | Display `Type mismatch`. |
| `04h` | implemented | Display the error text for `AL` and return. |
| `05h`-`09h` | unsupported | No-op (double-precision arithmetic/conversion not implemented). |
| `0Ah` | implemented | Output `OV` followed by a newline. |
| `0Bh` | implemented | Output `0/` followed by a newline. |
| `0Ch` | implemented | Convert numeric FAC to integer FAC (rounded), with range/type checking. |
| `0Dh` | implemented | Extract the next token at `06EAh`. Sets `BL` to the token (or to a class code), `SI` and `06EAh` to the next address, and updates FAC for numeric-literal tokens. Numbered token forms: function prefix `FFh 80h..CFh` -> `BL=0Ch`, `DL=second byte`; `USR0..USR9` -> `BL=0Ah`, `DX=0..9`; `FN`-class `A1h` -> `BL=04h`; null token `00h` -> `BL=0Eh`, `AL=0`; integer `0Fh`/`10h..1Ah`/`1Ch` and single `1Dh` load FAC; `1Fh` skips a double literal; `0Bh..0Eh` and quoted strings are skipped; counted names skip their name and suffix. |
| `0Eh` | implemented | Evaluate the expression at `06EAh`; string expressions produce a string FAC, numeric expressions a single FAC (double results are reduced to single). Cursor advances. |
| `0Fh` | implemented | For a string FAC, copy its data into the `0060:1600h` scratch buffer and install a temporary descriptor at `0060:1700h` (relocation = 1). |
| `10h`, `11h` | unsupported | No-op. |
| `12h` | implemented | Parse an optional `#` and numeric expression at `06EAh`; require a file number `1..15`; store it at `1536h` and copy `0060:050Ah` to `1538h`. Invalid numbers display `Bad file number`. |
| `13h` | implemented | Evaluate a string expression and parse its device/drive/name: device prefixes `COM`, `LPT`, `SCRN`, `KYBD`, `CAS`, `CMT` set `152Ah` and `152Bh=1`..`5`; otherwise `N:` selects drive `1..9` and up to `6+3` characters are written uppercase, space-padded, to `152Ch..1534h`. |
| `14h`, `15h` | unsupported | No-op. |
| `16h` | implemented | Resolve the variable name at `06EAh`; store the variable value's far address in `154Eh`/`1550h`. String variables are created on demand; indexed numeric arrays are not supported by this entry point. |
| `17h` | implemented | Evaluate the expression/name at `06EAh` into FAC (same evaluator as `0Eh`). |
| `18h` | implemented | Store the current FAC value at the far address in `154Eh`/`1550h` (8 bytes for type 8, 2 bytes for integer, 4 bytes for single/string FAC). |
| `19h` | implemented | Evaluate an expression at `06EAh` and require a string result; otherwise display `Type mismatch`. |
| `1Ah` | implemented | Skip whitespace at `06EAh`, require a comma token (`2Ch`), then advance past it; otherwise display `Syntax error`. |
| `1Bh` | implemented | Execute the program line whose record address is in `BX` (the line number is taken from the record at `BX+2`). |
| `1Ch` | implemented | Execute the program line following the record at `0060:06ECh`. |
| `1Dh` | implemented | VAL-like conversion of the ASCII text at `06EAh` (up to 31 bytes, terminated by NUL or `"`), stored as a single FAC. |
| `1Eh` | implemented | Enter direct mode (prints `Ok` and enters the REPL loop; does not return). |
| `1Fh` | implemented | Reset program-edit status: clear variables and reset the DATA cursor/position. |
| `20h` | unsupported | No-op (PRINT USING editing). |
| `21h`, `24h` | implemented | Format the numeric FAC as ASCII into the buffer at `BX` using the single-precision numeric formatter. |
| `22h` | implemented | Skip whitespace tokens at `06EAh` and store the new cursor. |
| `23h` | implemented | End-of-statement test on the byte at program-segment offset `SI`: set carry (flag bit 0) for NUL, `:` (`3Ah`) or `99h`, otherwise clear it. |
| `25h` | implemented | Write `CX` bytes from `0060:<word at 1842h>` to the current console output. |
| `29h` | implemented | Convert the integer FAC to single (CSNG). |
| `2Ah` | unsupported | No-op (CDBL). |
| `2Bh` | implemented | Single add: `FAC = FAC1 + FAC`. |
| `2Ch` | implemented | Single subtract: `FAC = FAC1 - FAC`. |
| `2Dh` | implemented | Single multiply: `FAC = FAC1 * FAC`. |
| `2Eh` | implemented | Single divide: `FAC = FAC1 / FAC`; zero divisor prints `0/` and leaves FAC unchanged. |
| `2Fh` | implemented | Single compare: integer FAC = `-1` if `FAC1 < FAC`, `0` if equal, `1` if greater. |
| `30h`, `31h` | unsupported | No-op (double subtract/compare). |
| `32h` | implemented | Octal string conversion of the 16-bit FAC value into the buffer at `BX` (via the bank-2 numeric service). |
| `33h` | implemented | Hex string conversion of the 16-bit FAC value into the buffer at `BX`. |
| `34h` | implemented | Unsigned 16-bit decimal conversion: `AX` value to buffer at `BX`; returns the character count in `CX` (no NUL terminator is added). |
| `35h` | partial | Clears `0060:06D6h` only; does not rewrite embedded line-number operands. |
| `36h` | unsupported | No-op (tokenized item extraction). |
| `37h`, `38h` | implemented | Parse a line reference at `06EAh` (`0Eh` plus word, or decimal ASCII digits) and return the matching line record pointer in `BX`, or `0`. |
| `39h` | implemented | Search for line number `AX`; return its record pointer in `BX`, clearing carry when found and setting carry when absent. |
| `3Ah` | implemented | Expression-presence check at `06EAh`: set carry if the next token is NUL, `:` or `99h`, otherwise clear it. |
| `3Bh`, `3Ch` | implemented | Output `CX` bytes from the `0060:0202h` buffer to the console. |
| `3Dh` | implemented | Output the character in `AL`. |
| `3Eh`, `41h` | implemented | Move the cursor to column zero on the current row. |
| `3Fh`, `40h` | implemented | Output CR and LF. |
| `42h` | implemented | Unsigned integer conversion: require numeric FAC in `0..65535`, then store the 16-bit integer FAC; out-of-range values display `Illegal function call`. |
| `43h` | unsupported | No-op (subscript evaluation). |
| `44h` | no-op | String garbage collection has no separate heap action in this implementation. |
| `45h` | implemented | Unsigned integer to real: type-2 integer FAC is read as an unsigned 16-bit value and converted to single (`0..65535`). |
| `46h` | implemented | Print ` in ` followed by the unsigned decimal value of `AX`. |
| `47h` | implemented | Skip one statement at `06EAh` by advancing past its end, then skip a following colon if present. |
| `48h` | partial | Advance `06EAh` past the current line record (used as a DATA-line skip); does not parse DATA items. |
| `49h` | implemented | If `06EAh` points at a quoted string, advance past its closing quote. |
| `4Ah` | implemented | Evaluate an expression at `06EAh` and convert the result to an integer FAC (`CINT`). |
| `4Bh`, `4Ch` | no-op | Keyboard/timer and COM/PEN interrupt sensing are not implemented. |
| `4Dh` | unsupported | No-op (one-line ASCII translation). |
| `4Eh` | partial | Return `AL = FFh` for every memory-switch offset `BX`. |
| `4Fh` | no-op | Unimplemented-RAM check is not implemented. |
| `50h` | partial | Store the fixed scratch-buffer offset `1600h` at `0060:06B4h`; does not allocate from a string heap or check the string area. |
| `51h` | implemented | Search the tokenized program from `06EAh` to the program end for byte `AL`. On success store the matching offset in `06EAh`; otherwise set `AL = 0`. |
| `52h` | implemented | Read a line from the keyboard into `0060:0202h`, echoing printable characters and handling BS/DEL, and append `0Dh 0Ah`. |

## Known limitations

- `DI=00h..03h` print error messages and return.  The published interface
  enters direct mode after the display; this implementation deliberately
  returns so a resident handler can observe the result.  (`DI=04h` is
  specified to return and does so.)
- Double-precision callbacks (`05h`-`09h`, `2Ah`, `30h`, `31h`) are not
  implemented, and `10h`, `11h`, `14h`, `15h`, `20h`, `36h`, `43h`, `4Dh`
  are unimplemented no-ops.
- `35h`, `48h`, `4Eh` and `50h` are partial or fixed-value approximations as
  noted in the table.
- The console output callbacks (`3Bh`, `3Ch`, `3Eh`, `3Fh`, `40h`, `41h`,
  `3Dh`) always target the current console; the `1840h` device selection
  and remote-protocol variants are not distinguished.
- Numeric formatting callbacks (`21h`, `24h`, `32h`, `33h`) write their
  characters to the caller's buffer but do not return a length through a
  dedicated register; the dispatcher discards the formatter's length.

## Tests

`bios/basic/tests/test_c4.py` boots the built harness bank with a synthetic
resident INT C6h handler that invokes the installed INT C4h vector directly,
captures the callback register/FAC/work-area state, and stops at the harness
halt address.  It covers the installed IVT entry, error output, expression
evaluation and CINT, token extraction, file-name/file-number parsing, real
arithmetic and comparison, conversions, CRT output, VAL/line lookup/keyword
search, variable load/store/reset, and keyboard line input.  The test is
included in `make test`.
