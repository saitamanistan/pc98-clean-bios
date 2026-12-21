# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-clean-bios - top-level entry points.
#
# Common targets:
#   make           Sync .venv and build font, BIOS, BASIC, and bank images.
#   make setup     Install missing toolchain/OS packages (Ubuntu/Debian/WSL)
#                  and create .venv.
#   make build     Same as `make`.
#   make test      Ensure artifacts are built and run the matrix test suite
#                  (pass extra flags via ARGS="...", workers via JOBS=N).
#   make bump VERSION=x.y.z  Set VERSION and sync every derived copy.
#   make version-check Verify VERSION agrees with the derived copies.
#   make doctor    Check toolchain, Python environment, and build artifacts.
#   make clean     Remove build outputs (`make distclean` also removes .venv
#                  and downloaded font archives).

HOST_PYTHON ?= python3
DEV := $(HOST_PYTHON) tools/dev.py

.PHONY: all build setup doctor test clean distclean help version-check bump bench bench-record

all: build

build:
	$(DEV) build

setup:
	$(DEV) setup

doctor:
	$(DEV) doctor

test:
	$(DEV) test $(if $(JOBS),--jobs $(JOBS)) -- $(ARGS)

bench:
	.venv/bin/python bios/basic/tools/bench_basic.py

bench-record:
	.venv/bin/python bios/basic/tools/bench_basic.py --record

bump:
	$(HOST_PYTHON) tools/bump_version.py $(VERSION)

version-check:
	$(HOST_PYTHON) tools/bump_version.py --check

clean:
	$(DEV) clean

distclean:
	$(DEV) clean --all

help:
	@echo "Targets:"
	@echo "  make           Build font, BIOS, BASIC, and bank images (auto-syncs .venv)"
	@echo "  make setup     Install missing tools (Ubuntu/Debian/WSL) and sync .venv"
	@echo "  make test      Auto-build if needed and run the matrix test suite (ARGS=..., JOBS=N)"
	@echo "  make bump VERSION=x.y.z  Set VERSION and sync every derived copy"
	@echo "  make version-check  Verify VERSION agrees with the derived copies"
	@echo "  make doctor    Check environment, tools, and build artifacts"
	@echo "  make clean     Remove build artifacts"
	@echo "  make distclean Remove build artifacts, .venv, and downloaded font archives"
