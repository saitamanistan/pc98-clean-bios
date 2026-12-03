# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# spike-display -- build with gcc-ia16, project flags as in
# basic/Makefile (-march=i8086 -Os -ffreestanding -nostdlib
# -fno-jump-tables).
IA16BIN  := $(HOME)/tools/ia16/root/usr/bin
IA16LIB  := $(HOME)/tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib
export LD_LIBRARY_PATH := $(IA16LIB)
CC       := $(IA16BIN)/ia16-elf-gcc
OBJCOPY  := $(IA16BIN)/ia16-elf-objcopy
NM       := $(IA16BIN)/ia16-elf-nm
CFLAGS   := -march=i8086 -Os -ffreestanding -nostdlib -fno-jump-tables -Wall

all: spike.bin

spike.elf: display.o int18.o spike.ld
	$(CC) $(CFLAGS) -T spike.ld -Wl,-Map=spike.map display.o int18.o -lgcc -o $@

spike.bin: spike.elf
	$(OBJCOPY) -O binary $< $@

%.o: %.c display.h
	$(CC) $(CFLAGS) -c $< -o $@

sizes: spike.elf
	$(NM) -S --size-sort spike.elf

clean:
	rm -f *.o *.elf *.bin *.map
.PHONY: all sizes clean
