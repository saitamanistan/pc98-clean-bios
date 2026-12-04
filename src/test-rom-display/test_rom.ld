/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later */
/* test-rom-display: flat image linked at offset 0 of the BIOS ROM
   window (banks 5-7).  .rodata and .data follow .text in the same
   flat image, as in basic/bank.ld.  Module state lives in .data
   and is counted in the image size. */
ENTRY(int18_entry)
SECTIONS {
  . = 0x0000;
  .text : { *(.text) }
  . = ALIGN(2);
  .rodata : { *(.rodata) *(.rodata.*) *(.data) *(.data.*) }
  __rom_end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
