# ROM BASIC inventory

Inventory of the reserved words of N88-BASIC(86) (appendix E, printed
pp. 279-280), with the reference page from the chapter 3 command index and
the spec sheet that covers each entry. `none` means no contract sheet exists
yet. ROM applicability is UNVERIFIED per entry.

| Reserved word | Kind | Manual page | Spec sheet |
| --- | --- | --- | --- |
| `ABS` | function | 30 | **none** |
| `AKCNV$` | function | 30 | **none** |
| `ALLOC` | keyword |  | **none** |
| `AND` | operator |  | **none** |
| `ASC` | function | 30 | **none** |
| `ATN` | function | 31 | **none** |
| `ATTR$` | function | 31 | **none** |
| `AUTO` | statement | 32 | **none** |
| `BEEP` | statement | 32 | **none** |
| `BLOAD` | statement | 33 | **none** |
| `BSAVE` | statement | 34 | **none** |
| `CALL` | statement | 34 | **none** |
| `CDBL` | function | 35 | **none** |
| `CHAIN` | statement | 35 | **none** |
| `CHDIR` | statement | 37 | **none** |
| `CHILD` | statement | 38 | **none** |
| `CHR$` | function | 41 | **none** |
| `CINT` | function | 41 | **none** |
| `CIRCLE` | statement | 42 | **none** |
| `CLEAR` | statement | 43 | **none** |
| `CLOSE` | statement | 47 | **none** |
| `CLS` | statement | 48 | [statements/cls.md](statements/cls.md) |
| `CMD` | statement |  | **none** |
| `COLOR` | statement | 79 | **none** |
| `COM` | statement |  | **none** |
| `COMMON` | statement | 85 | **none** |
| `CONSOLE` | statement | 87 | **none** |
| `CONT` | statement | 87 | [statements/cont.md](statements/cont.md) |
| `COPY` | statement | 88 | **none** |
| `COS` | function | 89 | **none** |
| `CSNG` | function | 90 | **none** |
| `CSRLIN` | function | 90 | **none** |
| `CVD` | function | 90 | **none** |
| `CVI` | function | 90 | **none** |
| `CVS` | function | 90 | **none** |
| `DATA` | statement | 91 | **none** |
| `DATE$` | function | 91 | **none** |
| `DEF` | keyword |  | **none** |
| `DEFDBL` | statement | 93 | **none** |
| `DEFINT` | statement | 93 | **none** |
| `DEFSNG` | statement | 93 | **none** |
| `DEFSTR` | statement | 93 | **none** |
| `DELETE` | statement | 95 | **none** |
| `DELIM` | keyword |  | **none** |
| `DIM` | statement | 95 | **none** |
| `DRAW` | statement | 96 | **none** |
| `DSKF` | function | 100 | **none** |
| `EDIT` | statement | 101 | **none** |
| `ELSE` | keyword |  | [statements/if.md](statements/if.md) |
| `END` | statement | 101 | [statements/end.md](statements/end.md) |
| `ENVIRON` | statement | 102 | **none** |
| `ENVIRON$` | function | 104 | **none** |
| `EOF` | function | 104 | **none** |
| `EQV` | operator |  | **none** |
| `ERASE` | statement | 105 | **none** |
| `ERL` | function | 105 | **none** |
| `ERR` | function | 105 | **none** |
| `ERROR` | statement | 106 | **none** |
| `EXP` | function | 106 | **none** |
| `FIELD` | statement | 107 | **none** |
| `FILES` | statement | 108 | **none** |
| `FIX` | statement | 109 | **none** |
| `FN` | keyword |  | **none** |
| `FOR` | statement |  | [statements/for-next.md](statements/for-next.md) |
| `FRE` | function | 111 | **none** |
| `GET` | statement | 112 | **none** |
| `GOSUB` | statement | 114 | [statements/gosub.md](statements/gosub.md) |
| `GOTO` | statement | 115 | [statements/goto.md](statements/goto.md) |
| `GO TO` | keyword |  | [statements/goto.md](statements/goto.md) |
| `HELP` | statement | 115 | **none** |
| `HEX$` | function | 116 | **none** |
| `IEEE` | statement | 116 | **none** |
| `IF` | statement |  | [statements/if.md](statements/if.md) |
| `IFC` | keyword |  | **none** |
| `IMP` | operator |  | **none** |
| `INKEY$` | function | 118 | **none** |
| `INP` | function | 119 | **none** |
| `INPUT` | statement | 119 | **none** |
| `INPUT$` | function | 121 | **none** |
| `INSTR` | function | 123 | **none** |
| `INT` | function | 123 | **none** |
| `IRESET` | statement | 124 | **none** |
| `ISET` | statement | 124 | **none** |
| `JIS$` | function | 125 | **none** |
| `KACNV$` | function | 126 | **none** |
| `KANJI` | statement |  | **none** |
| `KEXT$` | function | 126 | **none** |
| `KEY` | statement | 127 | **none** |
| `KILL` | statement | 128 | **none** |
| `KINPUT` | statement | 129 | **none** |
| `KINSTR` | function | 129 | **none** |
| `KLEN` | function | 130 | **none** |
| `KMID$` | function | 131 | **none** |
| `KNJ$` | function | 131 | **none** |
| `KPLOAD` | statement | 132 | **none** |
| `KTYPE` | function | 133 | **none** |
| `LEFT$` | function | 133 | **none** |
| `LEN` | function | 134 | **none** |
| `LET` | statement | 134 | **none** |
| `LFILES` | statement |  | **none** |
| `LINE` | statement | 135 | **none** |
| `LIST` | statement | 138 | **none** |
| `LLIST` | statement | 138 | **none** |
| `LOAD` | statement | 139 | **none** |
| `LOC` | function | 140 | **none** |
| `LOCATE` | statement | 140 | **none** |
| `LOF` | function | 141 | **none** |
| `LOG` | function | 141 | **none** |
| `LPOS` | function | 142 | **none** |
| `LPRINT` | statement | 142 | **none** |
| `LSET` | statement | 143 | **none** |
| `MAIL` | statement |  | **none** |
| `MAP` | function | 143 | **none** |
| `MERGE` | statement | 144 | **none** |
| `MID$` | function | 145 | **none** |
| `MKD$` | function | 147 | **none** |
| `MKDIR` | statement | 146 | **none** |
| `MKI$` | function | 147 | **none** |
| `MKS$` | function | 147 | **none** |
| `MOD` | operator |  | **none** |
| `MOUSE` | statement | 148 | **none** |
| `NAME` | statement | 155 | **none** |
| `NEXT` | statement | 156 | [statements/for-next.md](statements/for-next.md) |
| `NEW` | statement | 156 | **none** |
| `NOT` | operator |  | **none** |
| `OCT$` | function | 156 | **none** |
| `OFF` | keyword |  | **none** |
| `ON` | keyword |  | **none** |
| `OPEN` | statement | 165 | **none** |
| `OPTION` | keyword | 168 | **none** |
| `OR` | operator |  | **none** |
| `OUT` | statement | 169 | **none** |
| `PAINT` | statement | 169 | **none** |
| `PEEK` | function | 177 | **none** |
| `PCAL$` | function | 172 | **none** |
| `PCHK` | function | 173 | **none** |
| `PCNV` | function | 174 | **none** |
| `PCNV$` | function | 175 | **none** |
| `PLAY` | statement | 177 | **none** |
| `POINT` | function | 187 | **none** |
| `POKE` | statement | 188 | **none** |
| `POLL` | statement | 189 | **none** |
| `POS` | function | 190 | **none** |
| `PPOLL` | statement | 190 | **none** |
| `PPR` | statement |  | **none** |
| `PRESET` | statement | 191 | **none** |
| `PRINT` | statement | 191 | [statements/print.md](statements/print.md) |
| `PSET` | statement | 198 | **none** |
| `PUT` | statement | 198 | **none** |
| `RANDOMIZE` | statement | 201 | **none** |
| `RBYTE` | statement | 201 | **none** |
| `READ` | statement | 202 | **none** |
| `REM` | statement | 202 | [statements/rem.md](statements/rem.md) |
| `REN` | statement |  | **none** |
| `RENUM` | statement | 203 | **none** |
| `RESTORE` | statement | 204 | **none** |
| `RESUME` | statement | 204 | **none** |
| `RETURN` | statement | 205 | [statements/return.md](statements/return.md) |
| `RIGHT$` | statement | 205 | **none** |
| `RMDIR` | statement | 206 | **none** |
| `RND` | function | 207 | **none** |
| `ROLL` | statement | 208 | **none** |
| `RSET` | statement | 143 | **none** |
| `RUN` | statement | 208 | [statements/run.md](statements/run.md) |
| `SAVE` | statement | 209 | **none** |
| `SCREEN` | statement | 210 | **none** |
| `SCROLL` | statement |  | **none** |
| `SEARCH` | statement | 215 | **none** |
| `SEG` | keyword |  | **none** |
| `SEGPTR` | statement | 215 | **none** |
| `SET` | statement | 217 | **none** |
| `SGN` | function | 217 | **none** |
| `SIN` | function | 218 | **none** |
| `SPACE$` | function | 218 | **none** |
| `SPC` | function | 218 | **none** |
| `SQR` | function | 219 | **none** |
| `SRQ` | statement |  | **none** |
| `STATUS` | function | 220 | **none** |
| `STEP` | keyword |  | **none** |
| `STOP` | statement | 224 | [statements/stop.md](statements/stop.md) |
| `STR$` | function | 226 | **none** |
| `STRING$` | function | 226 | **none** |
| `SWAP` | statement | 227 | **none** |
| `SYSTEM` | statement | 227 | **none** |
| `TAB` | function | 227 | **none** |
| `TAN` | statement | 228 | **none** |
| `THEN` | keyword |  | **none** |
| `TIME$` | function | 228 | **none** |
| `TIMEOUT` | keyword |  | **none** |
| `TO` | keyword |  | **none** |
| `TROFF` | statement | 229 | **none** |
| `TRON` | statement | 229 | **none** |
| `USING` | keyword |  | **none** |
| `USR` | statement | 230 | **none** |
| `VAL` | function | 230 | **none** |
| `VARPTR` | function | 231 | **none** |
| `VIEW` | function | 232 | **none** |
| `VOICE` | keyword | 234 | **none** |
| `WAIT` | statement | 239 | **none** |
| `WBYTE` | statement | 239 | **none** |
| `WEND` | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WHILE` | statement | 240 | [statements/while-wend.md](statements/while-wend.md) |
| `WIDTH` | statement | 241 | **none** |
| `WINDOW` | function | 242 | **none** |
| `WRITE` | statement | 244 | **none** |
| `XOR` | operator |  | **none** |

Total: 206 reserved words, 17 with a sheet, 189 without.
