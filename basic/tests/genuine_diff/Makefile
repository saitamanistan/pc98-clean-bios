# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Build the genuine leg's C hot loop (libgenuine_run_c.so,
# loaded by genuine_fast.py through ctypes).  The library
# deliberately does NOT link libunicorn: genuine_fast.py loads
# the libunicorn bundled with the unicorn Python package with
# RTLD_GLOBAL first, and the uc_* symbols resolve from it.
# Only the headers are needed here.
PYTHON ?= python3
UNICORN_INCLUDE ?= $(shell $(PYTHON) -c "import unicorn, os; print(os.path.join(os.path.dirname(unicorn.__file__), 'include'))")
CC ?= cc
CFLAGS ?= -O2 -fPIC -Wall -Wextra

libgenuine_run_c.so: genuine_run_c.c
	$(CC) $(CFLAGS) -I$(UNICORN_INCLUDE) -shared -o $@ $<

clean:
	rm -f libgenuine_run_c.so

.PHONY: clean
