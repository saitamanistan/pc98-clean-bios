# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# Build Clean-Room DISK-BASIC bootable PC-98 2HD .fdi image.

WATCOM_DEFAULT := $(abspath $(CURDIR)/../.tools/watcom)
WATCOM_BIN ?= $(if $(wildcard $(WATCOM_DEFAULT)/binl64/wasm),$(WATCOM_DEFAULT)/binl64,)
WASM_CMD  := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wasm
WCC_CMD   := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wcc
WLINK_CMD := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wlink
WATCOM_H  ?= $(abspath $(if $(WATCOM_BIN),$(WATCOM_BIN)/../h,$(CURDIR)/../.tools/watcom/h))
PYTHON    ?= python3

all: disk-basic.fdi

ipl.obj: ipl.asm
	$(WASM_CMD) -q -0 -mt $< -fo=$@

ipl.bin: ipl.obj
	$(WLINK_CMD) FORMAT RAW BIN OPTION NODEFAULTLIBS OPTION QUIET NAME $@ FILE $<

resident.obj: resident.asm
	$(WASM_CMD) -q -0 -mt $< -fo=$@

resident.bin: resident.obj
	$(WLINK_CMD) FORMAT RAW BIN OPTION NODEFAULTLIBS OPTION QUIET NAME $@ FILE $<

ext1200.obj: ext1200.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@

ext1200_kstr.obj: ext1200_kstr.c ../bios/basic/src/basic_internal.h
	$(WCC_CMD) -q -za99 -0 -os -ms -zl -s -I../bios/basic/src -I$(WATCOM_H) $< -fo=$@

ext1200.bin: ext1200.obj ext1200_kstr.obj ext1200.lnk
	$(WLINK_CMD) @ext1200.lnk

disk_kwtab.inc: ../bios/basic/tools/tokens.py ../bios/basic/tools/gen_kwtab.py
	$(PYTHON) ../bios/basic/tools/gen_kwtab.py ../bios/basic/src/kwtab.c
disk_ext_gate.obj: disk_ext_gate.asm disk_kwtab.inc
	$(WASM_CMD) -q -0 -ms $< -fo=$@

disk_ext.obj: disk_ext.c ../bios/basic/src/basic_internal.h
	$(WCC_CMD) -q -za99 -0 -os -ms -zl -s -I../bios/basic/src -I$(WATCOM_H) $< -fo=$@

disk_ext.bin: disk_ext_gate.obj disk_ext.obj disk_ext.lnk
	$(WLINK_CMD) @disk_ext.lnk

disk-basic.fdi: ipl.bin resident.bin ext1200.bin disk_ext.bin FEPENG.BIN FEPBLK.BIN M26FEP.DIC mkfdi.py
	$(PYTHON) mkfdi.py --ipl ipl.bin --resident resident.bin --ext1200 ext1200.bin --disk-ext disk_ext.bin --fepeng FEPENG.BIN --fepblk FEPBLK.BIN --fepdic M26FEP.DIC --out $@

# --- Issue #307: the resident FEP engine (vendored fep-core,
# 16-bit JIS-unit configuration).  The core links twice: a first
# link measures the segments, fep/fep_layout.py packs them into
# the resident frame's free ranges and emits the ORDER + filler
# for the second link, whose image becomes FEPENG.BIN (the full
# segment-1000 window, resident modules overlaid with their own
# bytes) plus FEPBLK.BIN (the reserved interpreter-top block).
# Reserved-block size in bytes: the interpreter-top reservation
# published by bank-2 service 9 (bios/basic/src/kanji_ext.c,
# 1C0h paragraphs = 7,168).  fep_layout.py caps the FEPBLK.BIN
# loader stream (final cluster copied at sector granularity) at
# this size; the two must move together.
FEP_BLK_CAP := 10240

FEP_CF := -q -za99 -0 -os -ms -zl -s -dFEP_CHAR_16BIT -dFEP_SCRATCH_FAR -dFEP_TABLES_FAR -Ifep -I$(WATCOM_H)
FEP_HDRS := fep/fep_types.h fep/fep.h fep/dict.h fep/romaji.h fep/grammar.h fep/convert.h

fep_hdr.obj: fep/fep_hdr.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
fep_disk.obj: fep/fep_disk.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
fepblk.obj: fep/fepblk.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
fep.obj: fep/fep.c $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=FEP_TEXT -nc=FEPC $< -fo=$@
romaji.obj: fep/romaji.c $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=ROM_TEXT -nc=ROMC $< -fo=$@
grammar.obj: fep/grammar.c $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=GRM_TEXT -nc=GRMC $< -fo=$@
grammar_kana.obj: fep/grammar_kana.c $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=GRMK_TEXT -nc=GRMKC $< -fo=$@
convert.obj: fep/convert.c $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=CNV_TEXT -nc=CNVC $< -fo=$@
fep_gate.obj: fep/fep_gate.c fep/fep_dict_dos.h $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=GATE_TEXT -nc=GATEC $< -fo=$@
fep_dict_dos.obj: fep/fep_dict_dos.c fep/fep_dict_dos.h $(FEP_HDRS)
	$(WCC_CMD) $(FEP_CF) -nt=ADP_TEXT -nc=ADPC $< -fo=$@
