# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# bios/src/Makefile -- build the minimal BIOS and assemble the
# bank container into dist/banks/ (see pack.py).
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

BIOS_OBJS := post.o post_verbose.o extmem.o int1fcopy.o int18.o display.o keyboard.o int1b.o graphics.o lio.o int1a.o int19.o int1f.o fd.o div32.o timer.o int08.o int1e_thunk.o

BIOS_DIR := bios
OBJS     := $(addprefix $(BIOS_DIR)/,$(BIOS_OBJS))

all: banks

bios/bios.bin: bios/bios.elf
	$(OBJCOPY) -O binary $< $@

bios/bios.elf: $(OBJS) bios/bios.ld Makefile
	$(CC) $(CFLAGS) -T bios/bios.ld -Wl,-Map=bios/bios.map $(OBJS) -o $@

$(BIOS_DIR)/%.o: $(BIOS_DIR)/%.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -I$(BIOS_DIR) -c $< -o $@

# fd.o is compiled with -fno-inline-small-functions: the
# INT 1Bh chain lives in the nearly-full main image, and
# gcc's discretionary inlining of fd.c's small helpers
# duplicates enough code across their call sites to
# overflow it.  The helpers on the stack-critical path
# carry always_inline explicitly and are unaffected.
$(BIOS_DIR)/fd.o: $(BIOS_DIR)/fd.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -fno-inline-small-functions -I$(BIOS_DIR) -c $< -o $@

# post_verbose.o is linked into the bank-7 tail section
# (bios.ld: F800:7A00..7FEF); objcopy renames its sections
# so the linker script can place them apart from the main
# image without file-pattern matching.
$(BIOS_DIR)/post_verbose.o: $(BIOS_DIR)/post_verbose.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -I$(BIOS_DIR) -c $< -o $@.raw
	$(OBJCOPY) --rename-section .text=.text.verbose \
	    --rename-section .rodata.str1.1=.rodata_verbose \
	    --rename-section .rodata=.rodata_verbose $@.raw $@
	rm -f $@.raw

# extmem.S carries the probe's 386 instructions (LGDT, CR0,
# 32-bit FS accesses), which the -march=i8086 assembler
# rejects; assemble it with the 386 instruction set enabled.
$(BIOS_DIR)/extmem.o: $(BIOS_DIR)/extmem.S
	$(CC) -march=i8086 -Wa,-march=i386 -c $< -o $@

# int08.S is the interval-timer IRQ handler and its
# continue sequence, in the bank-7 tail section
# (.text.timer, named in the source); plain 8086 code,
# assembled with the standard flags.
$(BIOS_DIR)/int08.o: $(BIOS_DIR)/int08.S
	$(CC) -march=i8086 -c $< -o $@

# int1e_thunk.S is the INT 1Eh seat (bios.ld: window
# offset 7FECh), a lone lret; plain 8086, standard flags.
$(BIOS_DIR)/int1e_thunk.o: $(BIOS_DIR)/int1e_thunk.S
	$(CC) -march=i8086 -c $< -o $@

# int1fcopy.S carries the same 386 instructions for the
# INT 1Fh block move; assembled the same way.
$(BIOS_DIR)/int1fcopy.o: $(BIOS_DIR)/int1fcopy.S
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

IDE_DIR  := ide
IDE_OBJS := $(addprefix $(IDE_DIR)/,ide_entry.o ide.o)

$(IDE_DIR)/ide.bin: $(IDE_DIR)/ide.elf
	$(OBJCOPY) -O binary $< $@

# The ROM links the BIOS's own 32-bit division helper
# (bios/div32.o): ide.c's CHS arithmetic needs __udivsi3,
# and the helper is shared source, not BIOS state.
$(IDE_DIR)/ide.elf: $(IDE_OBJS) $(BIOS_DIR)/div32.o $(IDE_DIR)/ide.ld Makefile
	$(CC) $(CFLAGS) -T $(IDE_DIR)/ide.ld $(IDE_OBJS) $(BIOS_DIR)/div32.o -o $@

$(IDE_DIR)/%.o: $(IDE_DIR)/%.c $(BIOS_DIR)/bios.h
	$(CC) $(CFLAGS) -I$(BIOS_DIR) -c $< -o $@

$(IDE_DIR)/%.o: $(IDE_DIR)/%.S
	$(CC) -march=i8086 -c $< -o $@

banks: bios/bios.bin itf/itf.bin ide/ide.bin
	$(MAKE) -C ../basic
	python3 pack.py

clean:
	rm -f bios/*.o bios/*.elf bios/*.bin bios/*.map
	rm -f itf/*.o itf/*.elf itf/*.bin itf/*.map
	rm -f ide/*.o ide/*.elf ide/*.bin ide/*.map
.PHONY: all banks clean
