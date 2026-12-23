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

disk-basic.fdi: ipl.bin resident.bin ext1200.bin disk_ext.bin mkfdi.py
	$(PYTHON) mkfdi.py --ipl ipl.bin --resident resident.bin --ext1200 ext1200.bin --disk-ext disk_ext.bin --out $@

test: disk-basic.fdi
	../.venv/bin/python tests/test_disk_basic.py

clean:
	rm -f *.obj *.bin *.fdi *.map

.PHONY: all test clean
