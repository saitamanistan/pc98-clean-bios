#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unicorn check for the HELLO WORLD expansion ROM.

Loads the built image at C000:0000, far-calls the initialisation
entry at offset 3 the way the BIOS expansion-ROM scan would,
and asserts that the payload wrote HELLO WORLD into the text
RAM (code words at A0000h + 2n, attribute words at A2000h + 2n,
attribute byte E1h).

DS is deliberately set to a value that is not the ROM segment:
the entry glue is responsible for pointing DS at the ROM
before the C payload reads its constant data, so a regression
there fails this test.

Needs: Python 3 with the unicorn package importable.
Usage: python3 test_hello.py [hello.bin]
"""

import struct
import sys

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SS, UC_X86_REG_SP)

ROM_SEG = 0xC000
ROM_BASE = ROM_SEG * 16
ENTRY_OFF = 3
MESSAGE = b"HELLO WORLD"
ATTR = 0xE1

# The far call returns to this landing pad in low memory; the
# code hook stops the emulation when it gets there.
PAD_SEG, PAD_OFF = 0x0000, 0x0600
PAD_LINEAR = PAD_SEG * 16 + PAD_OFF

STACK_SEG, STACK_TOP = 0x2000, 0xFFFA


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "hello.bin"
    image = open(path, "rb").read()

    # Header and checksum invariants (see hello.c / Makefile).
    assert image[0:2] == b"\x55\xaa", "missing 55AAh signature"
    assert len(image) == image[2] * 512, "size != header declaration"
    assert sum(image) % 256 == 0, "checksum does not sum to 0"

    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0x100000)
    uc.mem_write(ROM_BASE, image)

    # Emulate the BIOS far call to ROM_SEG:ENTRY_OFF: the stack
    # holds the far return address PAD_SEG:PAD_OFF (IP at SP,
    # CS at SP + 2), as a far call would have pushed it.
    uc.mem_write(STACK_SEG * 16 + STACK_TOP,
                 struct.pack("<HH", PAD_OFF, PAD_SEG))
    uc.reg_write(UC_X86_REG_SS, STACK_SEG)
    uc.reg_write(UC_X86_REG_SP, STACK_TOP)
    uc.reg_write(UC_X86_REG_CS, ROM_SEG)
    uc.reg_write(UC_X86_REG_DS, 0x1234)  # not the ROM segment, on purpose

    def hook(uc, address, size, _):
        if address == PAD_LINEAR:
            uc.emu_stop()

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.emu_start(ROM_BASE + ENTRY_OFF, PAD_LINEAR, count=100000)

    for i, ch in enumerate(MESSAGE):
        code = struct.unpack("<H", uc.mem_read(0xA0000 + 2 * i, 2))[0]
        attr = struct.unpack("<H", uc.mem_read(0xA2000 + 2 * i, 2))[0]
        assert code == ch, \
            "cell %d: code word %04Xh != %04Xh" % (i, code, ch)
        assert attr == ATTR, \
            "cell %d: attribute word %04Xh != %04Xh" % (i, attr, ATTR)

    print("test_hello: PASS (%d cells: HELLO WORLD in the text RAM, "
          "attribute E1h)" % len(MESSAGE))


if __name__ == "__main__":
    main()
