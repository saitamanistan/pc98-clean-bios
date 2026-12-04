# ROM BASIC inventory

Inventory of the reserved words of N88-BASIC(86) (appendix E, printed
pp. 279-280), with the reference page from the chapter 3 command index and
the spec sheet that covers each entry. `none` means no contract sheet exists
yet; `out of ROM scope` marks DISK-mode features, which this tree does not
specify. ROM applicability is UNVERIFIED per entry until measured.

| Reserved word | Kind | Manual page | Spec sheet |
| --- | --- | --- | --- |
| `ABS` | function | 30 | [functions/abs.md](functions/abs.md) |
| `AKCNV$` | function | 30 | **none** |
| `ALLOC` | keyword |  | **none** |
| `AND` | operator |  | [expressions.md](expressions.md) |
| `ASC` | function | 30 | [functions/asc.md](functions/asc.md) |
| `ATN` | function | 31 | [functions/atn.md](functions/atn.md) |
| `ATTR$` | function | 31 | out of ROM scope |
| `AUTO` | statement | 32 | [statements/auto.md](statements/auto.md) |
| `BEEP` | statement | 32 | [statements/beep.md](statements/beep.md) |
| `BLOAD` | statement | 33 | [statements/bload.md](statements/bload.md) |
| `BSAVE` | statement | 34 | [statements/bsave.md](statements/bsave.md) |
| `CALL` | statement | 34 | [statements/call.md](statements/call.md) |
| `CDBL` | function | 35 | [functions/cdbl.md](functions/cdbl.md) |
| `CHAIN` | statement | 35 | out of ROM scope |
| `CHDIR` | statement | 37 | out of ROM scope |
| `CHILD` | statement | 38 | **none** |
| `CHR$` | function | 41 | [functions/chr-string.md](functions/chr-string.md) |
| `CINT` | function | 41 | [functions/cint.md](functions/cint.md) |
| `CIRCLE` | statement | 42 | [statements/circle.md](statements/circle.md) |
| `CLEAR` | statement | 43 | [statements/clear.md](statements/clear.md) |
| `CLOSE` | statement | 47 | out of ROM scope |
| `CLS` | statement | 48 | [statements/cls.md](statements/cls.md) |
| `CMD` | statement |  | out of ROM scope |
| `COLOR` | statement | 79 | [statements/color.md](statements/color.md) |
| `COM` | statement |  | **none** |
| `COMMON` | statement | 85 | out of ROM scope |
| `CONSOLE` | statement | 87 | [statements/console.md](statements/console.md) |
| `CONT` | statement | 87 | [statements/cont.md](statements/cont.md) |
| `COPY` | statement | 88 | **none** |
| `COS` | function | 89 | [functions/cos.md](functions/cos.md) |
| `CSNG` | function | 90 | [functions/csng.md](functions/csng.md) |
| `CSRLIN` | function | 90 | [functions/csrlin.md](functions/csrlin.md) |
| `CVD` | function | 90 | out of ROM scope |
| `CVI` | function | 90 | out of ROM scope |
| `CVS` | function | 90 | out of ROM scope |
| `DATA` | statement | 91 | [statements/data.md](statements/data.md) |
| `DATE$` | function | 91 | [functions/date-string.md](functions/date-string.md) |
| `DEF` | keyword |  | [statements/def-fn.md](statements/def-fn.md) |
| `DEFDBL` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFINT` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFSNG` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFSTR` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DELETE` | statement | 95 | [statements/delete.md](statements/delete.md) |
| `DELIM` | keyword |  | out of ROM scope |
| `DIM` | statement | 95 | [statements/dim.md](statements/dim.md) |
| `DRAW` | statement | 96 | [statements/draw.md](statements/draw.md) |
| `DSKF` | function | 100 | out of ROM scope |
| `EDIT` | statement | 101 | [statements/edit.md](statements/edit.md) |
| `ELSE` | keyword |  | [statements/if.md](statements/if.md) |
| `END` | statement | 101 | [statements/end.md](statements/end.md) |
| `ENVIRON` | statement | 102 | **none** |
| `ENVIRON$` | function | 104 | **none** |
| `EOF` | function | 104 | out of ROM scope |
| `EQV` | operator |  | [expressions.md](expressions.md) |
| `ERASE` | statement | 105 | [statements/erase.md](statements/erase.md) |
| `ERL` | function | 105 | [functions/erl.md](functions/erl.md) |
| `ERR` | function | 105 | [functions/err.md](functions/err.md) |
| `ERROR` | statement | 106 | [statements/error.md](statements/error.md) |
| `EXP` | function | 106 | [functions/exp.md](functions/exp.md) |
| `FIELD` | statement | 107 | out of ROM scope |
| `FILES` | statement | 108 | out of ROM scope |
| `FIX` | statement | 109 | [functions/fix.md](functions/fix.md) |
| `FN` | keyword |  | [statements/def-fn.md](statements/def-fn.md) |
| `FOR` | statement |  | [statements/for-next.md](statements/for-next.md) |
| `FRE` | function | 111 | [functions/fre.md](functions/fre.md) |
| `GET` | statement | 112 | out of ROM scope |
| `GOSUB` | statement | 114 | [statements/gosub.md](statements/gosub.md) |
| `GOTO` | statement | 115 | [statements/goto.md](statements/goto.md) |
| `GO TO` | keyword |  | [statements/goto.md](statements/goto.md) |
| `HELP` | statement | 115 | **none** |
| `HEX$` | function | 116 | [functions/hex-string.md](functions/hex-string.md) |
| `IEEE` | statement | 116 | out of ROM scope |
| `IF` | statement |  | [statements/if.md](statements/if.md) |
| `IFC` | keyword |  | out of ROM scope |
| `IMP` | operator |  | [expressions.md](expressions.md) |
| `INKEY$` | function | 118 | [functions/inkey-string.md](functions/inkey-string.md) |
| `INP` | function | 119 | [functions/inp.md](functions/inp.md) |
| `INPUT` | statement | 119 | [statements/input.md](statements/input.md) |
| `INPUT$` | function | 121 | [statements/input-string.md](statements/input-string.md) |
| `INSTR` | function | 123 | [functions/instr.md](functions/instr.md) |
| `INT` | function | 123 | [functions/int.md](functions/int.md) |
| `IRESET` | statement | 124 | out of ROM scope |
| `ISET` | statement | 124 | out of ROM scope |
| `JIS$` | function | 125 | **none** |
| `KACNV$` | function | 126 | **none** |
| `KANJI` | statement |  | out of ROM scope |
| `KEXT$` | function | 126 | **none** |
| `KEY` | statement | 127 | [statements/key.md](statements/key.md) |
| `KILL` | statement | 128 | out of ROM scope |
| `KINPUT` | statement | 129 | out of ROM scope |
| `KINSTR` | function | 129 | **none** |
| `KLEN` | function | 130 | **none** |
| `KMID$` | function | 131 | **none** |
| `KNJ$` | function | 131 | **none** |
| `KPLOAD` | statement | 132 | **none** |
| `KTYPE` | function | 133 | **none** |
| `LEFT$` | function | 133 | [functions/left-string.md](functions/left-string.md) |
| `LEN` | function | 134 | [functions/len.md](functions/len.md) |
| `LET` | statement | 134 | [statements/let.md](statements/let.md) |
| `LFILES` | statement |  | out of ROM scope |
| `LINE` | statement | 135 | [statements/line.md](statements/line.md) |
| `LIST` | statement | 138 | [statements/list.md](statements/list.md) |
| `LLIST` | statement | 138 | out of ROM scope |
| `LOAD` | statement | 139 | out of ROM scope |
| `LOC` | function | 140 | out of ROM scope |
| `LOCATE` | statement | 140 | [statements/locate.md](statements/locate.md) |
| `LOF` | function | 141 | out of ROM scope |
| `LOG` | function | 141 | [functions/log.md](functions/log.md) |
| `LPOS` | function | 142 | [functions/lpos.md](functions/lpos.md) |
| `LPRINT` | statement | 142 | out of ROM scope |
| `LSET` | statement | 143 | out of ROM scope |
| `MAIL` | statement |  | out of ROM scope |
| `MAP` | function | 143 | [functions/map.md](functions/map.md) |
| `MERGE` | statement | 144 | out of ROM scope |
| `MID$` | function | 145 | [functions/mid-string.md](functions/mid-string.md) |
| `MKD$` | function | 147 | out of ROM scope |
| `MKDIR` | statement | 146 | out of ROM scope |
| `MKI$` | function | 147 | out of ROM scope |
| `MKS$` | function | 147 | out of ROM scope |
| `MOD` | operator |  | [expressions.md](expressions.md) |
| `MOUSE` | statement | 148 | **none** |
| `NAME` | statement | 155 | out of ROM scope |
| `NEXT` | statement | 156 | [statements/for-next.md](statements/for-next.md) |
| `NEW` | statement | 156 | [statements/new.md](statements/new.md) |
| `NOT` | operator |  | [expressions.md](expressions.md) |
| `OCT$` | function | 156 | [functions/oct-string.md](functions/oct-string.md) |
| `OFF` | keyword |  | **none** |
| `ON` | keyword |  | **none** |
| `OPEN` | statement | 165 | out of ROM scope |
| `OPTION` | keyword | 168 | [statements/option-base.md](statements/option-base.md) |
| `OR` | operator |  | [expressions.md](expressions.md) |
| `OUT` | statement | 169 | [statements/out.md](statements/out.md) |
| `PAINT` | statement | 169 | [statements/paint.md](statements/paint.md) |
| `PEEK` | function | 177 | [functions/peek.md](functions/peek.md) |
| `PCAL$` | function | 172 | **none** |
| `PCHK` | function | 173 | **none** |
| `PCNV` | function | 174 | **none** |
| `PCNV$` | function | 175 | **none** |
| `PLAY` | statement | 177 | **none** |
| `POINT` | function | 187 | [functions/point.md](functions/point.md) |
| `POKE` | statement | 188 | [statements/poke.md](statements/poke.md) |
| `POLL` | statement | 189 | out of ROM scope |
| `POS` | function | 190 | [functions/pos.md](functions/pos.md) |
| `PPOLL` | statement | 190 | out of ROM scope |
| `PPR` | statement |  | out of ROM scope |
| `PRESET` | statement | 191 | [statements/preset.md](statements/preset.md) |
| `PRINT` | statement | 191 | [statements/print.md](statements/print.md) |
| `PSET` | statement | 198 | [statements/pset.md](statements/pset.md) |
| `PUT` | statement | 198 | out of ROM scope |
| `RANDOMIZE` | statement | 201 | [statements/randomize.md](statements/randomize.md) |
| `RBYTE` | statement | 201 | out of ROM scope |
| `READ` | statement | 202 | [statements/read.md](statements/read.md) |
| `REM` | statement | 202 | [statements/rem.md](statements/rem.md) |
| `REN` | statement |  | **none** |
| `RENUM` | statement | 203 | [statements/renum.md](statements/renum.md) |
| `RESTORE` | statement | 204 | [statements/restore.md](statements/restore.md) |
| `RESUME` | statement | 204 | [statements/resume.md](statements/resume.md) |
| `RETURN` | statement | 205 | [statements/return.md](statements/return.md) |
| `RIGHT$` | statement | 205 | [functions/right-string.md](functions/right-string.md) |
| `RMDIR` | statement | 206 | out of ROM scope |
| `RND` | function | 207 | [functions/rnd.md](functions/rnd.md) |
| `ROLL` | statement | 208 | **none** |
| `RSET` | statement | 143 | out of ROM scope |
| `RUN` | statement | 208 | [statements/run.md](statements/run.md) |
| `SAVE` | statement | 209 | out of ROM scope |
| `SCREEN` | statement | 210 | [statements/screen.md](statements/screen.md) |
| `SCROLL` | statement |  | **none** |
| `SEARCH` | statement | 215 | [functions/search.md](functions/search.md) |
| `SEG` | keyword |  | **none** |
| `SEGPTR` | statement | 215 | [functions/segptr.md](functions/segptr.md) |
| `SET` | statement | 217 | out of ROM scope |
| `SGN` | function | 217 | [functions/sgn.md](functions/sgn.md) |
| `SIN` | function | 218 | [functions/sin.md](functions/sin.md) |
| `SPACE$` | function | 218 | [functions/space-string.md](functions/space-string.md) |
| `SPC` | function | 218 | [functions/spc.md](functions/spc.md) |
| `SQR` | function | 219 | [functions/sqr.md](functions/sqr.md) |
| `SRQ` | statement |  | out of ROM scope |
| `STATUS` | function | 220 | out of ROM scope |
| `STEP` | keyword |  | [statements/for-next.md](statements/for-next.md) |
| `STOP` | statement | 224 | [statements/stop.md](statements/stop.md) |
| `STR$` | function | 226 | [functions/str-string.md](functions/str-string.md) |
| `STRING$` | function | 226 | [functions/string-string.md](functions/string-string.md) |
| `SWAP` | statement | 227 | [statements/swap.md](statements/swap.md) |
| `SYSTEM` | statement | 227 | **none** |
| `TAB` | function | 227 | [functions/tab.md](functions/tab.md) |
| `TAN` | statement | 228 | [functions/tan.md](functions/tan.md) |
| `THEN` | keyword |  | [statements/if.md](statements/if.md) |
| `TIME$` | function | 228 | [functions/time-string.md](functions/time-string.md) |
| `TIMEOUT` | keyword |  | out of ROM scope |
| `TO` | keyword |  | [statements/for-next.md](statements/for-next.md) |
| `TROFF` | statement | 229 | [statements/tron.md](statements/tron.md) |
| `TRON` | statement | 229 | [statements/tron.md](statements/tron.md) |
| `USING` | keyword |  | [statements/print-using.md](statements/print-using.md) |
| `USR` | statement | 230 | [functions/usr.md](functions/usr.md) |
| `VAL` | function | 230 | [functions/val.md](functions/val.md) |
| `VARPTR` | function | 231 | [functions/varptr.md](functions/varptr.md) |
| `VIEW` | function | 232 | [statements/view.md](statements/view.md) |
| `VOICE` | keyword | 234 | **none** |
| `WAIT` | statement | 239 | [statements/wait.md](statements/wait.md) |
| `WBYTE` | statement | 239 | out of ROM scope |
| `WEND` | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WHILE` | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WIDTH` | statement | 241 | [statements/width.md](statements/width.md) |
| `WINDOW` | function | 242 | [statements/window.md](statements/window.md) |
| `WRITE` | statement | 244 | **none** |
| `XOR` | operator |  | [expressions.md](expressions.md) |

Total: 206 reserved words, 174 with a sheet, 32 without.
