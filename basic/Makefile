# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-basic-rom -- build with gcc-ia16 (see README/STATUS for setup).
ifneq (,$(wildcard ../.env))
include ../.env
export
endif
IA16_DEFAULT_BIN := $(abspath $(CURDIR)/../.tools/ia16/root/usr/bin)
IA16_DEFAULT_LIB := $(abspath $(CURDIR)/../.tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib)
IA16BIN  ?= $(if $(IA16_BIN),$(IA16_BIN),$(if $(wildcard $(IA16_DEFAULT_BIN)/ia16-elf-gcc),$(IA16_DEFAULT_BIN),))
IA16LIB  ?= $(if $(IA16_LIB),$(IA16_LIB),$(if $(wildcard $(IA16_DEFAULT_LIB)),$(IA16_DEFAULT_LIB),))
ifneq ($(IA16LIB),)
export LD_LIBRARY_PATH := $(IA16LIB)
endif
CC       := $(if $(IA16BIN),$(IA16BIN)/,)ia16-elf-gcc
OBJCOPY  := $(if $(IA16BIN),$(IA16BIN)/,)ia16-elf-objcopy
AR       := $(if $(IA16BIN),$(IA16BIN)/,)ia16-elf-ar
CFLAGS   := -march=i8086 -Os -flto -fno-inline-functions-called-once -fno-ipa-cp -fno-reorder-blocks -fno-tree-dominator-opts -fno-tree-vrp -mregparmcall -ffreestanding -nostdlib -fno-jump-tables -Wall -Isrc
LDFLAGS  := -T bank.ld -Wl,--no-check-sections

OBJS     := src/entry_boot.o src/entry.o src/core.o src/list.o src/program.o src/tokenizer.o src/gfx_ext.o src/kwtab.o

all: basic.bin basic_harness.bin basic_cold.bin basic_kanji_ext.bin basic_num_ext.bin

src/kwtab.c: tools/tokens.py tools/gen_kwtab.py
	python3 tools/gen_kwtab.py $@

%.o: %.S
	$(CC) $(CFLAGS) -c $< -o $@
%.o: %.c
	$(CC) $(CFLAGS) -c $< -o $@

src/core.o src/list.o src/program.o src/entry.o: src/basic_internal.h src/mbf.h
src/core.o src/cold.o src/gfx_ext.o: src/cold_using.h src/mbf.h
src/kanji_ext.o: src/basic_internal.h src/mbf.h
src/num_ext.o: src/cold_using.h src/mbf.h
src/mbf32.o src/mbf64.o: src/mbf.h
src/core.o src/tokenizer.o: src/tokenizer.h
src/core.o src/list.o src/program.o src/entry.o src/mdl_harness.o src/mdl_qemu.o: src/mdl.h

# The in-house runtime (src/rint_*) replaces the libgcc integer
# helpers.  The -u flags force the runtime symbols undefined before
# any archive is scanned, so src/runtime.a -- not libgcc -- provides
# them even when references are generated during LTO.
RUNTIME_USYMS  := __divsi3 __modsi3 __udivsi3 __umodsi3 \
	__ia16_ldivmods __ia16_ldivmodu __ashlsi3 __lshrsi3 \
	__clzsi2 __muldi3 __lshrdi3 __ashldi3
RUNTIME_UFLAGS := $(foreach s,$(RUNTIME_USYMS),-Wl,-u,$(s))
# The extension bank uses only the unsigned division core of the
# div/mod family; forcing the signed symbols there would pull dead
# code into the bank.
EXT_USYMS  := __udivsi3 __umodsi3 __ia16_ldivmodu __ashlsi3 \
	__lshrsi3 __clzsi2 __muldi3 __lshrdi3 __ashldi3
EXT_UFLAGS := $(foreach s,$(EXT_USYMS),-Wl,-u,$(s))
COLD_USYMS := __divsi3 __modsi3 __ia16_ldivmods __ia16_ldivmodu __ashldi3 \
	__ashlsi3 __lshrsi3 __clzsi2 __muldi3 __lshrdi3
COLD_UFLAGS := $(foreach s,$(COLD_USYMS),-Wl,-u,$(s))

# The C runtime sources are built as fat LTO objects: a slim-LTO
# object has no real symbol table, so the archive index would not
# list its helpers and the linker could never pull the member.
src/rint_shift.o src/mbf32.o src/mbf64.o: CFLAGS := $(CFLAGS) -ffat-lto-objects

# The cold link is split around the DOS fixed-entry island
# (cold.ld; spec/bios/spec-dos-fixed-entry.md), which needs
# the cold functions individually placeable.  That is done
# with -ffunction-sections on the basic_cold.elf LINK line
# only (below): the flag makes the LTO units emit
# per-function sections at link time while every object's
# own compile flags stay exactly as they were.  Do NOT add
# the flag to any object's compile flags instead: doing so
# (tried first, with cold-only MBF copies to keep the
# shared runtime_mbf.a untouched) repartitions the LTO
# units and the resulting cold image breaks the cassette
# LOAD path (CORE-CMT-LOAD: the loaded program's output
# never appears, text memory is sprayed with a repeating
# pattern) while every other check still passes.  The
# mechanism was not pinned down; the link-line-only form
# is verified good, so keep it that way.

src/runtime.a: src/rint_divu.o src/rint_divs.o src/rint_shift.o src/rint_clz.o src/rint_di.o Makefile
	$(AR) rcs $@.new $(filter %.o,$^)
	mv $@.new $@

# Native MBF32 and MBF64 arithmetic, comparison, and conversion helpers.
src/runtime_mbf.a: src/mbf32.o src/mbf64.o Makefile
	$(AR) rcs $@.new $(filter %.o,$^)
	mv $@.new $@

