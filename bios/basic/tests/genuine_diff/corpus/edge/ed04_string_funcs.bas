10 PRINT "S01:"; LEFT$("ABC", 0); "/"; LEFT$("ABC", 10)
20 PRINT "S02:"; RIGHT$("ABC", 0); "/"; RIGHT$("ABC", 10)
30 PRINT "S03:"; MID$("ABCDE", 2); "/"; MID$("ABCDE", 2, 0); "/"; MID$("ABCDE", 10, 2)
40 T$ = "ABCDE" : MID$(T$, 2, 2) = "XY"
50 PRINT "S04:"; T$
60 PRINT "S05:"; INSTR("ABAB", "AB"); INSTR(2, "ABAB", "AB"); INSTR("ABC", ""); INSTR("", "A")
70 PRINT "S06:"; STRING$(0, "A"); "/"; STRING$(4, 65)
80 PRINT "S07:"; "["; SPACE$(0); "]"; "["; SPACE$(3); "]"
90 PRINT "S08:"; VAL(""); VAL("  -12.5ABC"); VAL("&H1F")
100 PRINT "S09:"; "["; STR$(0); "]"; "["; STR$(12); "]"; "["; STR$(-12); "]"
110 PRINT "S10:"; ASC("A"); LEN("")
120 END
