# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-basic-rom -- build with Open Watcom V2 (-nostdlib).
ifneq (,$(wildcard ../../.env))
include ../../.env
export
endif
# `export` above exports every variable; the Watcom tools treat WCC, WASM,
# and WLINK in the environment as extra command-line input, so keep them out.
unexport WCC WASM WLINK

WATCOM_DEFAULT := $(abspath $(CURDIR)/../../.tools/watcom)
WATCOM_BIN ?= $(if $(wildcard $(WATCOM_DEFAULT)/binl64/wcc),$(WATCOM_DEFAULT)/binl64,)
WATCOM_H   ?= $(if $(WATCOM_BIN),$(abspath $(WATCOM_BIN)/../h),$(if $(WATCOM),$(WATCOM)/h,))
WCC_CMD   := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wcc
WASM_CMD  := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wasm
WLINK_CMD := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wlink
WCC_FLAGS := -q -za99 -0 -os -ms -zl -s -Isrc $(if $(WATCOM_H),-I$(WATCOM_H))

OW_CORE_OBJS := src/entry.obj src/core.obj src/c4.obj src/list.obj src/program.obj \
	src/tokenizer.obj src/gfx_ext.obj src/kwtab.obj src/mbf_bank.obj

all: basic.bin basic_harness.bin basic_cold.bin basic_kanji_ext.bin basic_num_ext.bin

src/kwtab.c: tools/tokens.py tools/gen_kwtab.py
	python3 tools/gen_kwtab.py $@

src/%.obj: src/%.c
	$(WCC_CMD) $(WCC_FLAGS) $< -fo=$@

# The cold PRINT #1 path calls the bank-2 numeric module through the
# Watcom far-gate helper.  Without traceable stack frames, the 16-bit
# code generator lets that call corrupt the caller's frame in the
# logical-operator/IMP case (#25).  Keep the frames for core.c only;
# the rest of the image keeps the normal optimiser settings.
src/core.obj: src/core.c
	$(WCC_CMD) $(WCC_FLAGS) -of+ $< -fo=$@

src/%.obj: src/%.asm
	$(WASM_CMD) -q -0 -ms -Isrc $< -fo=$@

src/core.obj src/c4.obj src/list.obj src/program.obj src/entry.obj src/tokenizer.obj src/cold_tokenizer.obj: src/basic_internal.h src/mbf.h
src/core.obj src/cold.obj src/gfx_ext.obj: src/cold_using.h src/mbf.h
src/kanji_ext.obj: src/basic_internal.h src/mbf.h
src/num_ext.obj: src/cold_using.h src/mbf.h
src/mbf32.obj src/mbf64.obj: src/mbf.h
src/mbf_bank.obj: src/mbf.h src/cold_using.h src/basic_internal.h src/mdl.h
src/kanji_ext.obj src/mdl_harness.obj src/mdl_qemu.obj: src/cold_using.h
src/core.obj src/tokenizer.obj: src/tokenizer.h
src/core.obj src/c4.obj src/list.obj src/program.obj src/entry.obj src/mdl_harness.obj src/mdl_qemu.obj: src/mdl.h

basic.bin: $(OW_CORE_OBJS) src/mdl_qemu.obj src/dgroup_pad.asm src/dgroup_end.asm src/resident_table.asm src/entry_boot.asm src/try_int_atom.asm src/rt_all.asm src/mbf32_fast.asm tools/build_ow_basic.py
	OW_WASM=$(WASM_CMD) OW_WLINK=$(WLINK_CMD) python3 tools/build_ow_basic.py basic

basic_harness.bin: $(OW_CORE_OBJS) src/mdl_harness.obj src/dgroup_pad.asm src/dgroup_end.asm src/resident_table.asm src/entry_boot.asm src/mdl_harness_entry.asm src/try_int_atom.asm src/rt_all.asm src/mbf32_fast.asm tools/build_ow_basic.py
	OW_WASM=$(WASM_CMD) OW_WLINK=$(WLINK_CMD) python3 tools/build_ow_basic.py basic_harness

basic_cold.bin: src/cold_entry.obj src/cold.obj src/cold_tokenizer.obj src/rt_all.obj src/dos_entry.obj cold.lnk
	$(WLINK_CMD) @cold.lnk
	$(WLINK_CMD) FORMAT RAW BIN OPTION NODEFAULTLIBS OPTION QUIET NAME src/dos_entry.bin FILE src/dos_entry.obj
	python3 -c 'h=open("basic_cold_head.bin","rb").read(); d=open("src/dos_entry.bin","rb").read(); assert len(h)<=0x211e; open("basic_cold.bin","wb").write(h+b"\xff"*(0x211e-len(h))+d)'

basic_num_ext.bin: src/gate_num.obj src/num_ext.obj src/mbf32.obj src/mbf64.obj src/rt_all.obj num_ext.lnk
	$(WLINK_CMD) @num_ext.lnk

basic_kanji_ext.bin: src/gate_kanji.obj src/kanji_ext.obj src/rt_all.obj kanji_ext.lnk
	$(WLINK_CMD) @kanji_ext.lnk

PYTHON ?= $(abspath ../../.venv/bin/python)

test: basic_harness.bin basic_cold.bin basic_kanji_ext.bin basic_num_ext.bin
	$(MAKE) -C ../src banks
	$(PYTHON) tests/test_case_loader.py
	$(PYTHON) tests/test_c4.py
	$(PYTHON) tests/test_run_basic.py
	$(PYTHON) tests/test_rom_break.py
	$(PYTHON) tests/test_rom_machine_call.py
	$(PYTHON) tests/test_rom_interrupt_integrity.py
	$(PYTHON) tests/test_rom_handover.py
	$(PYTHON) tests/test_disk_low_memory.py
	$(PYTHON) tests/test_rom_color_palette.py
	$(PYTHON) tests/test_rom_save.py
	$(PYTHON) tests/test_rom_editor.py
	$(PYTHON) ../../unicorn-harness/basic/harness.py
	$(PYTHON) ../../unicorn-harness/basic/rom_test_suite.py

genuine-diff: basic_harness.bin
	$(PYTHON) tests/genuine_diff/differ.py $(ARGS)

clean:
	rm -f src/*.obj src/*.exe src/*.lnk src/*.bin src/rom_syms.inc src/kwtab.c *.map *.bin *.raw *.exe
.PHONY: all test clean genuine-diff
