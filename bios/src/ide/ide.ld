/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * ide.ld -- flat link of the IDE option ROM at D800:0000
 * (spec/option-rom/spec-ide-rom.md).  The header section
 * sits at offset 0; code and read-only data follow from
 * offset 40h.  The linked content must fit the 8 KiB
 * window the emulator maps at D8000h; pack.py pads the
 * image out to exactly 8 KiB with FFh.
 */
ENTRY(ide_header)

SECTIONS
{
    . = 0;
    .header : { *(.text.header) }
    . = 0x40;
    .text : { *(.text) *(.text.*) }
    .rodata : { *(.rodata) *(.rodata.*) }
    __rom_end = .;
    ASSERT(__rom_end <= 0x2000,
           "IDE ROM content exceeds the 8 KiB window")
}
