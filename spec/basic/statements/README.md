# Statement specifications (ROM BASIC)

Only statements that belong to the ROM BASIC language surface are listed. The
boundary is set by the manual's DISK-only markers (see
[`../rom-boundary.md`](../rom-boundary.md)); disk file statements, program
file commands and the directory commands are outside this tree.

## Control flow

- [`goto.md`](goto.md) — `GOTO` / `GO TO`
- [`gosub.md`](gosub.md) — `GOSUB`
- [`return.md`](return.md) — `RETURN`
- [`if.md`](if.md) — `IF … THEN … ELSE` / `IF … GOTO … ELSE`
- [`for-next.md`](for-next.md) — `FOR … TO … STEP` … `NEXT`
- [`while-wend.md`](while-wend.md) — `WHILE` … `WEND`
- [`on-gosub.md`](on-gosub.md) — `ON … GOSUB` / `ON … GOTO`
- [`end.md`](end.md) — `END`
- [`stop.md`](stop.md) — `STOP`
- [`run.md`](run.md) — `RUN`
- [`cont.md`](cont.md) — `CONT`
- [`rem.md`](rem.md) — `REM`

## Data and declarations

- [`let.md`](let.md) — `LET` / bare assignment
- [`dim.md`](dim.md) — `DIM`
- [`data.md`](data.md) — `DATA`
- [`read.md`](read.md) — `READ`
- [`restore.md`](restore.md) — `RESTORE`
- [`swap.md`](swap.md) — `SWAP`
- [`def-fn.md`](def-fn.md) — `DEF FN`
- [`def-type.md`](def-type.md) — `DEFINT` / `DEFSNG` / `DEFDBL` / `DEFSTR`
- [`erase.md`](erase.md) — `ERASE`
- [`option-base.md`](option-base.md) — `OPTION BASE`
- [`clear.md`](clear.md) — `CLEAR`

## Console input and output

- [`input.md`](input.md) — `INPUT`
- [`input-string.md`](input-string.md) — `INPUT$`
- [`serial-input.md`](serial-input.md) — COM1 `INPUT #` and `INPUT$` project subset
- [`line-input.md`](line-input.md) — `LINE INPUT`
- [`print.md`](print.md) — console `PRINT`
- [`print-using.md`](print-using.md) — `PRINT USING`
- [`cls.md`](cls.md) — `CLS`
- [`locate.md`](locate.md) — `LOCATE`
- [`color.md`](color.md) — `COLOR`
- [`console.md`](console.md) — `CONSOLE`
- [`width.md`](width.md) — `WIDTH`
- [`key.md`](key.md) — `KEY`
- [`beep.md`](beep.md) — `BEEP`
- [`list.md`](list.md) — `LIST`
- [`tron.md`](tron.md) — `TRON` / `TROFF`
- [`write.md`](write.md) — `WRITE`
- [`com.md`](com.md) — `COM ON/OFF/STOP`
- [`serial-output.md`](serial-output.md) — COM1: serial output (project record)
- [`serial-input.md`](serial-input.md) — COM1: serial input (project record)
- [`help.md`](help.md) — `HELP ON/OFF/STOP`

## Errors

- [`on-error-goto.md`](on-error-goto.md) — `ON ERROR GOTO`
- [`error.md`](error.md) — `ERROR`
- [`resume.md`](resume.md) — `RESUME`

## Program editing

- [`delete.md`](delete.md) — `DELETE`
- [`renum.md`](renum.md) — `RENUM`
- [`edit.md`](edit.md) — `EDIT`
- [`new.md`](new.md) — `NEW`
- [`auto.md`](auto.md) — `AUTO`

## Graphics

- [`screen.md`](screen.md) — `SCREEN`
- [`line.md`](line.md) — `LINE`
- [`pset.md`](pset.md) — `PSET`
- [`preset.md`](preset.md) — `PRESET`
- [`circle.md`](circle.md) — `CIRCLE`
- [`paint.md`](paint.md) — `PAINT`
- [`draw.md`](draw.md) — `DRAW`
- [`view.md`](view.md) — `VIEW`
- [`window.md`](window.md) — `WINDOW`
- [`point.md`](point.md) — `POINT` (LP statement)
- [`roll.md`](roll.md) — `ROLL`

## Sound

- [`play.md`](play.md) — `PLAY` and `PLAY ALLOC`
- [`voice.md`](voice.md) — `VOICE`

## Output devices

- [`copy.md`](copy.md) — `COPY` (screen hard copy)

## Machine access

- [`randomize.md`](randomize.md) — `RANDOMIZE`
- [`poke.md`](poke.md) — `POKE`
- [`out.md`](out.md) — `OUT`
- [`wait.md`](wait.md) — `WAIT`
- [`bload.md`](bload.md) — `BLOAD`
- [`bsave.md`](bsave.md) — `BSAVE`
- [`call.md`](call.md) — `CALL`
- [`def-seg.md`](def-seg.md) — `DEF SEG`
- [`def-usr.md`](def-usr.md) — `DEF USR`

## Conventions

- "true" means a numeric value other than zero; "false" means zero.
- "next statement" means the following statement in the same line if one
  exists, otherwise the first statement of the next line.
- Behaviour the reference does not specify is marked UNVERIFIED.
