# Console: cursor and keyboard

## Cursor model

- The text cursor has a character-coordinate position with (0, 0) at the
  top-left cell.
- `POS(<dummy>)` returns the horizontal position, 0–79 (80 columns) or 0–39
  (40 columns); the argument is required but ignored.
- `CSRLIN` returns the vertical position, 0–24 (25 lines) or 0–19 (20 lines).
- `LOCATE` moves the cursor and sets its visibility (0 hidden, 1 shown).
- `CLS` clears the scroll window and homes the cursor to the upper-left cell.
- `CONSOLE` defines the scroll window (start row and height); clearing and
  scrolling act on that window.

## Control codes

Character codes 1–31 have an editor meaning while typing a line, and an
output meaning when the code is sent to the screen by a running program
(manual p. 276):

| Code | Key | In the editor | In a program |
| --- | --- | --- | --- |
| 1 | CTRL+A | same as the HELP key | — |
| 2 | CTRL+B | cursor to the previous word | — |
| 3 | CTRL+C | same as the STOP key | — |
| 4 | CTRL+D | delete one word | — |
| 5 | CTRL+E | delete from the cursor to end of line | — |
| 6 | CTRL+F | cursor to the next word | — |
| 7 | CTRL+G | sound the speaker | sound the speaker |
| 8 | CTRL+H | same as the BS key | backspace |
| 9 | CTRL+I | same as the TAB key | horizontal tab |
| 10 | CTRL+J | join lines (in insert mode: split the line) | line feed |
| 11 | CTRL+K | cursor to home position | home position |
| 12 | CTRL+L | clear the text screen | clear the text screen |
| 13 | CTRL+M | same as the return key | carriage return |
| 15 | CTRL+O | toggle display to the screen on/off | — |
| 18 | CTRL+R | enter/leave insert mode | — |
| 19 | CTRL+S | pause display (scrolling) | — |
| 21 | CTRL+U | delete one line | — |
| 24 | CTRL+X | cursor to end of line | cursor right |
| 28 | → | cursor right | cursor right |
| 29 | ← | cursor left | cursor left |
| 30 | ↑ | cursor up | cursor up |
| 31 | ↓ | cursor down | cursor down |

## Keyboard interaction

- Function keys produce the text defined by `KEY` (at most 15 bytes, no
  two-byte characters); `KEY LIST` displays the definitions.
- `INKEY$` returns the next key without waiting and without echoing it; BREAK
  and `CTRL+C` are not returned.
- `INPUT` echoes the typed line and separates values at commas; a string is
  quoted to keep commas or significant spaces. Type mismatch re-prompts with
  `?Redo from start`.
- `LINE INPUT` takes the whole line including separators.
- `INPUT$` reads a byte count without echoing, and accepts carriage returns.
- BREAK or `CTRL+C` while executing or waiting for input returns to command
  level (unless `STOP ON` is in effect); pending input is discarded.
- Japanese input is entered through the Japanese input system (`CTRL+XFER`
  during `INPUT`).

## Tests

- `POS`/`CSRLIN` after `LOCATE` match the requested cell in both screen sizes.
- Each control code above either performs its listed editor action or its
  output action, and never both in one context.
- `INKEY$` returns the empty string when no key is pending and does not wait.
- BREAK during `INPUT` leaves the variable unchanged and returns to command
  level.

## Evidence

- NEC *N88-BASIC(86) Reference Manual*: `CONSOLE` p. 87, `CLS` p. 48,
  `LOCATE` p. 140, `POS` p. 190, `CSRLIN` p. 90, `KEY` p. 127, `WIDTH`
  p. 241, `INKEY$` p. 118, `INPUT` pp. 119–120, `LINE INPUT` p. 136,
  `INPUT$` p. 121, control-code table p. 276, direct-mode execution p. 4,
  error output format p. 23.
- ROM applicability: manual contract; measurement against the ROM bank is
  pending.

## Unverified

- Screen wrap at the right edge and the exact scrolling step.
- Cursor blink timing and the appearance of the cursor in the two screen
  modes.
- Which control codes are accepted inside string literals unchanged.
