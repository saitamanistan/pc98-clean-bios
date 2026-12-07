# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-basic-rom -- build with gcc-ia16 (see README/STATUS for setup).
ifneq (,$(wildcard ../.env))
include ../.env
export
endif
IA16_DEFAULT_BIN := $(HOME)/tools/ia16/root/usr/bin
IA16_DEFAULT_LIB := $(HOME)/tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib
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

all: basic.bin basic_harness.bin basic_cold.bin

src/kwtab.c: tools/tokens.py tools/gen_kwtab.py
	python3 tools/gen_kwtab.py $@

%.o: %.S
	$(CC) $(CFLAGS) -c $< -o $@
%.o: %.c
	$(CC) $(CFLAGS) -c $< -o $@

src/core.o src/list.o src/program.o src/entry.o: src/basic_internal.h
src/core.o src/cold.o src/gfx_ext.o: src/cold_using.h
src/core.o src/tokenizer.o: src/tokenizer.h
src/core.o src/list.o src/program.o src/entry.o src/mdl_harness.o src/mdl_qemu.o: src/mdl.h

# The in-house runtime (src/rint_*) replaces the libgcc integer
# helpers.  The -u flags force the runtime symbols undefined before
# any archive is scanned, so src/runtime.a -- not libgcc -- provides
# them even when references are generated during LTO.
RUNTIME_USYMS  := __divsi3 __modsi3 __udivsi3 __umodsi3 \
	__ia16_ldivmods __ia16_ldivmodu __ashlsi3 __lshrsi3 \
	__clzsi2 __muldi3 __lshrdi3 __ashldi3 \
	__addsf3 __subsf3 __mulsf3 __divsf3 \
	__eqsf2 __nesf2 __ltsf2 __lesf2 __gtsf2 __gesf2 \
	__fixsfsi __fixunssfsi __floatsisf __floatunsisf \
	__adddf3 __subdf3 __muldf3 __divdf3 \
	__eqdf2 __nedf2 __ltdf2 __ledf2 __gtdf2 __gedf2 \
	__extendsfdf2 __truncdfsf2 __fixdfsi __fixunsdfsi __floatsidf
RUNTIME_UFLAGS := $(foreach s,$(RUNTIME_USYMS),-Wl,-u,$(s))
# The extension bank uses only the unsigned division core of the
# div/mod family; forcing the signed symbols there would pull dead
# code into the bank.
EXT_USYMS  := __udivsi3 __umodsi3 __ia16_ldivmodu __ashlsi3 \
	__lshrsi3 __clzsi2 __muldi3 __lshrdi3 __ashldi3 \
	__addsf3 __subsf3 __mulsf3 __divsf3 \
	__eqsf2 __nesf2 __ltsf2 __lesf2 __gtsf2 __gesf2 \
	__fixsfsi __fixunssfsi __floatsisf __floatunsisf \
	__adddf3 __subdf3 __muldf3 __divdf3 \
	__eqdf2 __nedf2 __ltdf2 __ledf2 __gtdf2 __gedf2 \
	__extendsfdf2 __truncdfsf2 __fixdfsi __fixunsdfsi __floatsidf
EXT_UFLAGS := $(foreach s,$(EXT_USYMS),-Wl,-u,$(s))
COLD_USYMS := __divsi3 __modsi3 __ia16_ldivmods __ia16_ldivmodu __ashldi3 \
	__ashlsi3 __lshrsi3 __clzsi2 __muldi3 __lshrdi3 \
	__addsf3 __subsf3 __mulsf3 __nesf2 __ltsf2 __lesf2 __gtsf2 __gesf2 \
	__fixsfsi __floatsisf __extendsfdf2 __muldf3 __divdf3 __adddf3 \
	__ltdf2 __gedf2 __eqdf2 __fixunsdfsi
COLD_UFLAGS := $(foreach s,$(COLD_USYMS),-Wl,-u,$(s))

# The C runtime sources are built as fat LTO objects: a slim-LTO
# object has no real symbol table, so the archive index would not
# list its helpers and the linker could never pull the member.
src/rint_shift.o src/rsf_arith.o src/rsf_cmp.o src/rsf_conv.o src/rdf_arith.o src/rdf_cmp.o src/rdf_conv.o: CFLAGS := $(CFLAGS) -ffat-lto-objects

src/runtime.a: src/rint_divu.o src/rint_divs.o src/rint_shift.o src/rint_clz.o src/rint_di.o Makefile
	$(AR) rcs $@.new $(filter %.o,$^)
	mv $@.new $@

# All BASIC banks link the in-tree single-precision helpers.
# The extension bank also links the double-precision helpers.
src/runtime_sf.a: src/rsf_arith.o src/rsf_cmp.o src/rsf_conv.o
	$(AR) rcs $@ $^

src/runtime_df.a: src/rdf_arith.o src/rdf_cmp.o src/rdf_conv.o
	$(AR) rcs $@ $^

basic.elf: $(OBJS) src/mdl_qemu.o src/runtime.a src/runtime_sf.a src/runtime_df.a bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic.map $(RUNTIME_UFLAGS) $(OBJS) src/mdl_qemu.o src/runtime.a src/runtime_sf.a src/runtime_df.a -o $@
basic_harness.elf: $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o src/runtime.a src/runtime_sf.a src/runtime_df.a bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic_harness.map $(RUNTIME_UFLAGS) $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o src/runtime.a src/runtime_sf.a src/runtime_df.a -o $@

basic_gfx_ext.elf: src/gfx_ext.o src/kwtab.o src/resident_table.o src/runtime.a src/runtime_sf.a src/runtime_df.a gfx_ext.ld
	$(CC) $(CFLAGS) -T gfx_ext.ld -Wl,-Map=basic_gfx_ext.map $(EXT_UFLAGS) src/gfx_ext.o src/kwtab.o src/resident_table.o src/runtime.a src/runtime_sf.a src/runtime_df.a -o $@

basic_cold.elf: src/cold_entry.o src/cold.o src/runtime.a src/runtime_sf.a src/runtime_df.a cold.ld Makefile
	$(CC) $(CFLAGS) -T cold.ld -Wl,-Map=basic_cold.map $(COLD_UFLAGS) $(filter %.o %.a,$^) -o $@

basic_cold.bin: basic_cold.elf
	$(OBJCOPY) -O binary $< $@

basic_harness.bin: | basic_cold.bin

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

test: basic_harness.bin basic_cold.bin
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
