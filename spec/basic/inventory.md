# ROM BASIC inventory

Inventory of the reserved words of N88-BASIC(86) (appendix E, printed
pp. 279-280), with the reference page from the chapter 3 command index and
the spec sheet that covers each entry. `Family` says which BASIC the name
belongs to: `ROM` (ROM BASIC), `DISK-BASIC` (disk edition, including the
optional-board GP-IB group) or `DOS-BASIC` (MS-DOS edition only). `none`
means no contract sheet exists yet; `out of ROM scope` marks names this
tree does not specify. ROM applicability is UNVERIFIED per entry until
measured.

| Reserved word | Family | Kind | Manual page | Spec sheet |
| --- | --- | --- | --- | --- |
| `ABS` | ROM | function | 30 | [functions/abs.md](functions/abs.md) |
| `AKCNV$` | ROM | function | 30 | [functions/akcnv-string.md](functions/akcnv-string.md) |
| `ALLOC` | ROM | keyword |  | [statements/play.md](statements/play.md) |
| `AND` | ROM | operator |  | [expressions.md](expressions.md) |
| `ASC` | ROM | function | 30 | [functions/asc.md](functions/asc.md) |
| `ATN` | ROM | function | 31 | [functions/atn.md](functions/atn.md) |
| `ATTR$` | DISK-BASIC | function | 31 | out of ROM scope |
| `AUTO` | ROM | statement | 32 | [statements/auto.md](statements/auto.md) |
| `BEEP` | ROM | statement | 32 | [statements/beep.md](statements/beep.md) |
| `BLOAD` | ROM | statement | 33 | [statements/bload.md](statements/bload.md) |
| `BSAVE` | ROM | statement | 34 | [statements/bsave.md](statements/bsave.md) |
| `CALL` | ROM | statement | 34 | [statements/call.md](statements/call.md) |
| `CDBL` | ROM | function | 35 | [functions/cdbl.md](functions/cdbl.md) |
| `CHAIN` | DISK-BASIC | statement | 35 | out of ROM scope |
| `CHDIR` | DISK-BASIC | statement | 37 | out of ROM scope |
| `CHILD` | DOS-BASIC | statement | 38 | out of ROM scope |
| `CHR$` | ROM | function | 41 | [functions/chr-string.md](functions/chr-string.md) |
| `CINT` | ROM | function | 41 | [functions/cint.md](functions/cint.md) |
| `CIRCLE` | ROM | statement | 42 | [statements/circle.md](statements/circle.md) |
| `CLEAR` | ROM | statement | 43 | [statements/clear.md](statements/clear.md) |
| `CLOSE` | DISK-BASIC | statement | 47 | out of ROM scope |
| `CLS` | ROM | statement | 48 | [statements/cls.md](statements/cls.md) |
| `CMD` | DOS-BASIC | statement |  | out of ROM scope |
| `COLOR` | ROM | statement | 79 | [statements/color.md](statements/color.md) |
| `COM` | ROM | statement |  | [statements/com.md](statements/com.md) |
| `COMMON` | DISK-BASIC | statement | 85 | out of ROM scope |
| `CONSOLE` | ROM | statement | 87 | [statements/console.md](statements/console.md) |
| `CONT` | ROM | statement | 87 | [statements/cont.md](statements/cont.md) |
| `COPY` | ROM | statement | 88 | [statements/copy.md](statements/copy.md) |
| `COS` | ROM | function | 89 | [functions/cos.md](functions/cos.md) |
| `CSNG` | ROM | function | 90 | [functions/csng.md](functions/csng.md) |
| `CSRLIN` | ROM | function | 90 | [functions/csrlin.md](functions/csrlin.md) |
| `CVD` | DISK-BASIC | function | 90 | out of ROM scope |
| `CVI` | DISK-BASIC | function | 90 | out of ROM scope |
| `CVS` | DISK-BASIC | function | 90 | out of ROM scope |
| `DATA` | ROM | statement | 91 | [statements/data.md](statements/data.md) |
| `DATE$` | ROM | function | 91 | [functions/date-string.md](functions/date-string.md) |
| `DEF` | ROM | keyword |  | [statements/def-fn.md](statements/def-fn.md) |
| `DEFDBL` | ROM | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFINT` | ROM | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFSNG` | ROM | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DEFSTR` | ROM | statement | 93 | [statements/def-type.md](statements/def-type.md) |
| `DELETE` | ROM | statement | 95 | [statements/delete.md](statements/delete.md) |
| `DELIM` | DISK-BASIC | keyword |  | out of ROM scope |
| `DIM` | ROM | statement | 95 | [statements/dim.md](statements/dim.md) |
| `DRAW` | ROM | statement | 96 | [statements/draw.md](statements/draw.md) |
| `DSKF` | DISK-BASIC | function | 100 | out of ROM scope |
| `EDIT` | ROM | statement | 101 | [statements/edit.md](statements/edit.md) |
| `ELSE` | ROM | keyword |  | [statements/if.md](statements/if.md) |
| `END` | ROM | statement | 101 | [statements/end.md](statements/end.md) |
| `ENVIRON` | DOS-BASIC | statement | 102 | out of ROM scope |
| `ENVIRON$` | DOS-BASIC | function | 104 | out of ROM scope |
| `EOF` | DISK-BASIC | function | 104 | out of ROM scope |
| `EQV` | ROM | operator |  | [expressions.md](expressions.md) |
| `ERASE` | ROM | statement | 105 | [statements/erase.md](statements/erase.md) |
| `ERL` | ROM | function | 105 | [functions/erl.md](functions/erl.md) |
| `ERR` | ROM | function | 105 | [functions/err.md](functions/err.md) |
| `ERROR` | ROM | statement | 106 | [statements/error.md](statements/error.md) |
| `EXP` | ROM | function | 106 | [functions/exp.md](functions/exp.md) |
| `FIELD` | DISK-BASIC | statement | 107 | out of ROM scope |
| `FILES` | DISK-BASIC | statement | 108 | out of ROM scope |
| `FIX` | ROM | statement | 109 | [functions/fix.md](functions/fix.md) |
| `FN` | ROM | keyword |  | [statements/def-fn.md](statements/def-fn.md) |
| `FOR` | ROM | statement |  | [statements/for-next.md](statements/for-next.md) |
| `FRE` | ROM | function | 111 | [functions/fre.md](functions/fre.md) |
| `GET` | DISK-BASIC | statement | 112 | out of ROM scope |
| `GOSUB` | ROM | statement | 114 | [statements/gosub.md](statements/gosub.md) |
| `GOTO` | ROM | statement | 115 | [statements/goto.md](statements/goto.md) |
| `GO TO` | ROM | keyword |  | [statements/goto.md](statements/goto.md) |
| `HELP` | ROM | statement | 115 | [statements/help.md](statements/help.md) |
| `HEX$` | ROM | function | 116 | [functions/hex-string.md](functions/hex-string.md) |
| `IEEE` | DISK-BASIC | statement | 116 | out of ROM scope |
| `IF` | ROM | statement |  | [statements/if.md](statements/if.md) |
| `IFC` | DISK-BASIC | keyword |  | out of ROM scope |
| `IMP` | ROM | operator |  | [expressions.md](expressions.md) |
| `INKEY$` | ROM | function | 118 | [functions/inkey-string.md](functions/inkey-string.md) |
| `INP` | ROM | function | 119 | [functions/inp.md](functions/inp.md) |
| `INPUT` | ROM | statement | 119 | [statements/input.md](statements/input.md) |
| `INPUT$` | ROM | function | 121 | [statements/input-string.md](statements/input-string.md) |
| `INSTR` | ROM | function | 123 | [functions/instr.md](functions/instr.md) |
| `INT` | ROM | function | 123 | [functions/int.md](functions/int.md) |
| `IRESET` | DISK-BASIC | statement | 124 | out of ROM scope |
| `ISET` | DISK-BASIC | statement | 124 | out of ROM scope |
| `JIS$` | ROM | function | 125 | [functions/jis-string.md](functions/jis-string.md) |
| `KACNV$` | ROM | function | 126 | [functions/kacnv-string.md](functions/kacnv-string.md) |
| `KANJI` | DISK-BASIC | statement |  | out of ROM scope |
| `KEXT$` | ROM | function | 126 | [functions/kext-string.md](functions/kext-string.md) |
| `KEY` | ROM | statement | 127 | [statements/key.md](statements/key.md) |
| `KILL` | DISK-BASIC | statement | 128 | out of ROM scope |
| `KINPUT` | DISK-BASIC | statement | 129 | out of ROM scope |
| `KINSTR` | ROM | function | 129 | [functions/kinstr.md](functions/kinstr.md) |
| `KLEN` | ROM | function | 130 | [functions/klen.md](functions/klen.md) |
| `KMID$` | ROM | function | 131 | [functions/kmid-string.md](functions/kmid-string.md) |
| `KNJ$` | ROM | function | 131 | [functions/knj-string.md](functions/knj-string.md) |
| `KPLOAD` | ROM | statement | 132 | [statements/kpload.md](statements/kpload.md) |
| `KTYPE` | ROM | function | 133 | [functions/ktype.md](functions/ktype.md) |
| `LEFT$` | ROM | function | 133 | [functions/left-string.md](functions/left-string.md) |
| `LEN` | ROM | function | 134 | [functions/len.md](functions/len.md) |
| `LET` | ROM | statement | 134 | [statements/let.md](statements/let.md) |
| `LFILES` | DISK-BASIC | statement |  | out of ROM scope |
| `LINE` | ROM | statement | 135 | [statements/line.md](statements/line.md) |
| `LIST` | ROM | statement | 138 | [statements/list.md](statements/list.md) |
| `LLIST` | DISK-BASIC | statement | 138 | out of ROM scope |
| `LOAD` | DISK-BASIC | statement | 139 | out of ROM scope |
| `LOC` | DISK-BASIC | function | 140 | out of ROM scope |
| `LOCATE` | ROM | statement | 140 | [statements/locate.md](statements/locate.md) |
| `LOF` | DISK-BASIC | function | 141 | out of ROM scope |
| `LOG` | ROM | function | 141 | [functions/log.md](functions/log.md) |
| `LPOS` | ROM | function | 142 | [functions/lpos.md](functions/lpos.md) |
| `LPRINT` | DISK-BASIC | statement | 142 | out of ROM scope |
| `LSET` | DISK-BASIC | statement | 143 | out of ROM scope |
| `MAIL` | DISK-BASIC | statement |  | out of ROM scope |
| `MAP` | ROM | function | 143 | [functions/map.md](functions/map.md) |
| `MERGE` | DISK-BASIC | statement | 144 | out of ROM scope |
| `MID$` | ROM | function | 145 | [functions/mid-string.md](functions/mid-string.md) |
| `MKD$` | DISK-BASIC | function | 147 | out of ROM scope |
| `MKDIR` | DISK-BASIC | statement | 146 | out of ROM scope |
| `MKI$` | DISK-BASIC | function | 147 | out of ROM scope |
| `MKS$` | DISK-BASIC | function | 147 | out of ROM scope |
| `MOD` | ROM | operator |  | [expressions.md](expressions.md) |
| `MOUSE` | DOS-BASIC | statement | 148 | out of ROM scope |
| `NAME` | DISK-BASIC | statement | 155 | out of ROM scope |
| `NEXT` | ROM | statement | 156 | [statements/for-next.md](statements/for-next.md) |
| `NEW` | ROM | statement | 156 | [statements/new.md](statements/new.md) |
| `NOT` | ROM | operator |  | [expressions.md](expressions.md) |
| `OCT$` | ROM | function | 156 | [functions/oct-string.md](functions/oct-string.md) |
| `OFF` | ROM | keyword |  | [statements/com.md](statements/com.md) |
| `ON` | ROM | keyword |  | [statements/on-gosub.md](statements/on-gosub.md) |
| `OPEN` | DISK-BASIC | statement | 165 | out of ROM scope |
| `OPTION` | ROM | keyword | 168 | [statements/option-base.md](statements/option-base.md) |
| `OR` | ROM | operator |  | [expressions.md](expressions.md) |
| `OUT` | ROM | statement | 169 | [statements/out.md](statements/out.md) |
| `PAINT` | ROM | statement | 169 | [statements/paint.md](statements/paint.md) |
| `PEEK` | ROM | function | 177 | [functions/peek.md](functions/peek.md) |
| `PCAL$` | DOS-BASIC | function | 172 | out of ROM scope |
| `PCHK` | DOS-BASIC | function | 173 | out of ROM scope |
| `PCNV` | DOS-BASIC | function | 174 | out of ROM scope |
| `PCNV$` | DOS-BASIC | function | 175 | out of ROM scope |
| `PLAY` | ROM | statement | 177 | [statements/play.md](statements/play.md) |
| `POINT` | ROM | function | 187 | [functions/point.md](functions/point.md) |
| `POKE` | ROM | statement | 188 | [statements/poke.md](statements/poke.md) |
| `POLL` | DISK-BASIC | statement | 189 | out of ROM scope |
| `POS` | ROM | function | 190 | [functions/pos.md](functions/pos.md) |
| `PPOLL` | DISK-BASIC | statement | 190 | out of ROM scope |
| `PPR` | DISK-BASIC | statement |  | out of ROM scope |
| `PRESET` | ROM | statement | 191 | [statements/preset.md](statements/preset.md) |
| `PRINT` | ROM | statement | 191 | [statements/print.md](statements/print.md) |
| `PSET` | ROM | statement | 198 | [statements/pset.md](statements/pset.md) |
| `PUT` | DISK-BASIC | statement | 198 | out of ROM scope |
| `RANDOMIZE` | ROM | statement | 201 | [statements/randomize.md](statements/randomize.md) |
| `RBYTE` | DISK-BASIC | statement | 201 | out of ROM scope |
| `READ` | ROM | statement | 202 | [statements/read.md](statements/read.md) |
| `REM` | ROM | statement | 202 | [statements/rem.md](statements/rem.md) |
| `REN` | DISK-BASIC | statement |  | out of ROM scope |
| `RENUM` | ROM | statement | 203 | [statements/renum.md](statements/renum.md) |
| `RESTORE` | ROM | statement | 204 | [statements/restore.md](statements/restore.md) |
| `RESUME` | ROM | statement | 204 | [statements/resume.md](statements/resume.md) |
| `RETURN` | ROM | statement | 205 | [statements/return.md](statements/return.md) |
| `RIGHT$` | ROM | statement | 205 | [functions/right-string.md](functions/right-string.md) |
| `RMDIR` | DISK-BASIC | statement | 206 | out of ROM scope |
| `RND` | ROM | function | 207 | [functions/rnd.md](functions/rnd.md) |
| `ROLL` | ROM | statement | 208 | [statements/roll.md](statements/roll.md) |
| `RSET` | DISK-BASIC | statement | 143 | out of ROM scope |
| `RUN` | ROM | statement | 208 | [statements/run.md](statements/run.md) |
| `SAVE` | DISK-BASIC | statement | 209 | out of ROM scope |
| `SCREEN` | ROM | statement | 210 | [statements/screen.md](statements/screen.md) |
| `SCROLL` | ROM | statement |  | [statements/scroll.md](statements/scroll.md) |
| `SEARCH` | ROM | statement | 215 | [functions/search.md](functions/search.md) |
| `SEG` | ROM | keyword |  | [statements/def-seg.md](statements/def-seg.md) |
| `SEGPTR` | ROM | statement | 215 | [functions/segptr.md](functions/segptr.md) |
| `SET` | DISK-BASIC | statement | 217 | out of ROM scope |
| `SGN` | ROM | function | 217 | [functions/sgn.md](functions/sgn.md) |
| `SIN` | ROM | function | 218 | [functions/sin.md](functions/sin.md) |
| `SPACE$` | ROM | function | 218 | [functions/space-string.md](functions/space-string.md) |
| `SPC` | ROM | function | 218 | [functions/spc.md](functions/spc.md) |
| `SQR` | ROM | function | 219 | [functions/sqr.md](functions/sqr.md) |
| `SRQ` | DISK-BASIC | statement |  | out of ROM scope |
| `STATUS` | DISK-BASIC | function | 220 | out of ROM scope |
| `STEP` | ROM | keyword |  | [statements/for-next.md](statements/for-next.md) |
| `STOP` | ROM | statement | 224 | [statements/stop.md](statements/stop.md) |
| `STR$` | ROM | function | 226 | [functions/str-string.md](functions/str-string.md) |
| `STRING$` | ROM | function | 226 | [functions/string-string.md](functions/string-string.md) |
| `SWAP` | ROM | statement | 227 | [statements/swap.md](statements/swap.md) |
| `SYSTEM` | DOS-BASIC | statement | 227 | out of ROM scope |
| `TAB` | ROM | function | 227 | [functions/tab.md](functions/tab.md) |
| `TAN` | ROM | statement | 228 | [functions/tan.md](functions/tan.md) |
| `THEN` | ROM | keyword |  | [statements/if.md](statements/if.md) |
| `TIME$` | ROM | function | 228 | [functions/time-string.md](functions/time-string.md) |
| `TIMEOUT` | DISK-BASIC | keyword |  | out of ROM scope |
| `TO` | ROM | keyword |  | [statements/for-next.md](statements/for-next.md) |
| `TROFF` | ROM | statement | 229 | [statements/tron.md](statements/tron.md) |
| `TRON` | ROM | statement | 229 | [statements/tron.md](statements/tron.md) |
| `USING` | ROM | keyword |  | [statements/print-using.md](statements/print-using.md) |
| `USR` | ROM | statement | 230 | [functions/usr.md](functions/usr.md) |
| `VAL` | ROM | function | 230 | [functions/val.md](functions/val.md) |
| `VARPTR` | ROM | function | 231 | [functions/varptr.md](functions/varptr.md) |
| `VIEW` | ROM | function | 232 | [statements/view.md](statements/view.md) |
| `VOICE` | ROM | keyword | 234 | [statements/voice.md](statements/voice.md) |
| `WAIT` | ROM | statement | 239 | [statements/wait.md](statements/wait.md) |
| `WBYTE` | DISK-BASIC | statement | 239 | out of ROM scope |
| `WEND` | ROM | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WHILE` | ROM | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WIDTH` | ROM | statement | 241 | [statements/width.md](statements/width.md) |
| `WINDOW` | ROM | function | 242 | [statements/window.md](statements/window.md) |
| `WRITE` | ROM | statement | 244 | [statements/write.md](statements/write.md) |
| `XOR` | ROM | operator |  | [expressions.md](expressions.md) |

Total: 206 reserved words, 206 with a sheet, 0 without.
