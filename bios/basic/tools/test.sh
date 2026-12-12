#!/bin/sh
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# Run the CPU harness and ROM Unicorn suite; set RUN_QEMU=1 for QEMU.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BASIC_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
make -C "$BASIC_DIR" test
if [ "${RUN_QEMU:-0}" = 1 ]; then
    : "${QEMU_ROM_DIR:?Set QEMU_ROM_DIR to a qemu-pc98 ROM bundle directory}"
    make -C "$BASIC_DIR"
    "$SCRIPT_DIR/qemu_prompt_check.sh"
fi
