# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# HELLO WORLD expansion ROM sample -- build and test.
#
# Toolchain: gcc-ia16 (ia16-elf-gcc and ia16-elf-objcopy) on
# PATH.  Override the tool names on the command line if yours
# differ, e.g.  make CC=ia16-elf-gcc OBJCOPY=ia16-elf-objcopy
#
# The Unicorn check needs a Python 3 interpreter with the
# unicorn package importable by it:
#   make test PYTHON=python3

CC      = ia16-elf-gcc
OBJCOPY = ia16-elf-objcopy
PYTHON  ?= python3

CFLAGS  ?= -Os
# -mno-callee-assume-ss-data-segment is load-bearing: gcc-ia16
# otherwise reaches static data through SS, but an expansion
# ROM runs on the BIOS's stack segment, so SS does not point
# at this ROM's data.  With the flag, the payload reaches its
# data through DS, which the entry glue in hello.c sets to
# the ROM segment.  Do not drop it.
CFLAGS  += -march=i8086 -mcmodel=small -mno-callee-assume-ss-data-segment -ffreestanding -nostdlib -fno-jump-tables -Wall

all: hello.bin

hello.elf: hello.c hello.ld
	$(CC) $(CFLAGS) -T hello.ld -o $@ hello.c

# Pad the image to the size declared in its header (byte 2, in
# 512-byte units) with FFh, then set the last byte so the whole
# image sums to 0 mod 256.  Fails if the code outgrows the
# declared size -- bump the size byte in hello.c if so.
hello.bin: hello.elf
	$(OBJCOPY) -O binary $< $@
	$(PYTHON) -c "import sys; p = sys.argv[1]; d = bytearray(open(p, 'rb').read()); n = d[2] * 512; assert len(d) <= n, 'image outgrows declared size: bump the size byte in hello.c'; d.extend(b'\xff' * (n - len(d))); d[-1] = (d[-1] - sum(d)) % 256; open(p, 'wb').write(d); assert len(d) == n and sum(d) % 256 == 0" $@

test: hello.bin
	$(PYTHON) test_hello.py hello.bin

clean:
	rm -f hello.elf hello.bin

.PHONY: all test clean
