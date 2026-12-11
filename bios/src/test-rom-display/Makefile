# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# test-rom-display -- build with gcc-ia16, project flags as in
# basic/Makefile (-march=i8086 -Os -ffreestanding -nostdlib
# -fno-jump-tables).
IA16BIN  := $(abspath $(CURDIR)/../../.tools/ia16/root/usr/bin)
IA16LIB  := $(abspath $(CURDIR)/../../.tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib)
export LD_LIBRARY_PATH := $(IA16LIB)
CC       := $(IA16BIN)/ia16-elf-gcc
OBJCOPY  := $(IA16BIN)/ia16-elf-objcopy
NM       := $(IA16BIN)/ia16-elf-nm
CFLAGS   := -march=i8086 -Os -ffreestanding -nostdlib -fno-jump-tables -Wall

all: test_rom.bin

test_rom.elf: display.o int18.o test_rom.ld Makefile
	$(CC) $(CFLAGS) -T test_rom.ld -Wl,-Map=test_rom.map display.o int18.o -o $@

test_rom.bin: test_rom.elf
	$(OBJCOPY) -O binary $< $@

%.o: %.c display.h
	$(CC) $(CFLAGS) -c $< -o $@

sizes: test_rom.elf
	$(NM) -S --size-sort test_rom.elf

clean:
	rm -f *.o *.elf *.bin *.map
.PHONY: all sizes clean
