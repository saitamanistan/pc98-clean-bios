/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * bios.ld -- flat link of the minimal BIOS at offset 0 of
 * the F800h window (bank 7 of the 96 KiB BIOS.ROM; see pack.py).
 * F800:0000..3FFF holds BIOS code/data; F800:4000..7FEF is reserved
 * for optional cold-path overflow (e.g. basic_cold.bin) via far calls,
 * and F800:7FF0..7FFF holds the reset vector.
 * The POST entry section comes first so bios_entry lands at
 * offset 0, and the INT 1Bh FD class entry is pinned at
 * offset 18h, where the class router's far call lands.  Read-only data follows the code in the same
 * flat image; there is no writable image data (all state
 * lives in the work area). */
ENTRY(bios_entry)
SECTIONS {
  . = 0x0000;
  .text : {
    *(.text.entry)
    . = 0x18;
    *(.text.fdentry)
    *(.text)
  }
  ASSERT(fd_entry == 0x18,
         "fd_entry must sit at image offset 18h (the INT 1Bh class entry)")
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) *(.data) *(.data.*) }
  __rom_end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
