10 PRINT "F01:"; FIX(3.9); FIX(-3.9); INT(-3.9)
20 PRINT "F02:"; CINT(2.5); CINT(3.5); CINT(-2.5); CINT(-32768); CINT(32767)
30 PRINT "D01:"; 5.6 \ 2.4; -7 \ 3; 7 \ -3
40 PRINT "M01:"; -7 MOD 3; 7 MOD -3; -7 MOD -3
50 PRINT "P01:"; -2 ^ 2; (-2) ^ 2; 2 ^ -2
60 PRINT "B01:"; NOT 0; NOT -1; (1 < 2) AND (3 < 4)
70 PRINT "B02:"; 1 < 2 AND 3 < 4
80 PRINT "B03:"; (1 = 1) XOR (1 = 0); (1 = 0) IMP (1 = 0); (1 = 1) EQV (1 = 1)
90 PRINT "H01:"; &HFFFF; &H8000; &H7FFF; &O77
100 END
