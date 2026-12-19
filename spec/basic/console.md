# Console: cursor and keyboard

## Reference contract

- The text cursor has a character-coordinate position with (0, 0) at the
  top-left cell.
- `POS(<dummy>)` returns the horizontal position, 0–79 (80 columns) or 0–39
  (40 columns); the argument is required but ignored.
- `CSRLIN` returns the vertical position, 0–24 (25 lines) or 0–19 (20 lines).
- `LOCATE` moves the cursor and sets its visibility (0 hidden, 1 shown).
- The cursor is normally hidden during execution. Blocking keyboard
  input displays it while waiting and then restores its prior state.
  Polling with `INKEY$` does not change its visibility.
- `CLS` clears the scroll window and homes the cursor to the upper-left cell.
- `CONSOLE` defines the scroll window (start row and height), shows or hides
  the function-key row (1 shown, 0 hidden), and selects colour/monochrome and
  Japanese/graphic character mode. The interpreter shows the function-key row
  at start-up.
- `KEY` defines a function key string (at most 15 bytes, no two-byte
  characters); `KEY LIST` displays the definitions.
- `INKEY$` returns the next key without waiting and without echoing it; BREAK
  and `CTRL+C` are not returned.
- `INPUT` echoes the typed line, separates values at commas and re-prompts with
  `?Redo from start` on a type mismatch. `LINE INPUT` takes the whole line;
  `INPUT$` reads a byte count without echo and accepts carriage returns.
- BREAK or `CTRL+C` during execution or input returns to command level and
  discards pending input.

### Control codes (manual p. 276)

Character codes 1–31 have an editor meaning while typing a line and an output
meaning when a running program sends the code to the screen:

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
| 10 | CTRL+J | join lines (insert mode: split the line) | line feed |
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

## Tests

- `POS`/`CSRLIN` after `LOCATE` match the requested cell in both screen sizes.
- Each control code performs its listed editor action or its listed output
  action, and never both in one context.
- `INKEY$` returns the empty string when no key is pending and does not wait.
- BREAK during `INPUT` leaves the variable unchanged and returns to command
  level.
- `CONSOLE` with the function-key parameter 0 hides the bottom row and 1 shows
  it.

## UNVERIFIED

The following are not defined by the reference manual and require measurement
against a reference ROM (NP21W or equivalent) before they can be tested or
implemented:

- Cursor-shape differences between overwrite and insert mode: a
  blinking full block was observed in both modes in stills on the
  genuine ROM (`editor.md`); a per-mode shape difference is neither
  confirmed nor excluded. Machine-dependent switches.
- The physical HOME/CLR key assignment (`INS`, `DEL` and the
  `CTRL+R`/`INS` shared insert state are specified in `editor.md`;
  the emulator key map could not be separated from the ROM behaviour
  for the physical key).
- The function-key row's appearance and the F-key string insertion
  are measured and specified in `editor.md` (row 24, ten labels,
  F1–F10 scan codes `62h–6Bh`); what remains open here is only that
  the `CR` glyph at ANK font code `0Dh` is not yet drawn in the
  clean-room font.
- Startup free-memory banner: genuine N-88 BASIC(86) v2.0 reports
  `641372 Bytes free` (after `How many files(0-15)? 3`); current clean-room
  BASIC computes and reports the sum of program, variable/string, and
  array-heap free bytes (e.g. `520176 Bytes free` on a 640 KB machine).
- ROLL UP / ROLL DOWN scrolling, and pausing/resuming output (keys, units of
  movement, behaviour at the edges). One rig attempt gave inconsistent
  results; see the UNVERIFIED section of `editor.md`.
- Cursor blink timing (wrap at the right edge and the scrolling step
  are specified in `editor.md`).
- Which control codes are accepted inside string literals unchanged.

## Evidence

- NEC *N88-BASIC(86) Reference Manual*: `CONSOLE` p. 87, `CLS` p. 48,
  `LOCATE` p. 140, `POS` p. 190, `CSRLIN` p. 90, `KEY` p. 127, `WIDTH`
  p. 241, `INKEY$` p. 118, `INPUT` pp. 119–120, `LINE INPUT` p. 136,
  `INPUT$` p. 121, control-code table p. 276.
