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
- The arrow keys reach the editor as the console codes 1Ch–1Fh
  (→ ← ↑ ↓; `console.md`, manual p. 276). On the hardware path the
  keyboard BIOS reports them as scan codes 3Ah–3Dh with AL=0 and
  the machine layer translates; in the harness key stream the codes
  are staged directly (see Tests).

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

### The field start

- A read starts at a **field start**: the cell the cursor occupies
  when the read begins (at the prompt, the first cell of a fresh
  row; for `INPUT`, the cell after the prompt). The read's own
  logical line is never gathered: its buffer starts empty and
  holds what is typed into it during the read, whatever the
  screen shows there (after a roamed submit, the continuation
  row may display a foreign line; typing on it still starts a
  fresh buffer, and its echo overwrites the display). When the
  cursor has roamed onto another logical line, an editing key or
  Return first gathers that whole line (from its home row) into
  the buffer, and editing continues on it. On the field's own
  line, characters typed left of the field start (reachable via
  the cursor keys) are displayed but are not part of the value,
  so the `INPUT` prompt is never taken into the buffer or erased
  by `CTRL+U`. The roamed half is measured (the `INPUT` escape
  below: the whole row, prompt included, was gathered); the
  never-gather reading of the read's own line is the model the
  in-tree cases pin (a `LIST` typed over a displayed program
  line submits `LIST`, not the displayed text).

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

The screen model of this sheet is implemented (2026-12-10,
branch `basic/screen-editor-cursor`):

- One editor, `edit_read_line()` in `basic/src/core.c`, is shared
  by the `Ok` prompt (`core_repl()`) and the console `INPUT`
  reader. The cold bank owns the editor state behind one gate
  (F800:4028, `basic_cold_editor_edit`): it applies each key —
  arrow movement cell-linear over the 80×24 editing area,
  `CTRL+K` screen home, `CTRL+X`, `BS` / `DEL` / `CTRL+E` /
  `CTRL+U`, and typing — and first adopts the logical line under
  the cursor, gathered from the A000h text plane with
  wrapped-row continuation, trailing-blank trim, and kanji pair
  emission with twin-cell skip. The resident side only emits the
  reported echo (one character and/or a count of BS-space-BS
  erase triples), places the cursor when told, and returns the
  submitted line. The machine layer gained `mdl_get_cursor`;
  the QEMU flavour's `mdl_getkey` translates the cursor-key
  make codes 3Ah–3Dh (INT 18h AH=00h, AL=0) to the console
  codes 1Eh/1Dh/1Ch/1Fh, and the harness stages 1Ch–1Fh as
  bytes, so the behaviour is exercised in-tree. Serial
  `INPUT #1` is unchanged.
- Echo model, as landed: typing echoes the character; a deletion
  left of the cursor echoes one BS-space-BS erase sequence per
  character (`BS`, `CTRL+U`); `DEL` and `CTRL+E` are silent; and
  a mid-line deletion on an adopted line updates the buffer (the
  stored line is correct, as the cases verify via `LIST`) but
  does **not** rewrite the displayed tail on screen — the genuine
  tail rewrite is not reproduced. Typing in the trailing blanks
  past an adopted line's text end appends at the buffer's end,
  not at the cursor's offset. One earlier case was corrected:
  `CTRL+K` homes to the screen's (0, 0), so Return after
  `CTRL+K` gathers row 0's line, not the typed line — the old
  pin encoded the buffer model.
- The clean-room editor publishes the insert state for the Back Console
  INS lamp at the project-defined work-area cell `0000:05E0h` (0 =
  overwrite, 1 = insert). It leaves the genuine N88-BASIC work-area cell
  `0060:0505h` (SRV type) untouched.
- `core_repl()`'s terminating newline: a program line gathered
  from a roamed-to line and submitted unedited is stored
  silently — no newline is printed, and the cursor moves to the
  row below the gathered line instead (pinned by
  `editor_return_on_listed_line_restores`). Edited roamed lines
  and roamed direct lines keep the newline. This rule is pinned
  by the in-tree cases; it was not separately genuine-measured.
