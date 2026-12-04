# Built-in functions (ROM BASIC)

Function contracts for the ROM BASIC surface, one sheet per function. The
coverage list is [`../inventory.md`](../inventory.md); file-state functions
belong to DISK mode and are outside this tree (see `../rom-boundary.md`).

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

- [`AKCNV$`](akcnv-string.md)
- [`ASC`](asc.md)
- [`CHR$`](chr-string.md)
- `ENVIRON$`
- [`HEX$`](hex-string.md)
- [`INKEY$`](inkey-string.md)
- [`INPUT$`](../statements/input-string.md)
- [`INSTR`](instr.md)
- [`JIS$`](jis-string.md)
- [`KACNV$`](kacnv-string.md)
- [`KEXT$`](kext-string.md)
- [`KINSTR`](kinstr.md)
- [`KLEN`](klen.md)
- [`KMID$`](kmid-string.md)
- [`KNJ$`](knj-string.md)
- [`KTYPE`](ktype.md)
- [`LEFT$`](left-string.md)
- [`LEN`](len.md)
- [`MID$`](mid-string.md)
- [`OCT$`](oct-string.md)
- `PCAL$`
- `PCNV$`
- [`RIGHT$`](right-string.md)
- [`SPACE$`](space-string.md)
- [`STR$`](str-string.md)
- [`STRING$`](string-string.md)
- [`VAL`](val.md)

## Screen, keyboard and device state

- [`CSRLIN`](csrlin.md)
- [`POS`](pos.md)
- [`LPOS`](lpos.md)
- [`TAB`](tab.md)
- [`SPC`](spc.md)
- [`INKEY$`](inkey-string.md)
- [`POINT`](point.md)
- [`MAP`](map.md)
- [`FRE`](fre.md)
- `INP`, `PEEK`, `PEN`
- [`SEGPTR`](segptr.md)
- [`VARPTR`](varptr.md)
- [`USR`](usr.md)
- [`SEARCH`](search.md)

## Time and error state

- [`DATE$`](date-string.md)
- [`TIME$`](time-string.md)
- [`ERL`](erl.md)
- [`ERR`](err.md)

## Notes

- Kind assignment (statement v. function) follows the command reference; a few
  names appear in both roles and get separate sheets when the manual documents
  both forms.
- ROM applicability is recorded per sheet. The manual is the MS-DOS edition,
  so an entry is treated as ROM BASIC unless the manual marks it DISK only.
