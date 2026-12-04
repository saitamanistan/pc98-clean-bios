# Built-in functions

Function contracts live here, one sheet per function. Statement contracts are
in [`../statements/`](../statements/); the coverage list (which names exist and
which sheets are written) is [`../inventory.md`](../inventory.md).

Names without a link have no contract sheet yet; their behaviour is UNVERIFIED.

## Numeric

- [`ABS`](abs.md)
- [`ATN`](atn.md)
- [`CDBL`](cdbl.md)
- [`CINT`](cint.md)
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
- [`ATTR$`](attr-string.md)
- [`CHR$`](chr-string.md)
- `ENVIRON$`
- [`HEX$`](hex-string.md)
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
- [`LEFT$`](left-string.md)
- [`LEN`](len.md)
- [`MID$`](mid-string.md)
- [`MKI$ / MKS$ / MKD$`](mki-string.md)
- [`OCT$`](oct-string.md)
- `PCAL$`
- `PCNV$`
- [`RIGHT$`](right-string.md)
- [`SPACE$`](space-string.md)
- [`STR$`](str-string.md)
- [`STRING$`](string-string.md)
- [`VAL`](val.md)

## Packed-number conversion

- [`CVI / CVS / CVD`](cvi.md)
- [`MKI$ / MKS$ / MKD$`](mki-string.md)

## Screen, keyboard and device state

- [`CSRLIN`](csrlin.md)
- `POS`, `LPOS`, `TAB`, `SPC`
- `INP`, `PEEK`, [`POINT`](point.md), `PEN`, `STATUS`

## Time, file and error state

[`DATE$`](date-string.md), [`TIME$`](time-string.md), [`EOF`](eof.md), [`LOC`](loc.md), [`LOF`](lof.md), `DSKF`, [`ERL`](erl.md), [`ERR`](err.md)

## Machine access

[`PEEK`](peek.md), [`INP`](inp.md)

## Notes

- Kind assignment (statement v. function) follows the command reference; a few
  names appear in both roles and get separate sheets when the manual documents
  both forms.
- ROM applicability is recorded per sheet; the manual is the MS-DOS edition and
  documents DISK-mode functions alongside ROM-mode ones.
