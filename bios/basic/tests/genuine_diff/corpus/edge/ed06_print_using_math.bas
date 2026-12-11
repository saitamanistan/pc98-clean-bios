10 PRINT "PU1:"; : PRINT USING "###.##"; 12.345; -1.2; 1234.5
20 PRINT "PU2:"; : PRINT USING "$$##.##"; 12.34
30 PRINT "PU3:"; : PRINT USING "**##.##"; 12.34
40 PRINT "PU4:"; : PRINT USING "+###"; 5; -5
50 PRINT "PU5:"; : PRINT USING "!|\   \|&"; "ABC"; "HELLO"; "XYZ"
60 PRINT "PC1:"; 1; : PRINT 2
70 PRINT "PC2:"; SPC(0); "A"; TAB(8); "B"
80 PRINT "MF1:"; SQR(0); ATN(0); EXP(0); LOG(1); TAN(0)
90 X1 = RND(-1) : X2 = RND(0) : X3 = RND(-1) : X4 = RND(1)
100 PRINT "RND:"; (X1 = X2); (X1 = X3); (X4 > 0)
110 END
