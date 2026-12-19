# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# bios/src/Makefile -- build the minimal BIOS, ITF, and IDE ROMs with
# Open Watcom V2 (-nostdlib) and assemble the bank container into
# dist/banks/ (see pack.py).

WATCOM_DEFAULT := $(abspath $(CURDIR)/../../.tools/watcom)
WATCOM_BIN ?= $(if $(wildcard $(WATCOM_DEFAULT)/binl64/wcc),$(WATCOM_DEFAULT)/binl64,)
WATCOM_H   ?= $(if $(WATCOM_BIN),$(abspath $(WATCOM_BIN)/../h),$(if $(WATCOM),$(WATCOM)/h,))
WCC_CMD   := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wcc
WASM_CMD  := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wasm
WLINK_CMD := $(if $(WATCOM_BIN),$(WATCOM_BIN)/,)wlink
WCC_FLAGS := -q -za99 -0 -os -ms -zl -s -Ibios $(if $(WATCOM_H),-I$(WATCOM_H))

BIOS_OW_C := post.c display.c keyboard.c int1b.c graphics.c lio.c int1a.c int19.c fd.c int18.c
BIOS_OW_OBJS := $(addprefix bios/,$(BIOS_OW_C:.c=.obj) bios_entry.obj fd_asm.obj extmem.obj rt32.obj int1f.obj int1fcopy.obj post_verbose.obj timer.obj int08.obj int1e_thunk.obj lio_table.obj)

all: banks

bios/bios.bin: $(BIOS_OW_OBJS) bios/build_ow_bios.py
	OW_WASM=$(WASM_CMD) OW_WLINK=$(WLINK_CMD) python3 bios/build_ow_bios.py

bios/%.obj: bios/%.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA $< -fo=$@

# CODE_HI objects are placed after the fixed F9900h graph-LIO table
# (see bios/build_ow_bios.py); the low CODE range must end before 1900h.
bios/graphics.obj: bios/graphics.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_HI -nc=CODE_HI $< -fo=$@
bios/int1a.obj: bios/int1a.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_HI -nc=CODE_HI $< -fo=$@
bios/int19.obj: bios/int19.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_HI -nc=CODE_HI $< -fo=$@
bios/fd.obj: bios/fd.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_HI -nc=CODE_HI $< -fo=$@

bios/post_verbose.obj: bios/post_verbose.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_TAIL -nc=CODE_TL $< -fo=$@

bios/timer.obj: bios/timer.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_TAIL -nc=CODE_TL $< -fo=$@

bios/int1f.obj: bios/int1f.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -DBIOS_EXTERN_WA -nt=CODE_INT1F -nc=CODE_1F $< -fo=$@

bios/bios_entry.obj: bios/bios_entry.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
bios/fd_asm.obj: bios/fd_asm.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
bios/rt32.obj: bios/rt32.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
bios/int08.obj: bios/int08.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
bios/int1e_thunk.obj: bios/int1e_thunk.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
bios/extmem.obj: bios/extmem.asm
	$(WASM_CMD) -q -3p -ms $< -fo=$@
bios/int1fcopy.obj: bios/int1fcopy.asm
	$(WASM_CMD) -q -3p -ms $< -fo=$@
bios/lio_table.obj: bios/lio_table.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@

ITF_OW_OBJS := itf/itf_entry.obj itf/itf.obj itf/itf_pci.obj itf/extmem.obj

itf/itf.bin: $(ITF_OW_OBJS) itf/itf.lnk
	$(WLINK_CMD) @itf/itf.lnk
itf/itf.obj: itf/itf.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -zu $< -fo=$@
itf/itf_entry.obj: itf/itf_entry.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
itf/itf_pci.obj: itf/itf_pci.asm
	$(WASM_CMD) -q -3p -ms $< -fo=$@
itf/extmem.obj: bios/extmem.asm
	$(WASM_CMD) -q -3p -ms $< -fo=$@

IDE_OW_OBJS := ide/ide_entry.obj ide/ide.obj ide/rt32.obj

ide/ide.bin: $(IDE_OW_OBJS) ide/ide.lnk
	$(WLINK_CMD) @ide/ide.lnk
ide/ide.obj: ide/ide.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -zu $< -fo=$@
ide/ide_entry.obj: ide/ide_entry.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
ide/rt32.obj: ide/rt32.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@

SASI_OW_OBJS := sasi/sasi_entry.obj sasi/sasi.obj sasi/rt32.obj

sasi/sasi.bin: $(SASI_OW_OBJS) sasi/sasi.lnk
	$(WLINK_CMD) @sasi/sasi.lnk
sasi/sasi.obj: sasi/sasi.c bios/bios.h
	$(WCC_CMD) $(WCC_FLAGS) -zu $< -fo=$@
sasi/sasi_entry.obj: sasi/sasi_entry.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@
sasi/rt32.obj: sasi/rt32.asm
	$(WASM_CMD) -q -0 -ms $< -fo=$@

banks: bios/bios.bin itf/itf.bin ide/ide.bin sasi/sasi.bin
	$(MAKE) -C ../basic
	python3 pack.py

clean:
	rm -f bios/*.obj bios/*.bin bios/*.map bios/bios_pad.asm bios/bios_2pass.lnk
	rm -f itf/*.obj itf/*.bin itf/*.map
	rm -f ide/*.obj ide/*.bin ide/*.map
	rm -f sasi/*.obj sasi/*.bin sasi/*.map
.PHONY: all banks clean
