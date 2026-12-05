# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# src/Makefile -- build the minimal BIOS and assemble the
# bank container into build/banks/ (see pack.py).
#
# Toolchain: gcc-ia16.  Nothing here names a machine-specific
# path (repo AGENTS.md): the tools are taken from PATH, or
# from IA16_BIN / IA16_LIB when the environment sets them
# (the same variables the test suite documents).
CC       := $(if $(IA16_BIN),$(IA16_BIN)/,)ia16-elf-gcc
OBJCOPY  := $(if $(IA16_BIN),$(IA16_BIN)/,)ia16-elf-objcopy
ifneq ($(IA16_LIB),)
export LD_LIBRARY_PATH := $(IA16_LIB)
endif
CFLAGS   := -march=i8086 -Os -ffreestanding -nostdlib -fno-jump-tables -Wall

BIOS_DIR := bios
BIOS_OBJS := post.o int18.o display.o keyboard.o int1b.o graphics.o lio.o int1a.o int19.o fd.o div32.o int1c.o
OBJS     := $(addprefix $(BIOS_DIR)/,$(BIOS_OBJS))

all: banks

bios/bios.bin: bios/bios.elf
	$(OBJCOPY) -O binary $< $@

bios/bios.elf: $(OBJS) bios/bios.ld Makefile
	$(CC) $(CFLAGS) -T bios/bios.ld -Wl,-Map=bios/bios.map $(OBJS) -o $@

$(BIOS_DIR)/%.o: $(BIOS_DIR)/%.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -I$(BIOS_DIR) -c $< -o $@

banks: bios/bios.bin
	$(MAKE) -C ../basic
	python3 pack.py

clean:
	rm -f bios/*.o bios/*.elf bios/*.bin bios/*.map
.PHONY: all banks clean