basic.elf: $(OBJS) src/mdl_qemu.o src/runtime.a src/runtime_mbf.a bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic.map $(RUNTIME_UFLAGS) $(OBJS) src/mdl_qemu.o src/runtime.a src/runtime_mbf.a -o $@
basic_harness.elf: $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o src/runtime.a src/runtime_mbf.a bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic_harness.map $(RUNTIME_UFLAGS) $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o src/runtime.a src/runtime_mbf.a -o $@

basic_gfx_ext.elf: src/gfx_ext.o src/kwtab.o src/resident_table.o src/runtime.a src/runtime_mbf.a gfx_ext.ld
	$(CC) $(CFLAGS) -T gfx_ext.ld -Wl,-Map=basic_gfx_ext.map $(EXT_UFLAGS) src/gfx_ext.o src/kwtab.o src/resident_table.o src/runtime.a src/runtime_mbf.a -o $@

basic_cold.elf: src/cold_entry.o src/cold.o src/dos_entry.o src/runtime.a src/runtime_mbf.a cold.ld Makefile
	$(CC) $(CFLAGS) -ffunction-sections -T cold.ld -Wl,-Map=basic_cold.map $(COLD_UFLAGS) $(filter %.o %.a,$^) -o $@

basic_cold.bin: basic_cold.elf
	$(OBJCOPY) -O binary $< $@

# The bank-2 kanji / DATA extension module (src/kanji_ext.c):
# the two scanners relocated out of the resident image so
# the 64 KiB gate leaves room again; the resident F000:7700
# gate forwards to it through the bank pager.  The module
# link forces the same runtime symbol set the cold link
# uses, plus the unsigned div/mod pair.
KANJI_USYMS  := $(COLD_USYMS) __udivsi3 __umodsi3
KANJI_UFLAGS := $(foreach s,$(KANJI_USYMS),-Wl,-u,$(s))

basic_kanji_ext.elf: src/kanji_ext.o src/runtime.a src/runtime_mbf.a kanji_ext.ld Makefile
	$(CC) $(CFLAGS) -T kanji_ext.ld -Wl,-Map=basic_kanji_ext.map $(KANJI_UFLAGS) $(filter %.o %.a,$^) -o $@

basic_kanji_ext.bin: basic_kanji_ext.elf
	$(OBJCOPY) -O binary $< $@

basic_harness.bin: | basic_cold.bin

# The bank-2 numeric extension module (src/num_ext.c + the MBF
# library): the cold image's numeric complex, relocated so the
# bank-7 pack limit leaves room for the screen editor.  The
# module link forces the same runtime symbol set the cold link
# used while the numeric code lived there, plus the unsigned
# div/mod pair the print services use.
NUM_USYMS  := $(COLD_USYMS) __udivsi3 __umodsi3
NUM_UFLAGS := $(foreach s,$(NUM_USYMS),-Wl,-u,$(s))

basic_num_ext.elf: src/num_ext.o src/runtime.a src/runtime_mbf.a basic_num_ext.ld Makefile
	$(CC) $(CFLAGS) -T basic_num_ext.ld -Wl,-Map=basic_num_ext.map $(NUM_UFLAGS) $(filter %.o %.a,$^) -o $@

basic_num_ext.bin: basic_num_ext.elf
	$(OBJCOPY) -O binary $< $@

basic_harness.bin: | basic_cold.bin basic_num_ext.bin basic_kanji_ext.bin

%.bin: %.elf tools/fixbank.py
	$(OBJCOPY) -O binary $< $@.raw
	python3 tools/fixbank.py $@.raw $@

basic_gfx_ext.bin: basic_gfx_ext.elf
	$(OBJCOPY) -O binary $< $@

PYTHON   ?= $(abspath ../.venv/bin/python)
GENUINE_ROM_DIR ?= tests/genuine-rom
GENUINE_ROM_FILES := $(wildcard $(GENUINE_ROM_DIR)/bios.rom $(GENUINE_ROM_DIR)/itf.rom)
ifneq ($(words $(GENUINE_ROM_FILES)),2)
GENUINE_DIFF_DEPS :=
else
GENUINE_DIFF_DEPS := basic_harness.bin
endif

test: basic_harness.bin basic_cold.bin basic_kanji_ext.bin basic_num_ext.bin
	$(PYTHON) tests/test_case_loader.py
	$(PYTHON) tests/test_run_basic.py
	$(PYTHON) tools/harness.py
	$(PYTHON) tests/libgcc_diff/run_libgcc_diff.py
	$(MAKE) -C ../src banks IA16_BIN=$(IA16BIN) IA16_LIB=$(IA16LIB)
	$(PYTHON) tools/rom_test_suite.py

libgcc-diff:
	$(PYTHON) tests/libgcc_diff/run_libgcc_diff.py

# Genuine-ROM differential rig (tests/genuine_diff/): a separate
# research target, NOT part of "test".  Without the local genuine
# ROM images (tests/genuine-roms/, never committed) the differ
# prints a skip message and exits 0.  ARGS passes name filters.
# The genuine leg's emulation drive is the C hot loop in
# tests/genuine_diff/genuine_run_c.c, loaded by genuine_run.py
# (there is no Python drive and nothing to select).
genuine-diff: basic_harness.bin
	$(PYTHON) tests/genuine_diff/differ.py $(ARGS)

clean:
	rm -f src/*.o src/*.a src/kwtab.c *.elf *.map *.bin *.raw
.PHONY: all test clean libgcc-diff genuine-diff
