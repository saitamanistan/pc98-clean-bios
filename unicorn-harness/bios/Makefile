# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# C fast path for pc98_gfx_hw.py.  pc98_gfx_hw.py builds this on demand;
# build it explicitly with `make -C unicorn-harness/bios`.

CC ?= cc
CFLAGS ?= -O2 -fPIC -Wall -Wextra
PYTHON ?= ../../.venv/bin/python
UC_INC := $(shell $(PYTHON) -c "import unicorn, os; print(os.path.join(os.path.dirname(unicorn.__file__), 'include'))" 2>/dev/null)

LIB := libpc98_gfx_hw.so

all: $(LIB)

$(LIB): pc98_gfx_c.c
	$(CC) $(CFLAGS) -I$(UC_INC) -shared -o $@ $<

clean:
	rm -f $(LIB)
