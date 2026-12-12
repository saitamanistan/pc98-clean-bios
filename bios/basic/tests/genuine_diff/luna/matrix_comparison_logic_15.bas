5 CLS
10 PRINT "@@BEGIN@@"
20 I%=7
30 J%=2
40 S!=7.25
50 T!=2.5
60 D#=7.25
70 E#=2.5
80 A$="PC98"
90 B$="BASIC"
100 PRINT "CMP->=-%%-VL";I%>=2%
110 PRINT "CMP->=-%%-LL";1%>=2%
120 PRINT "CMP->=-%!-VV";I%>=T!
130 PRINT "CMP->=-%!-LV";1%>=T!
140 PRINT "CMP->=-%!-VL";I%>=2.5!
150 PRINT "CMP->=-%!-LL";1%>=2.5!
160 PRINT "CMP->=-%#-VV";I%>=E#
170 PRINT "CMP->=-%#-LV";1%>=E#
180 PRINT "CMP->=-%#-VL";I%>=2.5#
190 PRINT "CMP->=-%#-LL";1%>=2.5#
200 PRINT "CMP->=-!%-VV";S!>=J%
210 PRINT "CMP->=-!%-LV";1.25!>=J%
220 PRINT "CMP->=-!%-VL";S!>=2%
230 PRINT "@@END@@"
240 END
