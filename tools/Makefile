PYTHON ?= $(shell if [ -x ../.venv/bin/python ]; then echo ../.venv/bin/python; else echo python3; fi)

.PHONY: all test

all: test

test:
	$(PYTHON) ../tests/test_tools.py
