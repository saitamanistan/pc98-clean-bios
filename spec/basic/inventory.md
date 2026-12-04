# ROM BASIC inventory

Inventory of the reserved words of N88-BASIC(86) (appendix E, printed
pp. 279-280), with the reference page from the chapter 3 command index and
the spec sheet that covers each entry. `none` means no contract sheet exists
yet. ROM applicability is UNVERIFIED per entry.

| Reserved word | Kind | Manual page | Spec sheet |
| --- | --- | --- | --- |
| `ABS` | function | 30 | [functions/abs.md](functions/abs.md) |
| `AKCNV$` | function | 30 | **none** |
| `ALLOC` | keyword |  | **none** |
| `AND` | operator |  | **none** |
| `ASC` | function | 30 | [functions/asc.md](functions/asc.md) |
| `ATN` | function | 31 | [functions/atn.md](functions/atn.md) |
| `ATTR$` | function | 31 | [functions/attr-string.md](functions/attr-string.md) |
| `AUTO` | statement | 32 | [statements/auto.md](statements/auto.md) |
| `BEEP` | statement | 32 | [statements/beep.md](statements/beep.md) |
| `BLOAD` | statement | 33 | **none** |
| `BSAVE` | statement | 34 | **none** |
| `CALL` | statement | 34 | **none** |
| `CDBL` | function | 35 | [functions/cdbl.md](functions/cdbl.md) |
| `CHAIN` | statement | 35 | [statements/chain.md](statements/chain.md) |
| `CHDIR` | statement | 37 | [statements/chdir.md](statements/chdir.md) |
| `CHILD` | statement | 38 | **none** |
| `CHR$` | function | 41 | [functions/chr-string.md](functions/chr-string.md) |
| `CINT` | function | 41 | [functions/cint.md](functions/cint.md) |
| `CIRCLE` | statement | 42 | [statements/circle.md](statements/circle.md) |
| `CLEAR` | statement | 43 | [statements/clear.md](statements/clear.md) |
| `CLOSE` | statement | 47 | [statements/close.md](statements/close.md) |
| `CLS` | statement | 48 | [statements/cls.md](statements/cls.md) |
| `CMD` | statement |  | **none** |
| `COLOR` | statement | 79 | **none** |
| `COM` | statement |  | **none** |
| `COMMON` | statement | 85 | [statements/common.md](statements/common.md) |
| `CONSOLE` | statement | 87 | **none** |
| `CONT` | statement | 87 | [statements/cont.md](statements/cont.md) |
| `COPY` | statement | 88 | **none** |
| `COS` | function | 89 | [functions/cos.md](functions/cos.md) |
| `CSNG` | function | 90 | [functions/csng.md](functions/csng.md) |
| `CSRLIN` | function | 90 | [functions/csrlin.md](functions/csrlin.md) |
| `CVD` | function | 90 | **none** |
| `CVI` | function | 90 | **none** |
| `CVS` | function | 90 | **none** |
| `DATA` | statement | 91 | [statements/data.md](statements/data.md) |
| `DATE$` | function | 91 | [functions/date-string.md](functions/date-string.md) |
| `DEF` | keyword |  | **none** |
| `DEFDBL` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFINT` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFSNG` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFSTR` | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DELETE` | statement | 95 | [statements/delete.md](statements/delete.md) |
| `DELIM` | keyword |  | **none** |
| `DIM` | statement | 95 | [statements/dim.md](statements/dim.md) |
| `DRAW` | statement | 96 | [statements/draw.md](statements/draw.md) |
| `DSKF` | function | 100 | **none** |
| `EDIT` | statement | 101 | [statements/edit.md](statements/edit.md) |
| `ELSE` | keyword |  | [statements/if.md](statements/if.md) |
| `END` | statement | 101 | [statements/end.md](statements/end.md) |
| `ENVIRON` | statement | 102 | **none** |
| `ENVIRON$` | function | 104 | **none** |
| `EOF` | function | 104 | [functions/eof.md](functions/eof.md) |
| `EQV` | operator |  | **none** |
| `ERASE` | statement | 105 | [statements/erase.md](statements/erase.md) |
| `ERL` | function | 105 | [functions/erl.md](functions/erl.md) |
| `ERR` | function | 105 | [functions/err.md](functions/err.md) |
| `ERROR` | statement | 106 | [statements/error.md](statements/error.md) |
| `EXP` | function | 106 | [functions/exp.md](functions/exp.md) |
| `FIELD` | statement | 107 | [statements/field.md](statements/field.md) |
| `FILES` | statement | 108 | [statements/files.md](statements/files.md) |
| `FIX` | statement | 109 | [functions/fix.md](functions/fix.md) |
| `FN` | keyword |  | **none** |
| `FOR` | statement |  | [statements/for-next.md](statements/for-next.md) |
| `FRE` | function | 111 | **none** |
| `GET` | statement | 112 | [statements/get.md](statements/get.md) |
| `GOSUB` | statement | 114 | [statements/gosub.md](statements/gosub.md) |
| `GOTO` | statement | 115 | [statements/goto.md](statements/goto.md) |
| `GO TO` | keyword |  | [statements/goto.md](statements/goto.md) |
| `HELP` | statement | 115 | **none** |
| `HEX$` | function | 116 | [functions/hex-string.md](functions/hex-string.md) |
| `IEEE` | statement | 116 | **none** |
| `IF` | statement |  | [statements/if.md](statements/if.md) |
| `IFC` | keyword |  | **none** |
| `IMP` | operator |  | **none** |
| `INKEY$` | function | 118 | **none** |
| `INP` | function | 119 | [functions/inp.md](functions/inp.md) |
| `INPUT` | statement | 119 | [statements/input.md](statements/input.md) |
| `INPUT$` | function | 121 | [statements/input-string.md](statements/input-string.md) |
| `INSTR` | function | 123 | [functions/instr.md](functions/instr.md) |
| `INT` | function | 123 | [functions/int.md](functions/int.md) |
| `IRESET` | statement | 124 | **none** |
| `ISET` | statement | 124 | **none** |
| `JIS$` | function | 125 | **none** |
| `KACNV$` | function | 126 | **none** |
| `KANJI` | statement |  | **none** |
| `KEXT$` | function | 126 | **none** |
| `KEY` | statement | 127 | [statements/key.md](statements/key.md) |
| `KILL` | statement | 128 | [statements/kill.md](statements/kill.md) |
| `KINPUT` | statement | 129 | **none** |
| `KINSTR` | function | 129 | **none** |
| `KLEN` | function | 130 | **none** |
| `KMID$` | function | 131 | **none** |
| `KNJ$` | function | 131 | **none** |
| `KPLOAD` | statement | 132 | **none** |
| `KTYPE` | function | 133 | **none** |
| `LEFT$` | function | 133 | [functions/left-string.md](functions/left-string.md) |
| `LEN` | function | 134 | [functions/len.md](functions/len.md) |
| `LET` | statement | 134 | [statements/let.md](statements/let.md) |
| `LFILES` | statement |  | [statements/files.md](statements/files.md) |
| `LINE` | statement | 135 | [statements/line.md](statements/line.md) |
| `LIST` | statement | 138 | **none** |
| `LLIST` | statement | 138 | **none** |
| `LOAD` | statement | 139 | [statements/load.md](statements/load.md) |
| `LOC` | function | 140 | [functions/loc.md](functions/loc.md) |
| `LOCATE` | statement | 140 | [statements/locate.md](statements/locate.md) |
| `LOF` | function | 141 | [functions/lof.md](functions/lof.md) |
| `LOG` | function | 141 | [functions/log.md](functions/log.md) |
| `LPOS` | function | 142 | **none** |
| `LPRINT` | statement | 142 | **none** |
| `LSET` | statement | 143 | **none** |
| `MAIL` | statement |  | **none** |
| `MAP` | function | 143 | **none** |
| `MERGE` | statement | 144 | [statements/merge.md](statements/merge.md) |
| `MID$` | function | 145 | **none** |
| `MKD$` | function | 147 | **none** |
| `MKDIR` | statement | 146 | [statements/mkdir.md](statements/mkdir.md) |
| `MKI$` | function | 147 | **none** |
| `MKS$` | function | 147 | **none** |
| `MOD` | operator |  | **none** |
| `MOUSE` | statement | 148 | **none** |
| `NAME` | statement | 155 | [statements/name.md](statements/name.md) |
| `NEXT` | statement | 156 | [statements/for-next.md](statements/for-next.md) |
| `NEW` | statement | 156 | [statements/new.md](statements/new.md) |
| `NOT` | operator |  | **none** |
| `OCT$` | function | 156 | [functions/oct-string.md](functions/oct-string.md) |
| `OFF` | keyword |  | **none** |
| `ON` | keyword |  | [statements/on-gosub.md](statements/on-gosub.md) |
| `OPEN` | statement | 165 | [statements/open.md](statements/open.md) |
| `OPTION` | keyword | 168 | [statements/option-base.md](statements/option-base.md) |
| `OR` | operator |  | **none** |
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
| `POLL` | statement | 189 | **none** |
| `POS` | function | 190 | **none** |
| `PPOLL` | statement | 190 | **none** |
| `PPR` | statement |  | **none** |
| `PRESET` | statement | 191 | [statements/preset.md](statements/preset.md) |
| `PRINT` | statement | 191 | [statements/print.md](statements/print.md) |
| `PSET` | statement | 198 | [statements/pset.md](statements/pset.md) |
| `PUT` | statement | 198 | [statements/put.md](statements/put.md) |
| `RANDOMIZE` | statement | 201 | [statements/randomize.md](statements/randomize.md) |
| `RBYTE` | statement | 201 | **none** |
| `READ` | statement | 202 | [statements/read.md](statements/read.md) |
| `REM` | statement | 202 | [statements/rem.md](statements/rem.md) |
| `REN` | statement |  | **none** |
| `RENUM` | statement | 203 | [statements/renum.md](statements/renum.md) |
| `RESTORE` | statement | 204 | [statements/restore.md](statements/restore.md) |
| `RESUME` | statement | 204 | [statements/resume.md](statements/resume.md) |
| `RETURN` | statement | 205 | [statements/return.md](statements/return.md) |
| `RIGHT$` | statement | 205 | [functions/right-string.md](functions/right-string.md) |
| `RMDIR` | statement | 206 | [statements/rmdir.md](statements/rmdir.md) |
| `RND` | function | 207 | [functions/rnd.md](functions/rnd.md) |
| `ROLL` | statement | 208 | **none** |
| `RSET` | statement | 143 | **none** |
| `RUN` | statement | 208 | [statements/run.md](statements/run.md) |
| `SAVE` | statement | 209 | [statements/save.md](statements/save.md) |
| `SCREEN` | statement | 210 | [statements/screen.md](statements/screen.md) |
| `SCROLL` | statement |  | **none** |
| `SEARCH` | statement | 215 | **none** |
| `SEG` | keyword |  | **none** |
| `SEGPTR` | statement | 215 | **none** |
| `SET` | statement | 217 | [statements/set.md](statements/set.md) |
| `SGN` | function | 217 | [functions/sgn.md](functions/sgn.md) |
| `SIN` | function | 218 | [functions/sin.md](functions/sin.md) |
| `SPACE$` | function | 218 | [functions/space-string.md](functions/space-string.md) |
| `SPC` | function | 218 | **none** |
| `SQR` | function | 219 | [functions/sqr.md](functions/sqr.md) |
| `SRQ` | statement |  | **none** |
| `STATUS` | function | 220 | **none** |
| `STEP` | keyword |  | **none** |
| `STOP` | statement | 224 | [statements/stop.md](statements/stop.md) |
| `STR$` | function | 226 | [functions/str-string.md](functions/str-string.md) |
| `STRING$` | function | 226 | [functions/string-string.md](functions/string-string.md) |
| `SWAP` | statement | 227 | [statements/swap.md](statements/swap.md) |
| `SYSTEM` | statement | 227 | **none** |
| `TAB` | function | 227 | **none** |
| `TAN` | statement | 228 | [functions/tan.md](functions/tan.md) |
| `THEN` | keyword |  | **none** |
| `TIME$` | function | 228 | [functions/time-string.md](functions/time-string.md) |
| `TIMEOUT` | keyword |  | **none** |
| `TO` | keyword |  | **none** |
| `TROFF` | statement | 229 | **none** |
| `TRON` | statement | 229 | **none** |
| `USING` | keyword |  | **none** |
| `USR` | statement | 230 | **none** |
| `VAL` | function | 230 | [functions/val.md](functions/val.md) |
| `VARPTR` | function | 231 | **none** |
| `VIEW` | function | 232 | [statements/view.md](statements/view.md) |
| `VOICE` | keyword | 234 | **none** |
| `WAIT` | statement | 239 | [statements/wait.md](statements/wait.md) |
| `WBYTE` | statement | 239 | **none** |
| `WEND` | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WHILE` | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WIDTH` | statement | 241 | **none** |
| `WINDOW` | function | 242 | [statements/window.md](statements/window.md) |
| `WRITE` | statement | 244 | [statements/write-file.md](statements/write-file.md) |
| `XOR` | operator |  | **none** |

Total: 206 reserved words, 114 with a sheet, 92 without.
