# Statement specifications

## Sheets

- [`goto.md`](goto.md) — `GOTO` / `GO TO`
- [`gosub.md`](gosub.md) — `GOSUB`
- [`return.md`](return.md) — `RETURN`
- [`if.md`](if.md) — `IF … THEN … ELSE` / `IF … GOTO … ELSE`
- [`for-next.md`](for-next.md) — `FOR … TO … STEP` … `NEXT`
- [`while-wend.md`](while-wend.md) — `WHILE` … `WEND`
- [`end.md`](end.md) — `END`
- [`stop.md`](stop.md) — `STOP`
- [`run.md`](run.md) — `RUN`
- [`cont.md`](cont.md) — `CONT`
- [`rem.md`](rem.md) — `REM`
- [`let.md`](let.md) — `LET` / bare assignment
- [`dim.md`](dim.md) — `DIM`
- [`data.md`](data.md) — `DATA`
- [`read.md`](read.md) — `READ`
- [`restore.md`](restore.md) — `RESTORE`
- [`swap.md`](swap.md) — `SWAP`
- [`input.md`](input.md) — `INPUT`
- [`input-string.md`](input-string.md) — `INPUT$`
- [`line-input.md`](line-input.md) — `LINE INPUT`
- [`def-fn.md`](def-fn.md) — `DEF FN`
- [`def-type.md`](def-type.md) — `DEFINT` / `DEFSNG` / `DEFDBL` / `DEFSTR`
- [`erase.md`](erase.md) — `ERASE`
- [`option-base.md`](option-base.md) — `OPTION BASE`
- [`clear.md`](clear.md) — `CLEAR`
- [`on-error-goto.md`](on-error-goto.md) — `ON ERROR GOTO`
- [`error.md`](error.md) — `ERROR`
- [`resume.md`](resume.md) — `RESUME`
- [`on-gosub.md`](on-gosub.md) — `ON … GOSUB` / `ON … GOTO`
- [`open.md`](open.md) — `OPEN`
- [`close.md`](close.md) — `CLOSE`
- [`field.md`](field.md) — `FIELD`
- [`get.md`](get.md) — `GET`
- [`put.md`](put.md) — `PUT`
- [`input-file.md`](input-file.md) — `INPUT#`
- [`write-file.md`](write-file.md) — `WRITE#`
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
- [`randomize.md`](randomize.md) — `RANDOMIZE`
- [`poke.md`](poke.md) — `POKE`
- [`out.md`](out.md) — `OUT`
- [`wait.md`](wait.md) — `WAIT`
- [`delete.md`](delete.md) — `DELETE`
- [`renum.md`](renum.md) — `RENUM`
- [`edit.md`](edit.md) — `EDIT`
- [`new.md`](new.md) — `NEW`
- [`merge.md`](merge.md) — `MERGE`
- [`save.md`](save.md) — `SAVE`
- [`load.md`](load.md) — `LOAD`
- [`print.md`](print.md) — console `PRINT` of numeric values
- [`print-using.md`](print-using.md) — `PRINT USING` format control
- [`print-file.md`](print-file.md) — `PRINT#` and `PRINT# USING`
- [`print-at.md`](print-at.md) — GP-IB output with `PRINT@`
- [`cls.md`](cls.md) — `CLS`
- [`serial-output.md`](serial-output.md) — COM1 `OPEN`, `PRINT #`, `CLOSE`
- [`cassette-load.md`](cassette-load.md) — cassette `LOAD` path

## Conventions

- "true" means a numeric value other than zero; "false" means zero.
- "next statement" means the following statement in the same line if one
  exists, otherwise the first statement of the next line.
- Behaviour the reference does not specify is marked UNVERIFIED.
