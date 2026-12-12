#!/bin/sh
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
OUT=${TMPDIR:-/tmp}/pc98-basic-serial-actual.txt
exec "$ROOT/bios/basic/tools/rom-serial-test.sh" \
    "$ROOT/bios/basic/tests/fixtures/serial-com1.bas" \
    --expect "$ROOT/bios/basic/tests/fixtures/serial-com1.expected.json" \
    --output "$OUT"
