# Screen editor (full-screen line editing)

## Scope

This sheet specifies the full-screen editor through which every console
line is read: at the `Ok` prompt and during `INPUT` / `LINE INPUT`. It
refines the input handling of [`repl.md`](repl.md) and the editor column
of the control-code table in [`console.md`](console.md) (manual p. 276).
`CTRL+C` / BREAK inside the editor is specified in `break.md` (branch
`basic/ctrl-c-break-spec` at the time of writing) and is not repeated
here. The `EDIT` command enters this same editor on a stored line; its
statement-level contract is separate and not covered here.

## Measured contract (genuine ROM)

Measured interactively on the genuine ROM (NEC N-88 BASIC(86) version
2.0, PC-9801VX ROM set) under NP2kai on 2026-12-09, by driving the
keyboard and reading screenshots of the text screen; see Evidence.
Statements below are measured unless marked otherwise. All probes used
single-byte (ANK) text; double-byte editing is UNVERIFIED.

### The editor is the screen

- The text screen is 80×25. Rows 0–23 are the editing area; row 24 is
  the function-key row (below) and is never part of the text area.
- There is no private line buffer separate from the screen. Typing
  writes characters into the screen at the cursor. After a numbered
  line is submitted, editing continues at the start of the next screen
  row, on top of whatever is displayed there: typing `LIST` there
  overwrote the start of a listed line's row and the mangled row
  (`LISTRINT "BBB"`) was what a later return submitted. The screen
  content is the only text the editor has.

### Cursor movement

- The arrow keys move the cursor one cell. Up/down keep the column.
- Movement is cell-linear over the 80×24 editing area: Left at column 0
  wraps to column 79 of the row above; Right at column 79 wraps to
  column 0 of the row below.
- Up at row 0 stays. Down stops at row 23: the cursor never enters the
  function-key row (30 Down presses from mid-screen left the cursor on
  row 23).
- `CTRL+K` moves the cursor to (0, 0) without changing any text.
  `CTRL+X` moves the cursor to the end of the current logical line's
  text. `CTRL+L` clears the text screen (the function-key row stays).
- Word motion: `CTRL+F` moves to the start of the next word (from
  column 0 of `PRINT ABC DEF` it landed on column 6); `CTRL+B` moves to
  the start of the current/previous word (from the end of
  `PRINT ABC DEF` it landed on column 10).
- `ESC` is ignored in the editor (a typed line containing an ESC was
  submitted intact).

### Return: re-reading the screen

- Pressing Return submits the **logical line containing the cursor's
  row**, gathered from that line's first row, regardless of the cursor's
  position within it. Return pressed mid-line on an unedited displayed
  line re-stored the line intact; Return pressed on the continuation
  row of a wrapped line submitted the whole line, number included.
- A logical line is a row plus the following rows for as long as each
  preceding row is completely full (80 characters). A short row ends
  the line: Return on the blank row below a short displayed line
  submitted only the blank row. (The boundary rule is the model
  consistent with both observations; see UNVERIFIED.)
- Trailing blanks are not gathered (an `INPUT` escape below captured
  the row text `? 55` with no trailing spaces).
- The gathered text is processed exactly like a freshly typed line:
  - a leading line number stores/replaces that program line, with no
    `Ok` printed; **changing the number on a listed row adds the new
    line and leaves the original stored** (a listed `20` edited to
    `25` left both 20 and 25 in the program);
  - a number alone for a line that does not exist reports
    `Undefined line number` (Return over a ` 333 ` output row);
  - any other text executes as a direct line (Return over an `Ok` row
    reported `Syntax error`).

### Editing keys

- The default mode is **overwrite**: a typed character replaces the
  cell at the cursor. The INS key, pressed while a line is being
  edited, toggles **insert mode**: typed characters push the rest of
  the line right. `CTRL+R` toggles the same insert state (CTRL+R alone
  entered insert mode; INS followed by CTRL+R returned to overwrite).
  Whether the state persists into the next line is UNVERIFIED.
- `DEL` deletes the character at the cursor; the tail pulls left.
  `BS` deletes the character left of the cursor; the tail pulls left.
  (Both measured mid-line on displayed lines. At the very end of a
  line's text DEL therefore has nothing to delete while BS deletes the
  last character; the test cases pin this specified consequence.)
- `CTRL+E` deletes from the cursor to the end of the line. `CTRL+U`
  deletes the whole line's text (a following Return submitted nothing).
- `CTRL+D` deletes from the cursor to the end of the word when the
  cursor is on a word character (`DEF` was deleted from its first
  character); with the cursor on a blank it had no visible effect in
  one probe.
- `CTRL+J`: in overwrite editing it moved the cursor to the start of
  the next row and changed no text (the following row was blank in the
  probe). With insert mode toggled during the same line's editing, it
  finalized the text before the cursor as a submitted line and made
  the remainder the pending line on the next row (a `20 PRINT 7` line
  split after `20`; Return on the remainder executed ` PRINT 7`). The
  manual calls code 10 "join lines (insert mode: split the line)"; the
  join behaviour against a non-blank following row is UNVERIFIED.

### The function-key row

