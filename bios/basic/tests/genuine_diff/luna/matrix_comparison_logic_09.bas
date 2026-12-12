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
100 PRINT "CMP-<-##-VV";D#<E#
110 PRINT "CMP-<-##-LV";1.25#<E#
120 PRINT "CMP-<-##-VL";D#<2.5#
130 PRINT "CMP-<-##-LL";1.25#<2.5#
140 PRINT "CMP-<=-%%-VV";I%<=J%
150 PRINT "CMP-<=-%%-LV";1%<=J%
160 PRINT "CMP-<=-%%-VL";I%<=2%
170 PRINT "CMP-<=-%%-LL";1%<=2%
180 PRINT "CMP-<=-%!-VV";I%<=T!
190 PRINT "CMP-<=-%!-LV";1%<=T!
200 PRINT "CMP-<=-%!-VL";I%<=2.5!
210 PRINT "CMP-<=-%!-LL";1%<=2.5!
220 PRINT "CMP-<=-%#-VV";I%<=E#
230 PRINT "@@END@@"
240 END
