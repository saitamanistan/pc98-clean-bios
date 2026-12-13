# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Unified C+Unicorn PC-98 machine core and standalone CLI.

CC ?= cc
CFLAGS ?= -O2 -fPIC -Wall -Wextra
PYTHON ?= ../../.venv/bin/python
UC_INC := $(shell $(PYTHON) -c "import unicorn, os; print(os.path.join(os.path.dirname(unicorn.__file__), 'include'))" 2>/dev/null)
UC_LIB_DIR := $(shell $(PYTHON) -c "import unicorn, os; print(os.path.join(os.path.dirname(unicorn.__file__), 'lib'))" 2>/dev/null)
UC_LIB_FILE := $(shell $(PYTHON) -c "import unicorn, os, glob; d=os.path.join(os.path.dirname(unicorn.__file__), 'lib'); fs=glob.glob(os.path.join(d, 'libunicorn.so*')); print(fs[0] if fs else '')" 2>/dev/null)

LIB := libunicorn_pc98.so
CLI := unicorn-pc98

all: $(LIB) $(CLI)

$(LIB): pc98_core.c pc98_gfx.c pc98_core.h pc98_gfx.h
	$(CC) $(CFLAGS) -I$(UC_INC) -shared -o $@ pc98_core.c pc98_gfx.c -lm

$(CLI): pc98_cli.c $(LIB)
	$(CC) $(CFLAGS) -I$(UC_INC) -o $@ pc98_cli.c $(LIB) $(UC_LIB_FILE) -lm -Wl,-rpath,'$$ORIGIN' -Wl,-rpath,$(UC_LIB_DIR)

clean:
	rm -f $(LIB) $(CLI)
