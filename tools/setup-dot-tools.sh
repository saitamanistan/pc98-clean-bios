#!/bin/sh
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# setup-dot-tools.sh -- set up the project-local tool area (.tools/).
#
# Everything this project needs that used to live in $HOME now lives in
# the dot-directory .tools/ at the repository root (git-ignored):
#
#   .tools/ia16/        gcc-ia16 toolchain (tkchia PPA debs extracted
#                       user-level under .tools/ia16/root)
#   .tools/venv-basic/  standalone Python venv (unicorn, numpy, pygame)
#                       used by the genuine-diff / notes tooling; the
#                       project's own Python env remains .venv (uv sync).
#
# This script is idempotent. It is run by `make setup` (tools/dev.py)
# and can also be run directly:
#
#   sh tools/setup-dot-tools.sh
#
# It (re)creates whatever is missing:
#   - ia16: if .tools/ia16/root is absent but the .deb files are present
#     under .tools/ia16/debs/, extract them with dpkg-deb (no sudo).
#   - venv-basic: if absent, create it with uv (python 3.12) and install
#     unicorn, numpy and pygame.
#
# After setup, the toolchain is found automatically by the Makefiles
# and tools/dev.py. For interactive use:
#
#   . .tools/ia16/env.sh
#   # or export IA16_BIN=$PWD/.tools/ia16/root/usr/bin
#   #    export IA16_LIB=$PWD/.tools/ia16/root/usr/x86_64-linux-gnu/ia16-elf/lib

set -e
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TOOLS="$ROOT/.tools"
mkdir -p "$TOOLS"

# --- gcc-ia16 -------------------------------------------------------------
IA16_DIR="$TOOLS/ia16"
if [ -x "$IA16_DIR/root/usr/bin/ia16-elf-gcc" ]; then
    echo "setup-dot-tools: ia16-elf-gcc OK ($IA16_DIR/root/usr/bin)"
elif ls "$IA16_DIR"/debs/*.deb >/dev/null 2>&1; then
    echo "setup-dot-tools: extracting gcc-ia16 debs into .tools/ia16/root"
    mkdir -p "$IA16_DIR/root"
    for deb in "$IA16_DIR"/debs/*.deb; do
        dpkg-deb -x "$deb" "$IA16_DIR/root"
    done
    echo "setup-dot-tools: ia16-elf-gcc OK ($IA16_DIR/root/usr/bin)"
elif command -v ia16-elf-gcc >/dev/null 2>&1; then
    echo "setup-dot-tools: ia16-elf-gcc OK ($(command -v ia16-elf-gcc))"
else
    echo "setup-dot-tools: error: no ia16-elf-gcc under .tools/ia16/root," >&2
    echo "no .deb files under .tools/ia16/debs/ to extract, and no" >&2
    echo "ia16-elf-gcc on PATH." >&2
    echo "Run 'make setup' for the system-package route, or place the" >&2
    echo "extracted toolchain at .tools/ia16/root (see basic/STATUS.md)." >&2
    exit 1
fi

# --- venv-basic ------------------------------------------------------------
UV=$(command -v uv 2>/dev/null || true)
if [ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ]; then
    UV="$HOME/.local/bin/uv"
elif [ -z "$UV" ] && [ -x "$HOME/.cargo/bin/uv" ]; then
    UV="$HOME/.cargo/bin/uv"
fi

VENV="$TOOLS/venv-basic"
if [ ! -x "$VENV/bin/python" ]; then
    if [ -z "$UV" ]; then
        echo "setup-dot-tools: error: uv not found on PATH or in ~/.local/bin" >&2
        exit 1
    fi
    echo "setup-dot-tools: creating .tools/venv-basic with uv"
    "$UV" venv --python 3.12 "$VENV"
    "$UV" pip install --python "$VENV/bin/python" unicorn numpy pygame
fi
"$VENV/bin/python" -c 'import unicorn' 2>/dev/null || {
    echo "setup-dot-tools: error: .tools/venv-basic python cannot import unicorn" >&2
    exit 1
}
echo "setup-dot-tools: venv-basic OK ($VENV)"
echo "setup-dot-tools: done"