- Not implemented: insert mode (`INS` / `CTRL+R`), word motion
  (`CTRL+F` / `CTRL+B`), `CTRL+D`, the `CTRL+J` split/join,
  `CTRL+L` screen clear, and the `EDIT` command's entry into
  this editor. BREAK inside the editor remains `break.md`'s
  contract; `CTRL+C` is ignored by the reader for now.
- Sizes: as landed, `basic_cold.bin` was 14,776 B - inside
  `cold.ld`'s documented slot (0x4000-0x79FF, 72 B spare) but
  696 B over `src/pack.py`'s limit, because the INT 1Fh
  section is linked at bank-7 offset 0x7700 and the cold
  image must end there (14,080 B); the banks step therefore
  failed and the core layer could not be evaluated. An
  alternative split (editor operations resident, adoption
  cold) was measured and is over on all three images
  (resident +177, harness +79, cold +104), so rearrangement
  does not close the gap. Resolved by relocating the MBF
  numeric library out of the cold image into a bank-2
  extension module (`basic/src/num_ext.c`, paged in through
  port 043Fh by the resident `mdl_bank_call` pager; the four
  numeric cold gates at F800:4004-400Fh are retired and the
  resident call sites reach the module's gate at F800:0000
  directly): `basic_cold.bin` is now 5,006 B (9,074 B free
  in the pack slot), the numeric module is 11,051 B in
  bank 2, the pack gate is green, and the core layer is back
  to its 20-case lineage baseline. BASIC harness: 0/387.

## Tests

`basic/tests/cases/editor.toml` pins this contract in the harness.
The key stream stages the cursor-key codes 1Ch–1Fh directly (the
same codes the machine layer delivers for the physical arrow keys),
so cursor movement, the screen re-read and editing on displayed
lines are all exercised in-tree; cold cases may also assert text
screen rows (the harness's `screen` check). The cases pin: the
byte-stream subset (as before); Return on a listed line re-storing
it; editing a listed line and re-storing it (overwrite, `BS` and
`DEL` with the tail pull); renumbering a listed row adding the new
line; Return over an output row; the wrapped-line gather, including
`BS` pulling across the row boundary; the `INPUT` roam gathering
the foreign row whole; and the cursor clamps (Up at row 0, Down at
row 23).

The genuine side of the movement/readback core was re-confirmed on
the genuine-diff bench (2026-12-10): after a `LIST`, the cursor
starts at the first cell of the next row, Up preserves the column,
Right advances one cell, an overwrite lands on the displayed line
and Return re-stores the edited line. Long navigation sequences
could not be delivered reliably by the bench (its key delivery
loses or absorbs keys after a command), so the boundary cases
below rest on the 2026-12-09 NP2kai measurement and the model it
established.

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

- **BS / DEL pulling across a row boundary** (the deleted cell is
  the last cell of a full row, or the cursor sits at the start of a
  continuation row): the cell-linear model pulls the tail across
  the boundary; the mid-line cases are measured, the boundary case
  itself was not separately probed (see Tests for the bench limit).
- **Left at (0, 0) and Right at the last cell** of the editing
  area: the cell-linear model stays in place; not probed.
- **Kanji cells in the editor**: the gather reconstructs a cell
  word's JIS pair and skips a following cell holding the same word
  (the twin cell of a full-width character); movement and deletion
  treat cells uniformly. Unmeasured (all probes were ANK).
- **Gather truncation**: the gathered text is truncated at the
  receiving buffer (128 bytes at the prompt, 80 for `INPUT`); the
  manual's 255-byte line is not reachable through those buffers.
- **Roaming back to the read's own line, then Return**: the
  in-tree editor submits the buffer (the adopted line, as
  edited), not the read's own line's displayed text. The genuine
  machine has no separate buffer, so this corner's behaviour is
  a model consequence, not a measurement.
- **A bare expression in direct mode** (e.g. Return over a
  `PRINT` output row gathers ` 5`): the in-tree interpreter
  executes it silently, and the case pins that composed result;
  what genuine N88 does with it was not measured.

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
