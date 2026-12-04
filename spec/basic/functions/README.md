# Built-in functions

Function contracts live here, one sheet per function. Statement contracts are
in [`../statements/`](../statements/); the coverage list (which names exist and
which sheets are written) is [`../inventory.md`](../inventory.md).

Names without a link have no contract sheet yet; their behaviour is UNVERIFIED.

## Numeric

- [`ABS`](abs.md)
- [`ATN`](atn.md)
- `CDBL`
- `CINT`
- [`COS`](cos.md)
- [`CSNG`](csng.md)
- [`EXP`](exp.md)
- [`FIX`](fix.md)
- `FRE`
- [`INT`](int.md)
- [`LOG`](log.md)
- [`RND`](rnd.md)
- [`SGN`](sgn.md)
- [`SIN`](sin.md)
- [`SQR`](sqr.md)
- [`TAN`](tan.md)

## String

- `AKCNV$`
- [`ASC`](asc.md)
- `CHR$`
- `ENVIRON$`
- `HEX$`
- `INKEY$`
- `INPUT$`
- [`INSTR`](instr.md)
- `JIS$`
- `KACNV$`
- `KEXT$`
- `KINSTR`
- `KLEN`
- `KMID$`
- `KNJ$`
- `KTYPE`
- `LEFT$`
- `LEN`
- `MID$`
- `MKD$`
- `MKI$`
- `MKS$`
- `OCT$`
- `PCAL$`
- `PCNV$`
- `RIGHT$`
- [`SPACE$`](space-string.md)
- `STR$`
- `STRING$`
- `VAL`

## Packed-number conversion

`CVD`, `CVI`, `CVS` and the `MK*$` packers.

## Screen, keyboard and device state

- [`CSRLIN`](csrlin.md)
- `POS`, `LPOS`, `TAB`, `SPC`
- `INP`, `PEEK`, `POINT`, `PEN`, `STATUS`

## Time and file state

`DATE$`, `TIME$`, `EOF`, `LOC`, `LOF`, `DSKF`, `ERL`, `ERR`

## Notes

- Kind assignment (statement v. function) follows the command reference; a few
  names appear in both roles and get separate sheets when the manual documents
  both forms.
- ROM applicability is recorded per sheet; the manual is the MS-DOS edition and
  documents DISK-mode functions alongside ROM-mode ones.
