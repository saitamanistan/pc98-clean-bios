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

OBJS     := post.o int18.o display.o keyboard.o int1b.o graphics.o int1a.o int19.o

all: banks

bios.bin: bios.elf
	$(OBJCOPY) -O binary $< $@

bios.elf: $(OBJS) bios.ld
	$(CC) $(CFLAGS) -T bios.ld -Wl,-Map=bios.map $(OBJS) -lgcc -o $@

%.o: %.c bios.h
	$(CC) $(CFLAGS) -c $< -o $@

banks: bios.bin
	$(MAKE) -C ../basic
	python3 pack.py

clean:
	rm -f *.o *.elf *.bin *.map
.PHONY: all banks clean
