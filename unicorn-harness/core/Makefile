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

ifeq ($(shell uname -s),Darwin)
UC_LIB_DIR := $(if $(LIBUNICORN_PATH),$(LIBUNICORN_PATH),$(UC_LIB_DIR))
UC_LIB_FILE := $(UC_LIB_DIR)/libunicorn.2.dylib
CORE_LINK := $(UC_LIB_FILE) -Wl,-rpath,$(UC_LIB_DIR) -Wl,-rpath,@loader_path/../../unicorn/lib
else
CORE_LINK := -Wl,-z,max-page-size=0x10000
endif

LIB := libunicorn_pc98.so
CLI := pc98-cli

all: $(LIB) $(CLI)

YMFM := third_party/ymfm
YMFM_OBJS := $(addprefix $(YMFM)/,ymfm_opn.o ymfm_opl.o ymfm_pcm.o ymfm_adpcm.o ymfm_ssg.o)
CORE_OBJS := pc98_core.o pc98_gfx.o pc98_opna.o pc98_sb16.o $(YMFM_OBJS)
CXXFLAGS ?= -O2 -Wall -Wextra

# Keep ELF load segments aligned to the Windows allocation granularity on WSL.
$(LIB): $(CORE_OBJS) Makefile
	$(CXX) -shared -pthread $(CORE_LINK) -o $@.tmp $(CORE_OBJS) -lm
	mv -f $@.tmp $@

pc98_core.o pc98_gfx.o: %.o: %.c pc98_core.h pc98_gfx.h pc98_opna.h pc98_sb16.h
	$(CC) $(CFLAGS) -I$(UC_INC) -c -o $@ $<

pc98_opna.o: pc98_opna.cpp pc98_opna.h $(wildcard $(YMFM)/*.h)
	$(CXX) $(CXXFLAGS) -std=c++17 -fPIC -pthread -isystem $(YMFM) -c -o $@ $<

pc98_sb16.o: pc98_sb16.cpp pc98_sb16.h $(wildcard $(YMFM)/*.h)
	$(CXX) $(CXXFLAGS) -std=c++17 -fPIC -pthread -isystem $(YMFM) -c -o $@ $<

$(YMFM_OBJS): %.o: %.cpp $(wildcard $(YMFM)/*.h) $(YMFM)/ymfm_fm.ipp
	$(CXX) $(CXXFLAGS) -Wno-unused-parameter -std=c++17 -fPIC -c -o $@ $<

SDL2_CFLAGS := $(shell pkg-config --cflags sdl2 2>/dev/null)
SDL2_LIBS := $(shell pkg-config --libs sdl2 2>/dev/null)
ifneq ($(strip $(SDL2_LIBS)),)
CLI_CFLAGS := -DHAVE_SDL2 $(SDL2_CFLAGS)
CLI_LIBS := $(SDL2_LIBS)
else
CLI_CFLAGS :=
CLI_LIBS :=
endif

$(CLI): pc98_cli.c $(LIB)
	$(CC) $(CFLAGS) $(CLI_CFLAGS) -I$(UC_INC) -o $@ pc98_cli.c $(LIB) $(UC_LIB_FILE) $(CLI_LIBS) -lm -Wl,-rpath,'$$ORIGIN' -Wl,-rpath,$(UC_LIB_DIR)
	ln -sf $(CLI) unicorn-pc98

clean:
	rm -f $(LIB) $(CLI) unicorn-pc98 $(CORE_OBJS)
