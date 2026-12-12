#!/bin/sh
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
PYTHON=${PC98_UNICORN_PYTHON:-python3}
exec "$PYTHON" "$ROOT/unicorn-harness/basic/rom_serial_test.py" "$@"
