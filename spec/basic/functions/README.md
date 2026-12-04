# Built-in functions

Function contracts live here, one sheet per function. Statement contracts are
in [`../statements/`](../statements/); the coverage list (which names exist and
which sheets are written) is [`../inventory.md`](../inventory.md).

The function names below are the ones the reference manual lists as functions
(appendix E plus the chapter 3 entries). Sheets are added in batches; a name
without a link has no contract sheet yet and its behaviour is UNVERIFIED.

## Numeric

`ABS`, `ATN`, `CDBL`, `CINT`, `COS`, `CSNG`, `EXP`, `FIX`, `FRE`, `INT`,
`LOG`, `RND`, `SGN`, `SIN`, `SQR`, `TAN`

## String

`AKCNV$`, `ASC`, `CHR$`, `ENVIRON$`, `HEX$`, `INKEY$`, `INPUT$`, `INSTR`,
`JIS$`, `KACNV$`, `KEXT$`, `KINSTR`, `KLEN`, `KMID$`, `KNJ$`, `KTYPE`,
`LEFT$`, `LEN`, `MID$`, `MKD$`, `MKI$`, `MKS$`, `OCT$`, `PCAL$`,
`PCNV$`, `RIGHT$`, `SPACE$`, `STR$`, `STRING$`, `VAL`

## Conversion of packed numbers

`CVD`, `CVI`, `CVS`, `MKD$`, `MKI$`, `MKS$` (also listed under String where the
result is a string)

## Screen, keyboard and device state

`CSRLIN`, `POS`, `LPOS`, `TAB`, `SPC`, `SCREEN`-related state readers,
`INP`, `PEEK`, `POINT`, `PEN`, `STATUS`

## Time and file state

`DATE$`, `TIME$`, `EOF`, `LOC`, `LOF`, `DSKF`, `ERL`, `ERR`

## Notes

- Kind assignment (statement v. function) follows the command reference; a few
  names can appear in both roles and get separate sheets when the manual
  documents both forms.
- ROM applicability is recorded per sheet; the manual is the MS-DOS edition and
  documents DISK-mode functions alongside ROM-mode ones.
