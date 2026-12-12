#!/bin/sh
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# Start the GTK input panel; the SDL emulator runs as its child process.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
GTK_PYTHON=${PC98_GTK_PYTHON:-python3}
exec "$GTK_PYTHON" "$SCRIPT_DIR/gnome_basic.py" "$@"
