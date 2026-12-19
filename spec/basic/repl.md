# Command level and REPL

## Entry

- ROM cold start omits the disk-version label from the console display.
  The resident front-end work-area record retains its existing layout.
- If no resident program is registered and no tokenized BASIC program was
  handed over, BASIC asks `How many files(0-15)?`. The entered count is
  published at work-area byte `0060:0504h` before the command prompt starts;
  pressing bare Return stores the default count `2` (measured on the
  PC-9821 reference ROM).
- When a resident `INT C6h` handler is registered and its start command
  returns `AL = FFh` (no resident program), the files prompt path is taken
  even if non-program system data occupies the program segment.
- A cold start that has a resident program or a handed-over tokenized program
  skips the files prompt and continues through that program's path.
- A message identifying the version follows, ending in the prompt `Ok`, which
  marks the command level.

## Input handling

- One line is read at a time through the full-screen editor specified
  in `editor.md` (the control keys listed in `console.md` apply while
  typing): the cursor moves over the whole text screen and Return
  submits the logical line under the cursor, re-reading displayed
  text.
- A line of up to 255 bytes is accepted.

## Direct mode

- A line without a line number is executed immediately when return is
  pressed (chapter 1, §3; PDF pp. 17–18).
- The statement may be any statement the interpreter accepts.
- Results and error messages appear below the echoed line.
- Pressing Return on an empty line advances to the next line without re-printing `Ok`.
- Entering a numbered program line stores/deletes the line without printing `Ok`.
- `LOAD "COM1:"[,R]` opens `COM1:` via `INT 19h`, clears the current program, reads ASCII lines until `1Ah` (EOF) or serial error, stores each numbered line, closes `COM1:`, and runs the program if `,R` was given.

## Program mode

- A line that begins with a line number is stored as part of the resident
  program instead of being executed.
- Entering a line whose number already exists replaces that line; entering the
  number with no text deletes it (the `AUTO` entry describes this behaviour).
- Program lines execute only through `RUN`.

## Commands at the command level

The interpreter provides the editing and execution commands that the compiler
does not: `AUTO`, `CONT`, `DELETE`, `EDIT`, `LIST`, `LLIST`, `LOAD`, `MERGE`,
`NEW`, `RENUM`, `SAVE` (chapter 1, interpreter v. compiler differences).

- `LIST` displays the resident program; `RUN` starts it and returns to command
  level when it ends.
- `LIST` accepts a start line, a `-end` form, a `start-end` range, or no
  argument for the whole program (p. 138); `LLIST` sends the same selection to
  the printer.
- `NEW` erases the program, initialises all variables and closes open files
  (p. 156).
- `CONT` resumes a program stopped by BREAK, `CTRL+C` or `STOP` (see
  `statements/cont.md`).

## Stopping and errors

- BREAK or `CTRL+C` during execution returns to command level; variables and
  open files are preserved for inspection.
- In direct mode an error prints the message only. In program mode it prints
  the message followed by the line number that was executing (p. 23).
- Execution of a program that ends normally returns to command level.

## Tests

- A direct statement executes on return and its output appears before the next
  prompt.
- A numbered line is stored and not executed; `LIST` shows it and `RUN`
  executes it.
- Re-entering a number replaces the old line; entering a number alone deletes
  it.
- `LIST` with a start line, an end line, a range and without arguments each
  list the documented selection.
- `NEW` removes the program and clears variables.
- A direct-mode error prints the message without a line number; a program-mode
  error adds the executing line number.
- BREAK during a loop returns to the prompt with variables intact.

## Evidence

- NEC *N88-BASIC(86) Reference Manual*: direct execution of unnumbered lines
  p. 4; error output format p. 23; `NEW` p. 156; `AUTO` line handling p. 32;
  `CONT` p. 87; `RUN` p. 208; `LIST/LLIST` p. 138.

## Unverified

- Line-editor details such as history and the exact behaviour of
  `CTRL+S` while reading a line (scrolling and the rest of the editor
  contract are specified in `editor.md`).
- `LIST .` and the meaning of the period as the current line.
- The default file count accepted by a bare return to the start-up question.
- Behaviour of a stored line entered with a number above the maximum line
  number.
