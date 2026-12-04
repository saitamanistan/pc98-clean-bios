/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * bios.ld -- flat link of the minimal BIOS at offset 0 of
 * the E800h window (bank 5 of the container; see pack.py).
 * The POST entry section comes first so bios_entry lands at
 * offset 0.  Read-only data follows the code in the same
 * flat image; there is no writable image data (all state
 * lives in the work area). */
ENTRY(bios_entry)
SECTIONS {
  . = 0x0000;
  .text : { *(.text.entry) *(.text) }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) *(.data) *(.data.*) }
  __rom_end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
