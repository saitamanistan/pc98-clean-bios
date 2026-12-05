# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-basic-rom -- build with gcc-ia16 (see README/STATUS for setup).
IA16BIN  := $(HOME)/tools/ia16/root/usr/bin
IA16LIB  := $(HOME)/tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib
export LD_LIBRARY_PATH := $(IA16LIB)
CC       := $(IA16BIN)/ia16-elf-gcc
OBJCOPY  := $(IA16BIN)/ia16-elf-objcopy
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

basic.elf: $(OBJS) src/mdl_qemu.o bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic.map $(OBJS) src/mdl_qemu.o -lgcc -o $@
basic_harness.elf: $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o bank.ld
	$(CC) $(CFLAGS) $(LDFLAGS) -Wl,-Map=basic_harness.map $(OBJS) src/mdl_harness.o src/mdl_harness_entry.o -lgcc -o $@

basic_gfx_ext.elf: src/gfx_ext.o src/kwtab.o src/resident_table.o gfx_ext.ld
	$(CC) $(CFLAGS) -T gfx_ext.ld -Wl,-Map=basic_gfx_ext.map src/gfx_ext.o src/kwtab.o src/resident_table.o -lgcc -o $@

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

genuine-diff: $(GENUINE_DIFF_DEPS)
	$(PYTHON) tests/genuine_diff/corpus/generate_matrix.py
	$(PYTHON) tools/genuine_diff.py --rom-dir "$(GENUINE_ROM_DIR)"

clean:
	rm -f src/*.o src/kwtab.c *.elf *.map *.bin *.raw
.PHONY: all test clean libgcc-diff genuine-diff