- Row 24 shows ten reverse-video labels for F1–F10:
  `load "`, `auto`, `go to`, `list`, `run` (with the CR glyph),
  a gap, `save "`, `key`, `print`, `edit .`, `cont` (with the CR
  glyph) — the layout the manual-derived note in `console.md`
  describes. The row is shown while editing at the prompt and during
  `INPUT`, and output scrolling never touches it.
- Pressing a function key inserts its string into the console input
  stream at the cursor (F4 inserted `list ` at the prompt and during
  `INPUT`); F5's string ends with CR, so `run` executes immediately.

### INPUT uses the same editor

- `INPUT` reads through this editor, not a restricted one: in-line
  overwrite editing during `INPUT` changed the value taken
  (`22`, Left, `3` was read as 23).
- The cursor can leave the input row. Return then gathers **the row
  the cursor is on**, prompt text included: after entering 55 for one
  variable, moving up onto its `? 55` row during the next `INPUT` and
  pressing Return assigned the string `? 55` to a string variable, and
  produced `?Redo from start` for a numeric one.
- A break during `INPUT` is specified in `break.md`.

### Edges and scrolling

- Output and typing scroll the editing area (rows 0–23) up; row 24
  never scrolls. When typing passes the bottom-right cell of row 23
  the area scrolls one row and typing continues on row 23.
- The cursor is a blinking full block in the screenshots, in both
  overwrite and insert mode; no shape difference between the modes was
  observed (single stills cannot exclude one; see UNVERIFIED).

## In-tree status

Nothing of this sheet is implemented yet:

- The REPL reader (`core_repl()` in `basic/src/core.c`) is an
  append-only line reader: Return submits the buffer; `BS` and `DEL`
  both delete the **last** buffered character (echoing BS, space, BS);
  printable bytes and TAB are appended and echoed; every other control
  key is silently ignored. It never moves a cursor and never reads the
  screen, so re-reading a displayed line is impossible.
- The console `INPUT` reader (same file) is a second, dumber reader:
  it stores **every** byte up to CR — including `03h`, `08h` and
  `15h` — and echoes it, with no editing at all; a byte that is not
  part of a number makes the value parse fail into `?Redo from start`.
- The machine layer (`basic/src/mdl.h`) offers only the blocking
  `mdl_getkey()`; cursor keys have no representation in the harness
  key stream (below).

## Tests

`basic/tests/cases/editor.toml` pins the parts of this contract that
the harness's byte-stream key model can express. In that model the
editor is a byte stream: character keys echo themselves, cursor moves
and mode toggles emit nothing, and deleting *n* characters at the end
of a line echoes *n* BS-space-BS sequences (the erase echo the in-tree
REPL already uses for BS). The cases pin: `CTRL+U` discarding a typed
prompt line; `DEL` at the end of a line being a no-op while `BS`
deletes (the run-mode `INPUT` backspace case); `CTRL+E` at the end of
a line being a no-op; Return after `CTRL+K` / `CTRL+X` still gathering
the whole line (both green today, since the in-tree reader ignores
those keys); and `BS` / `CTRL+U` editing inside `INPUT`.

Behaviours that need real cursor keys — re-reading a displayed line,
insert mode, word motion, the wrapped-line gather — cannot be staged
in the queued-bytes model and are deliberately not pinned, the same
limitation `break.md` records for a mid-`LIST` break. They are
specified above from the genuine-ROM measurement only.

## UNVERIFIED

- **ROLL UP / ROLL DOWN.** The rig's Page Up / Page Down keysyms gave
  inconsistent results (Page Down shifted the text area up one row;
  Page Up left the text and homed the cursor), which do not establish
  the genuine ROLL semantics or even the key mapping. Manual-only.
- **Insert-state persistence** across lines, and the insert-mode
  cursor shape (a blinking block was seen in both modes in stills).
- **The physical HOME/CLR key.** The key the rig delivers as Home
  cleared the screen and homed the cursor in one observation; the
  PC-98 key assignment cannot be separated from the emulator's key map
  here. The functions themselves are pinned via `CTRL+K` / `CTRL+L`.
- **CTRL+J join** against a non-blank following row; `CTRL+D` with the
  cursor on a blank (one no-effect probe); `CTRL+L` pressed in the
  middle of a line (does the pending text survive the clear?).
- **The logical-line boundary** when a row is exactly full but the
  text below belongs to another line, and the maximum gathered length
  (255 bytes per the manual, via `repl.md`).
- `CTRL+A` (HELP), `CTRL+O` (display toggle) and `CTRL+S` (pause) in
  the editor: manual table only, not measured.
- Double-byte (kanji) text in the editor: insertion widths, cursor
  motion over two-cell characters, and the gather.

## Evidence

- Interactive measurement on the genuine ROM under NP2kai (genuine
  PC-9801VX ROM set, NEC N-88 BASIC(86) version 2.0), 2026-12-09:
  ~40 scripted probes (batches e0–e18 in the measurement notes),
  including LIST-then-edit of stored lines, a 89-character wrapped
  line edited on its continuation row, line-number renumbering on
  screen, Return over output and prompt rows, an `INPUT` screen
  escape, a filled 24-row screen, and full-width captures for the
  edge probes.
- NEC *N88-BASIC(86) Reference Manual*: control-code table p. 276
  (editor meanings of codes 1–31, the source of the key names above);
  `INPUT` pp. 119–120.
