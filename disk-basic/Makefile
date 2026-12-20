# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# Build Clean-Room DISK-BASIC bootable PC-98 2HD .fdi image.

WATCOM_DEFAULT := $(abspath $(CURDIR)/../.tools/watcom)
WATCOM_BIN ?= $(if $(wildcard $(WATCOM_DEFAULT)/binl64/wasm),$(WATCOM_DEFAULT)/binl64,)
WASM_CMD  := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wasm
WLINK_CMD := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wlink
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

disk-basic.fdi: ipl.bin resident.bin mkfdi.py
	$(PYTHON) mkfdi.py --ipl ipl.bin --resident resident.bin --out $@

test: disk-basic.fdi
	../.venv/bin/python tests/test_disk_basic.py

clean:
	rm -f *.obj *.bin *.fdi

.PHONY: all test clean
