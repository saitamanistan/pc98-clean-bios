# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-basic-rom -- build with gcc-ia16 (see README/STATUS for setup).
IA16BIN  := $(HOME)/tools/ia16/root/usr/bin
IA16LIB  := $(HOME)/tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib
export LD_LIBRARY_PATH := $(IA16LIB)
CC       := $(IA16BIN)/ia16-elf-gcc
OBJCOPY  := $(IA16BIN)/ia16-elf-objcopy
AR       := $(IA16BIN)/ia16-elf-ar
BASIC_ENABLE_DRAW ?= 0
CFLAGS   := -march=i8086 -Os -flto -fno-inline-functions-called-once -fno-ipa-cp -fno-reorder-blocks -fno-tree-dominator-opts -fno-tree-vrp -mregparmcall -ffreestanding -nostdlib -fno-jump-tables -Wall -Isrc -DBASIC_ENABLE_DRAW=$(BASIC_ENABLE_DRAW)
LDFLAGS  := -T bank.ld

OBJS     := src/entry_boot.o src/entry.o src/core.o src/list.o src/program.o src/tokenizer.o

all: basic.bin basic_harness.bin basic_gfx_ext.bin

src/kwtab.c: tools/tokens.py tools/gen_kwtab.py
	python3 tools/gen_kwtab.py $@

%.o: %.S
	$(CC) $(CFLAGS) -c $< -o $@
%.o: %.c
	$(CC) $(CFLAGS) -c $< -o $@

src/core.o src/list.o src/program.o src/entry.o: src/basic_internal.h
src/core.o src/tokenizer.o: src/tokenizer.h
src/core.o src/list.o src/program.o src/entry.o src/mdl_harness.o src/mdl_qemu.o: src/mdl.h

# The in-house runtime (src/rint_*.S) replaces the libgcc integer
# helpers.  The -u flags force the runtime symbols undefined before
# any archive is scanned, so src/runtime.a -- not libgcc -- provides
# them even where the only references come from inside libgcc's own
# soft-float members.
RUNTIME_USYMS  := __divsi3 __modsi3 __udivsi3 __umodsi3 \
	__ia16_ldivmods __ia16_ldivmodu __ashlsi3 __lshrsi3 \
	__clzsi2 __muldi3 __lshrdi3 \
	__addsf3 __subsf3 __mulsf3 __divsf3 \
	__eqsf2 __nesf2 __ltsf2 __lesf2 __gtsf2 __gesf2 \
	__fixsfsi __fixunssfsi __floatsisf __floatunsisf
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

# The C runtime sources are built as fat LTO objects: a slim-LTO
# object has no real symbol table, so the archive index would not
# list its helpers and the linker could never pull the member.
src/rsf_arith.o src/rsf_cmp.o src/rsf_conv.o src/rdf_arith.o src/rdf_cmp.o src/rdf_conv.o: CFLAGS := $(CFLAGS) -ffat-lto-objects

src/runtime.a: src/rint_divu.o src/rint_divs.o src/rint_shift.o src/rint_clz.o src/rint_di.o
	$(AR) rcs $@ $^

# The single-precision family lives in its own archive, linked
# into the main and harness banks only.  The extension bank is at
# capacity around its pinned gates (the flowing region ahead of
# the 0x6552 double-evaluator gate had ~360 bytes free at the
# Phase 1 landing, and the rsf family needs ~460 bytes more than
# the libgcc float surface it would displace there), so the
# extension bank keeps the libgcc float helpers until the Phase 3
# double-apparatus replacement frees room there.  Its float use
# is internal to the transcendental kernels and the formatter;
# the language-visible single-precision path is the main bank's.
src/runtime_sf.a: src/rsf_arith.o src/rsf_cmp.o src/rsf_conv.o
	$(AR) rcs $@ $^

src/runtime_df.a: src/rdf_arith.o src/rdf_cmp.o src/rdf_conv.o
	$(AR) rcs $@ $^

basic.elf: $(OBJS) src/mdl_qemu.o src/runtime.a src/runtime_sf.a bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic.map $(RUNTIME_UFLAGS) $(OBJS) src/mdl_qemu.o src/runtime.a src/runtime_sf.a -o $@
basic_harness.elf: $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o src/runtime.a src/runtime_sf.a bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic_harness.map $(RUNTIME_UFLAGS) $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o src/runtime.a src/runtime_sf.a -o $@

basic_gfx_ext.elf: src/gfx_ext.o src/kwtab.o src/resident_table.o src/runtime.a src/runtime_sf.a src/runtime_df.a gfx_ext.ld
	$(CC) $(CFLAGS) -T gfx_ext.ld -Wl,-Map=basic_gfx_ext.map $(EXT_UFLAGS) src/gfx_ext.o src/kwtab.o src/resident_table.o src/runtime.a src/runtime_sf.a src/runtime_df.a -o $@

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
GENUINE_DIFF_DEPS := basic_harness.bin basic_gfx_ext.bin
endif

test: basic_harness.bin basic_gfx_ext.bin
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
genuine-diff: basic_harness.bin basic_gfx_ext.bin
	$(PYTHON) tests/genuine_diff/differ.py $(ARGS)

clean:
	rm -f src/*.o src/*.a src/kwtab.c *.elf *.map *.bin *.raw
.PHONY: all test clean libgcc-diff genuine-diff