fep_libc.obj: fep/fep_libc.c
	$(WCC_CMD) $(FEP_CF) -nt=LIB_TEXT -nc=LIBC $< -fo=$@
fep_libc2.obj: fep/fep_libc2.c
	$(WCC_CMD) $(FEP_CF) -nt=LIB2_TEXT -nc=LIB2C $< -fo=$@
fep_tables.obj: fep/fep_tables.c fep/fep_types.h
	$(WCC_CMD) $(FEP_CF) $< -fo=$@
fep_kiko.obj: fep/fep_kiko.c ../bios/basic/src/basic_internal.h
	$(WCC_CMD) -q -za99 -0 -os -ms -zl -s -I../bios/basic/src -I$(WATCOM_H) -nt=FEPBLK -nc=CODE $< -fo=$@
fep_files.obj: fep/fep_files.c
	$(WCC_CMD) -q -za99 -0 -os -ms -zl -s -I$(WATCOM_H) -nt=FEPBLK -nc=CODE $< -fo=$@

FEP_CORE_OBJS := fep_hdr.obj fep.obj romaji.obj grammar.obj grammar_kana.obj convert.obj fep_gate.obj fep_dict_dos.obj fep_disk.obj fep_libc.obj fep_libc2.obj

FEPENG.BIN FEPBLK.BIN: $(FEP_CORE_OBJS) fepblk.obj fep_tables.obj fep_kiko.obj fep_files.obj resident.bin ext1200.bin disk_ext.bin fep/fep_layout.py fep/fep_core.lnk fep/fep_core2_head.lnk fep/fep_blk.lnk
	$(WLINK_CMD) @fep/fep_core.lnk
	$(PYTHON) fep/fep_layout.py --pass1 --map fep_core.map --resident $(shell wc -c < resident.bin) --ext1200 $(shell wc -c < ext1200.bin) --disk-ext $(shell wc -c < disk_ext.bin) --fill-asm fep_fill.asm --order-out fep_order.txt
	$(WASM_CMD) -q -0 -ms fep_fill.asm -fo=fep_fill.obj
	cat fep/fep_core2_head.lnk fep_order.txt > fep_core2.lnk
	$(WLINK_CMD) @fep_core2.lnk
	$(WLINK_CMD) @fep/fep_blk.lnk
	$(PYTHON) fep/fep_layout.py --pass2 --map fep_core2.map --bin fep_core2.bin --blk-map fep_blk.map --blk-bin fep_blk.bin --blk-cap $(FEP_BLK_CAP) --resident $(shell wc -c < resident.bin) --ext1200 $(shell wc -c < ext1200.bin) --disk-ext $(shell wc -c < disk_ext.bin) --resident-bin resident.bin --ext1200-bin ext1200.bin --disk-ext-bin disk_ext.bin --out FEPENG.BIN --blk-out FEPBLK.BIN

# The .fepd dictionary is a build product: SKK-JISYO.ML (SKK
# Development Team, GPLv2 or later) is downloaded from the
# skkdic mirror and converted by the vendored fep-core tool.
# Neither the download nor the .fepd is committed.  Blocks are
# capped at 24 entries so the largest block fits the resident
# adapter's 704-byte cache; the check below fails the build if
# a future dictionary outgrows it.
dict/SKK-JISYO.ML:
	mkdir -p dict
	curl -fsSL -o $@ https://raw.githubusercontent.com/tats/skkdic/master/SKK-JISYO.ML

M26FEP.DIC: fep/build_dict.py dict/SKK-JISYO.ML
	$(PYTHON) fep/build_dict.py --block-entries 24 dict/SKK-JISYO.ML $@
	$(PYTHON) -c "import struct; d=open('$@','rb').read(); n=struct.unpack_from('<H',d,10)[0]; bio=struct.unpack_from('<I',d,16)[0]; offs=[struct.unpack_from('<I',d,bio+i*24+16)[0] for i in range(n)]+[len(d)]; m=max(offs[i+1]-offs[i] for i in range(n)); assert m<=704, 'largest dictionary block %d exceeds the 704-byte cache' % m; print('dictionary: %d blocks, largest %d bytes' % (n, m))"

test: disk-basic.fdi
	../.venv/bin/python tests/test_disk_basic.py

clean:
	rm -f *.obj *.bin *.fdi *.map FEPDIC.FEP M26FEP.DIC fep_fill.asm fep_order.txt fep_core2.lnk

.PHONY: all test clean
