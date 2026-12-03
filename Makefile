# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# pc98-clean-bios - top-level entry points.
#
# make test: the matrix test run (tests/run_tests.py).  It runs
# the BASIC harness, the BIOS CPU-core harness and the fork
# boot leg for every environment the machine provides; a
# missing environment is skipped, never failed.  See
# tests/README.md for the layers and the environment
# variables, and tests/cases.json for the case registry.

.PHONY: test
test:
	python3 tests/run_tests.py $(ARGS)
