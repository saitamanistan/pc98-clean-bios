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
BIOS_OBJS := post.o extmem.o int18.o display.o keyboard.o int1b.o graphics.o lio.o int1a.o int19.o fd.o ide.o div32.o
OBJS     := $(addprefix $(BIOS_DIR)/,$(BIOS_OBJS))

all: banks

bios/bios.bin: bios/bios.elf
	$(OBJCOPY) -O binary $< $@

bios/bios.elf: $(OBJS) bios/bios.ld Makefile
	$(CC) $(CFLAGS) -T bios/bios.ld -Wl,-Map=bios/bios.map $(OBJS) -o $@

$(BIOS_DIR)/%.o: $(BIOS_DIR)/%.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -I$(BIOS_DIR) -c $< -o $@

# extmem.S carries the probe's 386 instructions (LGDT, CR0,
# 32-bit FS accesses), which the -march=i8086 assembler
# rejects; assemble it with the 386 instruction set enabled.
$(BIOS_DIR)/extmem.o: $(BIOS_DIR)/extmem.S
	$(CC) -march=i8086 -Wa,-march=i386 -c $< -o $@

# The ITF (src/itf/, spec/itf/spec-itf.md) links flat at
# bank offset 4000h and reuses the BIOS header and the
# extended-memory helpers; its 386-level files are assembled
# like extmem.S, with the 386 instruction set enabled.
ITF_DIR  := itf
ITF_OBJS := $(addprefix $(ITF_DIR)/,itf.o itf-pci.o itf-extmem.o)

itf/itf.bin: itf/itf.elf
	$(OBJCOPY) -O binary $< $@

itf/itf.elf: $(ITF_OBJS) itf/itf.ld Makefile
	$(CC) $(CFLAGS) -T itf/itf.ld -Wl,-Map=itf/itf.map $(ITF_OBJS) -o $@

$(ITF_DIR)/%.o: $(ITF_DIR)/%.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -I$(BIOS_DIR) -c $< -o $@

$(ITF_DIR)/itf-pci.o: $(ITF_DIR)/itf-pci.S
	$(CC) -march=i8086 -Wa,-march=i386 -c $< -o $@

$(ITF_DIR)/itf-extmem.o: $(BIOS_DIR)/extmem.S
	$(CC) -march=i8086 -Wa,-march=i386 -c $< -o $@

banks: bios/bios.bin itf/itf.bin
	$(MAKE) -C ../basic
	python3 pack.py

clean:
	rm -f bios/*.o bios/*.elf bios/*.bin bios/*.map
	rm -f itf/*.o itf/*.elf itf/*.bin itf/*.map
.PHONY: all banks clean
